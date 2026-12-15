import { api, getAuthHeaders } from "./client";

export interface SttStatus {
  vosk_available: boolean;
  whisper_available: boolean;
  vosk_model: string | null;
  whisper_model: string | null;
  unified_available: boolean;
}

export interface SttModel {
  name: string;
  path: string;
  size_mb: number;
  language: string;
}

export type SttEngine = "vosk" | "whisper";

export interface SttEngineInfo {
  available: boolean;
  error?: string | null;
  model?: string;
  device?: string;
  loaded?: boolean;
}

export interface SttEngines {
  vosk: SttEngineInfo;
  whisper: SttEngineInfo;
  remote: boolean;
}

export interface TranscribeResult {
  text: string;
  confidence?: number;
  duration?: number;
  engine: string;
}

// STT API
export const sttApi = {
  getStatus: () => api.get<SttStatus>("/admin/stt/status"),

  getModels: () => api.get<{ models: SttModel[] }>("/admin/stt/models"),

  // Chat mic: which engines this install (or the workstation via the tunnel) offers.
  getEngines: () => api.get<SttEngines>("/admin/stt/engines"),

  transcribe: async (
    audioBlob: Blob,
    engine: SttEngine = "vosk",
    language: string = "ru"
  ): Promise<TranscribeResult> => {
    const ext = audioBlob.type.includes("mp4") ? "mp4" : audioBlob.type.includes("ogg") ? "ogg" : "webm";
    const formData = new FormData();
    formData.append("file", audioBlob, `recording.${ext}`);
    formData.append("engine", engine);
    formData.append("language", language);

    const response = await fetch("/admin/stt/transcribe", {
      method: "POST",
      headers: getAuthHeaders(),
      body: formData,
    });

    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body = await response.json();
        if (body?.detail) detail = String(body.detail);
      } catch {
        // not JSON
      }
      throw new Error(detail || `HTTP ${response.status}`);
    }

    return response.json();
  },

  test: (textToSpeak: string = "Привет, это тест распознавания речи") =>
    api.post<{
      original_text: string;
      recognized_text: string;
      match: boolean;
      duration_seconds: number;
    }>("/admin/stt/test", { text_to_speak: textToSpeak }),
};
