export type GoalType = "startup" | "portfolio" | "course_project";
export type ComputeTier = "laptop" | "free_gpu" | "paid";
export type VerdictType = "GO" | "PIVOT" | "NO-GO" | "INSUFFICIENT_EVIDENCE";
export type StabilityType = "STABLE" | "BORDERLINE";
export type DimensionName =
  | "demand_pain"
  | "competition"
  | "differentiation"
  | "feasibility"
  | "risk"
  | "learning";

export interface StudentProfile {
  user_id: string;
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: ComputeTier;
  goal: GoalType;
  interests: string[];
  preferred_niche?: string | null;
  profile_version: number;
}

export interface EvidenceItem {
  evidence_id: string;
  card_id: string;
  quote: string;
  source: string;
  url: string;
  retrieved_at: string;
}

export interface DimensionScore {
  dimension: DimensionName;
  score: number;
  confidence: number;
  evidence_ids: string[];
  features: Record<string, unknown>;
  reason: string;
  rubric_version: string;
  model: string;
  abstained?: boolean;
}

export interface GateResult {
  gate: "evidence" | "feasibility" | "risk" | "duplicate";
  status: "pass" | "fail";
  reason: string;
}

export interface WhatIfSuggestion {
  change_id: string;
  dimension?: DimensionName | null;
  change: string;
  delta_score: number;
  estimated_effort_hours?: number | null;
  new_score: number;
  new_verdict: VerdictType;
  new_stability: StabilityType;
}

export interface SensitivitySummary {
  runs: number;
  flipped: number;
  flips: { perturbation: string; new_score: number; new_verdict: VerdictType }[];
}

export interface VerdictResult {
  idea_id: string;
  version: number;
  run_id: string;
  verdict: VerdictType;
  stability: StabilityType;
  score: number;
  confidence: number;
  gates: Record<string, "pass" | "fail">;
  gate_details: GateResult[];
  weights: Record<DimensionName, number>;
  thresholds: Record<string, number>;
  scores: DimensionScore[];
  weakest_dimension: DimensionName;
  what_would_make_go: WhatIfSuggestion[];
  sensitivity: SensitivitySummary;
  versions: {
    engine: string;
    rubrics: string;
    profile_weights: string;
    kb_collection: string;
  };
  missing_evidence: string[];
  summary_reason: string;
}

export interface TraceRecord {
  run_id: string;
  step_id: number;
  agent: string;
  kind: "tool_call" | "llm_call" | "decision";
  tool: string;
  output: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_ms: number;
  cache_hit: boolean;
}

export interface RunStatus {
  run_id: string;
  user_id: string;
  workflow: string;
  status:
    | "queued"
    | "running"
    | "awaiting_clarification"
    | "awaiting_approval"
    | "completed"
    | "failed"
    | "cancelled";
  current_step: string;
  idea_id?: string | null;
  questions: { question_id: string; field: string; prompt: string; options: string[] }[];
  pending_approval?: {
    action: string;
    estimated_cost_usd: number;
    estimated_pages: number;
    reason: string;
  } | null;
  result?: Record<string, unknown> | null;
  evidence: EvidenceItem[];
  traces: TraceRecord[];
  total_cost_usd: number;
  total_tokens: number;
}

export interface IdeaRecord {
  idea_id: string;
  user_id: string;
  title: string;
  source: "own" | "generated";
  latest_version: number;
  created_at: string;
  verdict?: VerdictResult | null;
}

export interface IdeaVersionRecord {
  idea_id: string;
  version: number;
  title: string;
  description: string;
  created_at: string;
  verdict?: VerdictResult | null;
}

export interface CompareResponse {
  left: IdeaRecord;
  right: IdeaRecord;
  dimension_deltas: Record<DimensionName, number>;
  score_delta: number;
}
