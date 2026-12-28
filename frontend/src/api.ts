import type {
  AnalyzeResult,
  ClipFile,
  ClipCandidate,
  ExtractSubtitlesResult,
  FramingMode,
  PublishItem,
  PublishPrivacy,
  QuotaStatus,
  Resolution,
  StorageInfo,
  SubtitleAlign,
  SubtitleCue,
  SubtitleLanguage,
  SubtitleStyle,
  TaskState,
  WhisperDevice,
  WhisperModel,
  WhisperRuntime,
  YouTubeStatus,
} from "./types";

const BASE = "/api";

async function jsonFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) {
        detail = body.detail.map((d: any) => d?.msg || JSON.stringify(d)).join("; ");
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export interface AnalyzeParams {
  url: string;
  clips?: number | null;
  duration: number;
  align: boolean;
}

export const api = {
  health: () =>
    jsonFetch<{ status: string; ffmpeg_ok: boolean; ffmpeg: string; whisper?: WhisperRuntime }>("/health"),

  analyze: (params: AnalyzeParams) =>
    jsonFetch<AnalyzeResult>("/analyze", {
      method: "POST",
      body: JSON.stringify(params),
    }),

  extractSubtitles: (payload: {
    url: string;
    clip: Pick<ClipCandidate, "start_time" | "end_time" | "rank">;
    title: string;
    word_level: boolean;
    whisper_model: WhisperModel;
    whisper_device?: WhisperDevice;
    subtitle_language: SubtitleLanguage;
    download?: string;
  }) =>
    jsonFetch<ExtractSubtitlesResult>("/subtitles/extract", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  storage: () => jsonFetch<StorageInfo>("/storage"),

  clearCache: () =>
    jsonFetch<{ freed_bytes: number; deleted_files: number; storage: StorageInfo }>("/cache/clear", {
      method: "POST",
    }),

  render: (payload: {
    url: string;
    clip: Pick<ClipCandidate, "start_time" | "end_time" | "rank">;
    mode: FramingMode;
    resolution: Resolution;
    title: string;
    crop_x: number | null;
    subtitles: boolean;
    subtitle_style: SubtitleStyle;
    subtitle_position: number;
    subtitle_align?: SubtitleAlign;
    subtitle_scale?: number;
    smart_crop: boolean;
    word_level: boolean;
    download: string;
    subtitle_language?: SubtitleLanguage;
    whisper_model?: WhisperModel;
    whisper_device?: WhisperDevice;
    custom_subtitles?: SubtitleCue[] | null;
    auto_prepare?: boolean;
    auto_upload?: boolean;
    publish_privacy?: PublishPrivacy;
    publish_hashtags?: string;
    publish_credit?: boolean;
    publish_use_ai?: boolean;
  }) =>
    jsonFetch<{ task_id: string }>("/render", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  renderAll: (payload: {
    url: string;
    clips: ClipCandidate[];
    mode: FramingMode;
    resolution: Resolution;
    title: string;
    crop_x: number | null;
    subtitles: boolean;
    subtitle_style: SubtitleStyle;
    subtitle_position: number;
    subtitle_align?: SubtitleAlign;
    subtitle_scale?: number;
    smart_crop: boolean;
    word_level: boolean;
    download: string;
    subtitle_language?: SubtitleLanguage;
    whisper_model?: WhisperModel;
    whisper_device?: WhisperDevice;
    custom_subtitles_by_rank?: Record<number, SubtitleCue[]>;
    auto_prepare?: boolean;
    auto_upload?: boolean;
    publish_privacy?: PublishPrivacy;
    publish_hashtags?: string;
    publish_credit?: boolean;
    publish_use_ai?: boolean;
  }) =>
    jsonFetch<{ task_id: string }>("/render-all", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  preview: (payload: {
    url: string;
    clip: Pick<ClipCandidate, "start_time" | "end_time" | "rank">;
    mode: FramingMode;
    crop_x: number | null;
    subtitles: boolean;
    subtitle_style: SubtitleStyle;
    subtitle_position: number;
    subtitle_align?: SubtitleAlign;
    subtitle_scale?: number;
    smart_crop: boolean;
    word_level: boolean;
    download: string;
    subtitle_language?: SubtitleLanguage;
    whisper_model?: WhisperModel;
    whisper_device?: WhisperDevice;
    custom_subtitles?: SubtitleCue[] | null;
  }) =>
    jsonFetch<{ task_id: string }>("/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  cancelTask: (taskId: string) =>
    jsonFetch<TaskState>(`/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: "POST",
    }),

  listClips: () => jsonFetch<{ clips: ClipFile[] }>("/clips"),

  deleteClip: (filename: string) =>
    jsonFetch<{ deleted: string }>(`/clips/${encodeURIComponent(filename)}`, {
      method: "DELETE",
    }),

  /** Zip download URL. Empty list = every rendered clip in the output dir. */
  zipUrl: (names: string[]) => {
    const q = new URLSearchParams();
    for (const n of names) q.append("names", n);
    const qs = q.toString();
    return `${BASE}/clips/zip${qs ? `?${qs}` : ""}`;
  },

  clipUrl: (filename: string) => `${BASE}/clips/${encodeURIComponent(filename)}`,

  youtubeStatus: () => jsonFetch<YouTubeStatus>("/youtube/status"),

  youtubeAuthUrl: () => jsonFetch<{ auth_url: string; state: string }>("/youtube/auth-url"),

  youtubeDisconnect: () =>
    jsonFetch<YouTubeStatus>("/youtube/disconnect", {
      method: "POST",
    }),

  preparePublish: (payload: {
    filename: string;
    source_url: string;
    source_title: string;
    start_time: number;
    duration: number;
    rank: number;
    mode: FramingMode;
    transcript_excerpt?: string;
    privacy_status?: PublishPrivacy;
    hashtags?: string;
    include_source_credit?: boolean;
    use_ai?: boolean;
  }) =>
    jsonFetch<{ item: PublishItem; quota: QuotaStatus }>("/publish/prepare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listPublishQueue: () => jsonFetch<{ items: PublishItem[]; quota: QuotaStatus }>("/publish/queue"),

  updatePublishItem: (
    itemId: string,
    payload: Partial<Pick<PublishItem, "title" | "description" | "tags" | "privacy_status" | "publish_at" | "category_id" | "status">>
  ) =>
    jsonFetch<{ item: PublishItem }>(`/publish/queue/${encodeURIComponent(itemId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deletePublishItem: (itemId: string) =>
    jsonFetch<{ deleted: string }>(`/publish/queue/${encodeURIComponent(itemId)}`, {
      method: "DELETE",
    }),

  uploadPublishItem: (itemId: string) =>
    jsonFetch<{ task_id: string }>(`/publish/upload/${encodeURIComponent(itemId)}`, {
      method: "POST",
    }),

  uploadPublishQueue: (payload: { item_ids?: string[]; schedule_interval_hours?: number }) =>
    jsonFetch<{ task_id: string }>("/publish/upload-queue", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

/** Subscribe to a render task's SSE progress stream. Returns an unsubscribe fn. */
export function subscribeProgress(
  taskId: string,
  onUpdate: (state: TaskState) => void
): () => void {
  let source: EventSource | null = null;
  let closed = false;
  let attempts = 0;
  let retryTimer: number | undefined;

  const connect = () => {
    if (closed) return;
    source = new EventSource(`${BASE}/progress/${taskId}`);

    source.onmessage = (event) => {
      try {
        const state = JSON.parse(event.data) as TaskState;
        attempts = 0;
        onUpdate(state);
        if (state.status === "done" || state.status === "error" || state.status === "cancelled") {
          closed = true;
          source?.close();
        }
      } catch {
        /* ignore malformed frame */
      }
    };

    // The backend may close the stream on restart or proxy hiccup; retry with
    // capped backoff instead of freezing the progress bar.
    source.onerror = () => {
      source?.close();
      if (closed) return;
      attempts += 1;
      if (attempts > 12) {
        closed = true;
        onUpdate({
          id: taskId,
          status: "error",
          stage: "error",
          percent: 0,
          result: null,
          error: "Koneksi ke backend terputus saat memantau progres.",
        });
        return;
      }
      retryTimer = window.setTimeout(connect, Math.min(1000 * attempts, 5000));
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer !== undefined) window.clearTimeout(retryTimer);
    source?.close();
  };
}
