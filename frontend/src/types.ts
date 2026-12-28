export interface HeatmapPoint {
  start_time: number;
  end_time: number;
  value: number;
}

export interface ClipCandidate {
  rank: number;
  peak_time: number;
  score: number;
  start_time: number;
  end_time: number;
  duration: number;
  fallback?: boolean;
  is_aligned?: boolean;
  manual?: boolean;
}

export interface AnalyzeResult {
  id: string;
  title: string;
  uploader: string;
  duration: number;
  thumbnail: string;
  view_count: number | null;
  has_heatmap: boolean;
  heatmap_points: number;
  heatmap: HeatmapPoint[];
  has_transcript: boolean;
  sentence_marks: number[];
  clips: ClipCandidate[];
}

export interface ClipFile {
  filename: string;
  size: number;
  mtime: number;
  url: string;
}

export interface RenderParams {
  url: string;
  clip: Pick<ClipCandidate, "start_time" | "end_time" | "rank">;
  mode: FramingMode;
  resolution: Resolution;
  title: string;
  crop_x: number | null;
  subtitles: boolean;
  subtitle_style: SubtitleStyle;
  subtitle_position: number;
  smart_crop: boolean;
  word_level: boolean;
  download: string;
}

export interface RenderResult {
  path: string;
  filename: string;
  url: string;
  rank?: number;
  error?: string;
  publish_item?: PublishItem;
}

export type PublishPrivacy = "private" | "unlisted" | "public";
export type PublishStatus = "draft" | "queued" | "uploading" | "uploaded" | "failed";

export interface QuotaStatus {
  day: string;
  used_units: number;
  daily_limit: number;
  remaining_units: number;
  uploads_today: number;
  max_uploads_per_day: number;
  remaining_uploads: number;
}

export interface YouTubeStatus {
  sdk_installed: boolean;
  client_secret_exists: boolean;
  connected: boolean;
  channel_id: string | null;
  channel_title: string | null;
  client_secret_path: string;
  redirect_uri: string;
  quota: QuotaStatus;
}

export interface PublishItem {
  id: string;
  filename: string;
  file_path: string;
  source_url: string;
  source_title: string;
  rank: number;
  mode: string;
  duration: number;
  shorts_eligible: boolean;
  shorts_warnings: string[];
  title: string;
  description: string;
  tags: string[];
  privacy_status: PublishPrivacy;
  publish_at: string | null;
  category_id: string;
  status: PublishStatus;
  youtube_video_id: string | null;
  youtube_url: string | null;
  studio_url: string | null;
  error: string | null;
  created_at: number;
  updated_at: number;
}

export interface TaskState {
  id: string;
  status: "queued" | "running" | "done" | "error" | "cancelled";
  stage: string;
  percent: number;
  result: RenderResult | { clips: RenderResult[] } | null;
  error: string | null;
}

export type FramingMode = "blur" | "crop" | "split" | "original";
export type Resolution = "1080x1920" | "720x1280";
export type SubtitleStyle = "karaoke" | "clean" | "bold" | "box";
export type SubtitleAlign = "left" | "center" | "right";
export type WhisperModel = "base" | "small" | "medium" | "large-v3-turbo";
export type WhisperDevice = "auto" | "cpu";
export type SubtitleLanguage = "id" | "auto" | "en";

export interface StorageInfo {
  cache_bytes: number;
  cache_files: number;
  output_bytes: number;
  output_files: number;
}

export interface SubtitleCue {
  start: number;
  end: number;
  text: string;
}

export interface WhisperRuntime {
  available: boolean;
  cuda_detected: boolean;
  cuda_ready: boolean;
  device: string;
  compute_type?: string;
  default_model: string;
}

export interface ExtractSubtitlesResult {
  source: "whisper" | "youtube" | "none";
  language: string;
  model: string;
  device: string;
  cues: SubtitleCue[];
}
