"""
Persistent SQLite queue and daily YouTube API quota tracker.
"""
import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import TEMP_DIR

DEFAULT_DB_PATH = TEMP_DIR / "publish_queue.db"
DAILY_QUOTA_LIMIT = 10_000
UPLOAD_QUOTA_COST = 1_600

_SCHEMA = """
CREATE TABLE IF NOT EXISTS publish_items (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    source_url TEXT DEFAULT '',
    source_title TEXT DEFAULT '',
    rank INTEGER DEFAULT 1,
    mode TEXT DEFAULT 'blur',
    duration REAL DEFAULT 0.0,
    shorts_eligible INTEGER DEFAULT 1,
    shorts_warnings TEXT DEFAULT '[]',
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    tags TEXT DEFAULT '[]',
    privacy_status TEXT DEFAULT 'private',
    publish_at TEXT,
    category_id TEXT DEFAULT '22',
    status TEXT DEFAULT 'draft',
    youtube_video_id TEXT,
    youtube_url TEXT,
    studio_url TEXT,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    units INTEGER NOT NULL,
    action TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


def _utc_day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class PublishQueueStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(_SCHEMA)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["shorts_eligible"] = bool(d.get("shorts_eligible"))
        try:
            d["shorts_warnings"] = json.loads(d.get("shorts_warnings") or "[]")
        except ValueError:
            d["shorts_warnings"] = []
        try:
            d["tags"] = json.loads(d.get("tags") or "[]")
        except ValueError:
            d["tags"] = []
        return d

    def create_item(
        self,
        *,
        filename: str,
        file_path: str,
        title: str,
        description: str,
        tags: Optional[List[str]] = None,
        source_url: str = "",
        source_title: str = "",
        rank: int = 1,
        mode: str = "blur",
        duration: float = 0.0,
        shorts_eligible: bool = True,
        shorts_warnings: Optional[List[str]] = None,
        privacy_status: str = "private",
        publish_at: Optional[str] = None,
        category_id: str = "22",
        status: str = "draft",
    ) -> Dict[str, Any]:
        now = time.time()
        item_id = uuid.uuid4().hex[:12]
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO publish_items (
                    id, filename, file_path, source_url, source_title, rank, mode,
                    duration, shorts_eligible, shorts_warnings, title, description,
                    tags, privacy_status, publish_at, category_id, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    filename,
                    file_path,
                    source_url,
                    source_title,
                    int(rank),
                    mode,
                    float(duration),
                    1 if shorts_eligible else 0,
                    json.dumps(shorts_warnings or [], ensure_ascii=False),
                    title,
                    description,
                    json.dumps(tags or [], ensure_ascii=False),
                    privacy_status if privacy_status in ("private", "unlisted", "public") else "private",
                    publish_at or None,
                    category_id or "22",
                    status,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM publish_items WHERE id = ?", (item_id,)).fetchone()
        return self._row_to_dict(row)

    def get_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM publish_items WHERE id = ?", (item_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def find_by_filename(self, filename: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM publish_items WHERE filename = ? ORDER BY created_at DESC LIMIT 1",
                (filename,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_items(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM publish_items ORDER BY created_at DESC").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def update_item(self, item_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {
            "title", "description", "tags", "privacy_status", "publish_at",
            "category_id", "status", "youtube_video_id", "youtube_url",
            "studio_url", "error", "shorts_eligible", "shorts_warnings",
        }
        updates = {}
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k in ("tags", "shorts_warnings"):
                updates[k] = json.dumps(v or [], ensure_ascii=False)
            elif k == "shorts_eligible":
                updates[k] = 1 if v else 0
            else:
                updates[k] = v
        if not updates:
            return self.get_item(item_id)
        updates["updated_at"] = time.time()
        cols = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [item_id]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE publish_items SET {cols} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM publish_items WHERE id = ?", (item_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def delete_item(self, item_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM publish_items WHERE id = ?", (item_id,))
            return cur.rowcount > 0

    def record_quota(self, units: int = UPLOAD_QUOTA_COST, action: str = "videos.insert", day: Optional[str] = None) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO quota_log (day, units, action, created_at) VALUES (?, ?, ?, ?)",
                (day or _utc_day(), int(units), action, time.time()),
            )

    def quota_status(self, daily_limit: int = DAILY_QUOTA_LIMIT, day: Optional[str] = None) -> Dict[str, Any]:
        target_day = day or _utc_day()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(units), 0) AS used, "
                "COALESCE(SUM(CASE WHEN action = 'videos.insert' THEN 1 ELSE 0 END), 0) AS uploads "
                "FROM quota_log WHERE day = ?",
                (target_day,),
            ).fetchone()
        used = int(row["used"])
        uploads = int(row["uploads"])
        remaining = max(0, daily_limit - used)
        max_uploads = daily_limit // UPLOAD_QUOTA_COST
        remaining_uploads = remaining // UPLOAD_QUOTA_COST
        return {
            "day": target_day,
            "used_units": used,
            "daily_limit": daily_limit,
            "remaining_units": remaining,
            "uploads_today": uploads,
            "max_uploads_per_day": max_uploads,
            "remaining_uploads": remaining_uploads,
        }
