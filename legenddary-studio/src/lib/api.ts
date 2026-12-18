// Typed browser client for the Legenddary Studio API.
import type {
  BackgroundId,
  Character,
  FeatureFlags,
  ScriptResponse,
  User,
  VideoDuration,
  VideoRecord,
  VideoSettings,
  VoiceProfile,
  StoryScript,
} from '../../shared/types.js';

export class ApiError extends Error {
  status: number;
  code?: string;
  category?: string;
  constructor(message: string, status = 0, code?: string, category?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.category = category;
  }
}

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError('I could not reach the server. Check your connection and try again.', 0, 'NETWORK');
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!response.ok) {
    const body = (data ?? {}) as { error?: string; code?: string; category?: string };
    throw new ApiError(body.error || `Something went wrong (error ${response.status}). Please try again.`, response.status, body.code, body.category);
  }
  return data as T;
}

function jsonBody(value: unknown): RequestInit {
  return { method: 'POST', body: JSON.stringify(value) };
}

export interface AuthResponse {
  user: User;
  features: FeatureFlags;
  demo?: boolean;
}

export const api = {
  me: () => request<{ user: User | null; features: FeatureFlags }>('/api/auth/me'),
  register: (input: { name: string; email: string; password: string }) =>
    request<AuthResponse>('/api/auth/register', jsonBody(input)),
  login: (input: { email: string; password: string }) => request<AuthResponse>('/api/auth/login', jsonBody(input)),
  demo: () => request<AuthResponse>('/api/auth/demo', jsonBody({})),
  logout: () => request<{ ok: boolean }>('/api/auth/logout', jsonBody({})),

  listCharacters: () => request<{ characters: Character[] }>('/api/characters'),
  createCharacter: (input: { name: string; traits: Character['traits']; voice: VoiceProfile }) =>
    request<{ character: Character }>('/api/characters', jsonBody(input)),
  updateCharacter: (id: string, input: { name: string; traits: Character['traits']; voice: VoiceProfile }) =>
    request<{ character: Character }>(`/api/characters/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(input) }),
  deleteCharacter: (id: string) => request<void>(`/api/characters/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  generateScript: (input: { idea: string; characterIds: string[]; duration: VideoDuration; backgroundId: BackgroundId }) =>
    request<ScriptResponse>('/api/scripts/generate', jsonBody(input)),
  parseScript: (input: { text: string; characterIds: string[]; duration: VideoDuration; backgroundId: BackgroundId }) =>
    request<ScriptResponse>('/api/scripts/parse', jsonBody(input)),

  previewVoice: async (voice: VoiceProfile, name: string, text?: string): Promise<Blob> => {
    let response: Response;
    try {
      response = await fetch('/api/voice/preview', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...voice, name, text }),
      });
    } catch {
      throw new ApiError('I could not reach the server. Check your connection and try again.', 0, 'NETWORK');
    }
    if (!response.ok) {
      let message = 'I could not make a voice preview right now. Please try again.';
      try {
        const data = (await response.json()) as { error?: string };
        if (data.error) message = data.error;
      } catch {
        // Keep the friendly fallback message.
      }
      throw new ApiError(message, response.status);
    }
    return response.blob();
  },

  previewTrack: async (input: { script: StoryScript; characterIds: string[]; duration: VideoDuration; musicId: string }): Promise<Blob> => {
    let response: Response;
    try {
      response = await fetch('/api/voice/preview-track', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(input),
      });
    } catch {
      throw new ApiError('I could not reach the server. Check your connection and try again.', 0, 'NETWORK');
    }
    if (!response.ok) {
      let message = 'I could not make the preview sound right now. Please try again.';
      try {
        const data = (await response.json()) as { error?: string };
        if (data.error) message = data.error;
      } catch {
        // Keep the friendly fallback message.
      }
      throw new ApiError(message, response.status);
    }
    return response.blob();
  },

  createVideo: (input: { title: string; script: StoryScript; characterIds: string[]; settings: VideoSettings }) =>
    request<{ video: VideoRecord }>('/api/videos', jsonBody(input)),
  listVideos: () => request<{ videos: VideoRecord[] }>('/api/videos'),
  getVideo: (id: string) => request<{ video: VideoRecord }>(`/api/videos/${encodeURIComponent(id)}`),
  retryVideo: (id: string) => request<{ video: VideoRecord }>(`/api/videos/${encodeURIComponent(id)}/retry`, jsonBody({})),
  deleteVideo: (id: string) => request<void>(`/api/videos/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  videoFileUrl: (id: string, download = false) =>
    `/api/videos/${encodeURIComponent(id)}/file${download ? '?download=1' : ''}`,
};
