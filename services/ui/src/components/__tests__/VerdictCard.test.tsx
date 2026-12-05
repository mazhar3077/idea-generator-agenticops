import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerdictCard } from "../VerdictCard";
import type { VerdictResult } from "../../types";

const sampleVerdict: VerdictResult = {
  idea_id: "idea_1",
  version: 1,
  run_id: "run_1",
  verdict: "GO",
  stability: "BORDERLINE",
  score: 70.5,
  confidence: 0.78,
  gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
  gate_details: [
    { gate: "evidence", status: "pass", reason: "4 independent sources across 2 platforms" },
    { gate: "feasibility", status: "pass", reason: "Fits within 120h" }
  ],
  weights: {
    demand_pain: 15,
    competition: 15,
    differentiation: 15,
    feasibility: 25,
    risk: 10,
    learning: 20
  },
  thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
  scores: [
    { dimension: "demand_pain", score: 3.5, confidence: 0.8, evidence_ids: ["card_1#c0"], features: {}, reason: "Strong pain", rubric_version: "demand_pain@v1", model: "test" },
    { dimension: "competition", score: 2.0, confidence: 0.7, evidence_ids: ["card_1#c0"], features: {}, reason: "Crowded", rubric_version: "competition@v1", model: "test" },
    { dimension: "differentiation", score: 3.0, confidence: 0.8, evidence_ids: ["card_1#c0"], features: {}, reason: "Clear gap", rubric_version: "differentiation@v1", model: "test" },
    { dimension: "feasibility", score: 4.0, confidence: 0.9, evidence_ids: ["card_1#c0"], features: {}, reason: "Fits hours", rubric_version: "feasibility@v1", model: "test" },
    { dimension: "risk", score: 3.5, confidence: 0.8, evidence_ids: ["card_1#c0"], features: {}, reason: "Low risk", rubric_version: "risk@v1", model: "test" },
    { dimension: "learning", score: 4.5, confidence: 0.9, evidence_ids: ["card_1#c0"], features: {}, reason: "High CV value", rubric_version: "learning@v1", model: "test" }
  ],
  weakest_dimension: "competition",
  what_would_make_go: [
    {
      change_id: "raise_competition_3.0",
      dimension: "competition",
      change: "Narrow target segment (raise competition from 2.0 to 3.0)",
      delta_score: 1.0,
      new_score: 73.5,
      new_verdict: "GO",
      new_stability: "STABLE"
    }
  ],
  sensitivity: { runs: 14, flipped: 1, flips: [{ perturbation: "feasibility weight -20%", new_score: 69.9, new_verdict: "PIVOT" }] },
  versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1", kb_collection: "kb@v1" },
  missing_evidence: [],
  summary_reason: "Weighted score 70.5 >= T_go (70.0)"
};

describe("VerdictCard", () => {
  it("renders verdict, score, stability, gates, six dimensions, and what-would-make-GO", () => {
    render(
      <VerdictCard
        verdict={sampleVerdict}
        evidence={[
          {
            evidence_id: "card_1#c0",
            card_id: "card_1",
            quote: "Export is slow",
            source: "hackernews",
            url: "https://news.ycombinator.com/item?id=1",
            retrieved_at: "2026-12-05T00:00:00Z"
          }
        ]}
      />
    );

    expect(screen.getByTestId("verdict-badge")).toHaveTextContent("GO");
    expect(screen.getByTestId("verdict-score")).toHaveTextContent("70.5");
    expect(screen.getByTestId("stability-badge")).toHaveTextContent("BORDERLINE");
    expect(screen.getByText(/What Would Make This GO/i)).toBeInTheDocument();
    expect(screen.getByText(/demand_pain/i)).toBeInTheDocument();
    expect(screen.getByText(/learning/i)).toBeInTheDocument();
  });

  it("renders INSUFFICIENT EVIDENCE explanation when missing evidence", () => {
    const insuff: VerdictResult = {
      ...sampleVerdict,
      verdict: "INSUFFICIENT_EVIDENCE",
      missing_evidence: ["Need at least 3 independent sources (found 1)."]
    };
    render(<VerdictCard verdict={insuff} />);
    expect(screen.getByTestId("verdict-badge")).toHaveTextContent("INSUFFICIENT_EVIDENCE");
    expect(screen.getByText(/Why INSUFFICIENT EVIDENCE/i)).toBeInTheDocument();
    expect(screen.getByText(/Need at least 3 independent sources/i)).toBeInTheDocument();
  });
});
