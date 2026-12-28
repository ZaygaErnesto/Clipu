"""
YouTube Data API v3 OAuth 2.0 authentication manager.

Stores user secrets locally inside ``.secrets/`` (excluded from git).
All Google API imports are guarded so the backend runs normally even before
``google-api-python-client`` / ``google-auth-oauthlib`` are installed.
"""
import json
import os
import threading
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from ..config import BASE_DIR

SECRETS_DIR = BASE_DIR / ".secrets"
CLIENT_SECRET_FILE = SECRETS_DIR / "youtube_client_secret.json"
TOKEN_FILE = SECRETS_DIR / "youtube_token.json"
DEFAULT_REDIRECT_URI = os.environ.get("CLIPU_YT_REDIRECT_URI", "http://127.0.0.1:8000/api/youtube/callback")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

_pending_states: Dict[str, Dict[str, Optional[str]]] = {}
_auth_lock = threading.Lock()


def is_sdk_installed() -> bool:
    try:
        import googleapiclient.discovery  # noqa: F401
        import google_auth_oauthlib.flow  # noqa: F401
        import google.oauth2.credentials  # noqa: F401
        return True
    except Exception:
        return False


def get_credentials():
    """Load stored OAuth credentials and refresh if expired, or return None."""
    if not is_sdk_installed() or not TOKEN_FILE.exists():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    try:
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    except Exception:
        return None

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            return None

    return creds if (creds and creds.valid) else None


def build_youtube_client():
    """Build an authenticated YouTube Data API v3 client."""
    if not is_sdk_installed():
        raise RuntimeError(
            "Library YouTube API belum terpasang. Jalankan: "
            "pip install google-api-python-client google-auth-oauthlib google-auth-httplib2"
        )
    creds = get_credentials()
    if creds is None:
        raise RuntimeError("Akun YouTube belum terhubung. Hubungkan akun melalui sidebar terlebih dahulu.")
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _fetch_channel_info(creds) -> Tuple[Optional[str], Optional[str]]:
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
        resp = yt.channels().list(part="snippet", mine=True).execute()
        items = resp.get("items") or []
        if items:
            return items[0].get("id"), items[0].get("snippet", {}).get("title")
    except Exception:
        pass
    return None, None


def get_status() -> Dict[str, Any]:
    sdk = is_sdk_installed()
    has_secret = CLIENT_SECRET_FILE.exists()
    creds = get_credentials() if sdk else None
    channel_id: Optional[str] = None
    channel_title: Optional[str] = None
    if creds is not None:
        # Read cached channel metadata from token file if present to avoid burning quota on every poll.
        try:
            raw = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
            channel_id = raw.get("_channel_id")
            channel_title = raw.get("_channel_title")
        except (OSError, ValueError):
            pass
    return {
        "sdk_installed": sdk,
        "client_secret_exists": has_secret,
        "connected": creds is not None,
        "channel_id": channel_id,
        "channel_title": channel_title,
        "client_secret_path": str(CLIENT_SECRET_FILE),
        "redirect_uri": DEFAULT_REDIRECT_URI,
    }


def create_auth_url(redirect_uri: Optional[str] = None) -> Dict[str, str]:
    if not is_sdk_installed():
        raise RuntimeError(
            "Library YouTube API belum terpasang. Jalankan: "
            "pip install google-api-python-client google-auth-oauthlib google-auth-httplib2"
        )
    if not CLIENT_SECRET_FILE.exists():
        raise FileNotFoundError(
            f"File OAuth client secret tidak ditemukan di {CLIENT_SECRET_FILE}. "
            "Unduh dari Google Cloud Console lalu simpan di lokasi tersebut."
        )
    from google_auth_oauthlib.flow import Flow

    uri = redirect_uri or DEFAULT_REDIRECT_URI
    flow = Flow.from_client_secrets_file(str(CLIENT_SECRET_FILE), scopes=SCOPES, redirect_uri=uri)
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    with _auth_lock:
        _pending_states[state] = {
            "redirect_uri": uri,
            "code_verifier": getattr(flow, "code_verifier", None),
        }
    return {"auth_url": auth_url, "state": state}


def handle_callback(code: str, state: str, redirect_uri: Optional[str] = None) -> Dict[str, Any]:
    if not is_sdk_installed():
        raise RuntimeError("Library YouTube API belum terpasang.")
    if not CLIENT_SECRET_FILE.exists():
        raise FileNotFoundError(f"File {CLIENT_SECRET_FILE} tidak ditemukan.")

    with _auth_lock:
        pending = _pending_states.pop(state, {})
    uri = pending.get("redirect_uri") or redirect_uri or DEFAULT_REDIRECT_URI
    code_verifier = pending.get("code_verifier")

    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_secrets_file(
        str(CLIENT_SECRET_FILE),
        scopes=SCOPES,
        state=state,
        redirect_uri=uri,
        code_verifier=code_verifier,
    )
    flow.fetch_token(code=code)
    creds = flow.credentials
    channel_id, channel_title = _fetch_channel_info(creds)

    payload = json.loads(creds.to_json())
    payload["_channel_id"] = channel_id
    payload["_channel_title"] = channel_title
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return get_status()


def disconnect() -> Dict[str, Any]:
    if TOKEN_FILE.exists():
        try:
            TOKEN_FILE.unlink()
        except OSError:
            pass
    return get_status()
