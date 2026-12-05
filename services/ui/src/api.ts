import type {
  CompareResponse,
  IdeaRecord,
  IdeaVersionRecord,
  RunStatus,
  StudentProfile,
  VerdictResult
} from "./types";

declare global {
  interface Window {
    __ENV__?: { API_BASE_URL?: string };
  }
}

export function getApiBaseUrl(): string {
  const runtime = window.__ENV__?.API_BASE_URL;
  if (runtime && !runtime.includes("${")) {
    return runtime.replace(/\/$/, "");
  }
  return (import.meta.env.VITE_API_BASE_URL as string | undefined) || "http://localhost:8000";
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined)
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const resp = await fetch(`${getApiBaseUrl()}${path}`, { ...options, headers });
  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(errBody.detail || `Request failed (${resp.status})`);
  }
  return (await resp.json()) as T;
}

export const api = {
  register: (email: string, password: string, full_name: string) =>
    apiFetch<{ access_token: string; user_id: string; email: string }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name })
    }),

  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user_id: string; email: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password })
    }),

  getProfile: (token: string) => apiFetch<StudentProfile>("/profile", {}, token),

  updateProfile: (token: string, profile: Partial<StudentProfile>) =>
    apiFetch<StudentProfile>(
      "/profile",
      { method: "PUT", body: JSON.stringify(profile) },
      token
    ),

  discover: (token: string, niche: string | null, max_ideas = 3) =>
    apiFetch<RunStatus>(
      "/discover",
      { method: "POST", body: JSON.stringify({ niche: niche || null, max_ideas }) },
      token
    ),

  validate: (
    token: string,
    payload: {
      title: string;
      description: string;
      target_user?: string;
      estimated_effort_hours?: number | null;
    }
  ) =>
    apiFetch<RunStatus>("/validate", { method: "POST", body: JSON.stringify(payload) }, token),

  answerRun: (token: string, runId: string, answers: Record<string, string>) =>
    apiFetch<RunStatus>(
      `/runs/${runId}/answer`,
      { method: "POST", body: JSON.stringify({ answers }) },
      token
    ),

  approveRun: (token: string, runId: string, approved: boolean, reason = "") =>
    apiFetch<RunStatus>(
      `/runs/${runId}/approve`,
      { method: "POST", body: JSON.stringify({ approved, reason }) },
      token
    ),

  listIdeas: (token: string) => apiFetch<IdeaRecord[]>("/ideas", {}, token),

  getVersions: (token: string, ideaId: string) =>
    apiFetch<IdeaVersionRecord[]>(`/ideas/${ideaId}/versions`, {}, token),

  applyWhatIf: (
    token: string,
    ideaId: string,
    body: { change_id?: string; dimension?: string; delta_score?: number; revised_effort_hours?: number }
  ) =>
    apiFetch<VerdictResult>(
      `/ideas/${ideaId}/whatif`,
      { method: "POST", body: JSON.stringify(body) },
      token
    ),

  challengeIdea: (
    token: string,
    ideaId: string,
    body: { dimension: string; claim: string; evidence_ids: string[] }
  ) =>
    apiFetch<{ accepted_count: number; discarded_count: number; updated_verdict: VerdictResult }>(
      `/ideas/${ideaId}/challenge`,
      { method: "POST", body: JSON.stringify(body) },
      token
    ),

  compare: (token: string, left: string, right: string) =>
    apiFetch<CompareResponse>(`/compare?left=${left}&right=${right}`, {}, token),

  listRuns: (token: string) => apiFetch<RunStatus[]>("/runs", {}, token),

  getMetrics: () => apiFetch<Record<string, unknown>>("/metrics?format=json"),

  getDrift: () => apiFetch<Record<string, unknown>>("/drift")
};
