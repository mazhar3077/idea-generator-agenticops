import React, { useState } from "react";
import type { EvidenceItem, VerdictResult } from "../types";

interface VerdictCardProps {
  verdict: VerdictResult;
  evidence?: EvidenceItem[];
  onApplyWhatIf?: (suggestion: { dimension?: string | null; delta_score: number; estimated_effort_hours?: number | null }) => void;
  onChallenge?: (dimension: string, claim: string, evidenceIds: string[]) => void;
}

export const VerdictCard: React.FC<VerdictCardProps> = ({
  verdict,
  evidence = [],
  onApplyWhatIf,
  onChallenge
}) => {
  const [chalDim, setChalDim] = useState<string>(verdict.weakest_dimension || "demand_pain");
  const [chalClaim, setChalClaim] = useState("");
  const [chalEvIds, setChalEvIds] = useState(evidence[0]?.evidence_id || "");

  const evidenceMap = new Map(evidence.map((e) => [e.evidence_id, e]));

  return (
    <div className="card" data-testid="verdict-card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
            <span className={`badge ${verdict.verdict}`} data-testid="verdict-badge">
              {verdict.verdict}
            </span>
            <span className="gate-pill" data-testid="stability-badge">
              {verdict.stability} ({verdict.sensitivity.flipped}/{verdict.sensitivity.runs} flips)
            </span>
            <span className="muted">Version v{verdict.version}</span>
          </div>
          <p style={{ margin: "0.5rem 0 0" }}>{verdict.summary_reason}</p>
        </div>
        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: "2rem", fontWeight: 800 }} data-testid="verdict-score">
            {verdict.score.toFixed(1)}
          </div>
          <div className="muted">Confidence: {(verdict.confidence * 100).toFixed(0)}%</div>
        </div>
      </div>

      {verdict.verdict === "INSUFFICIENT_EVIDENCE" && (
        <div className="error-box" style={{ borderColor: "#6366f1", background: "rgba(99,102,241,0.15)", marginTop: "1rem" }}>
          <strong>Why INSUFFICIENT EVIDENCE (No Guessing):</strong>
          <ul>
            {verdict.missing_evidence.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div style={{ marginTop: "1rem" }}>
        <strong>Hard Gates</strong>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.4rem" }}>
          {verdict.gate_details.map((g) => (
            <div key={g.gate} className={`gate-pill ${g.status}`} title={g.reason}>
              {g.gate.toUpperCase()}: {g.status.toUpperCase()} — {g.reason}
            </div>
          ))}
        </div>
      </div>

      <div style={{ marginTop: "1.2rem" }}>
        <strong>Six Dimension Scores</strong> (Weakest: <code>{verdict.weakest_dimension}</code>)
        <div className="grid-2" style={{ marginTop: "0.6rem" }}>
          {verdict.scores.map((s) => (
            <div key={s.dimension} style={{ background: "var(--surface-alt)", padding: "0.75rem", borderRadius: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <strong>{s.dimension}</strong>
                <span>
                  {s.score.toFixed(1)} / 5.0 (wt {verdict.weights[s.dimension]}%)
                </span>
              </div>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${(s.score / 5) * 100}%` }} />
              </div>
              <div className="muted">{s.reason}</div>
              <div style={{ marginTop: "0.35rem", display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                {s.evidence_ids.map((eid) => {
                  const ev = evidenceMap.get(eid);
                  return ev ? (
                    <a
                      key={eid}
                      href={ev.url}
                      target="_blank"
                      rel="noreferrer"
                      className="gate-pill"
                      style={{ color: "var(--accent)", textDecoration: "none" }}
                      title={ev.quote}
                    >
                      {eid} ({ev.source})
                    </a>
                  ) : (
                    <span key={eid} className="gate-pill">
                      {eid}
                    </span>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {verdict.what_would_make_go.length > 0 && (
        <div style={{ marginTop: "1.2rem" }}>
          <strong>What Would Make This GO?</strong>
          <div style={{ marginTop: "0.5rem", display: "grid", gap: "0.5rem" }}>
            {verdict.what_would_make_go.map((sug) => (
              <div
                key={sug.change_id}
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.75rem", background: "var(--surface-alt)", padding: "0.65rem", borderRadius: "8px" }}
              >
                <div>
                  <div>{sug.change}</div>
                  <div className="muted">
                    Projected: {sug.new_score.toFixed(1)} — {sug.new_verdict} ({sug.new_stability})
                  </div>
                </div>
                {onApplyWhatIf && (
                  <button
                    className="btn"
                    type="button"
                    onClick={() =>
                      onApplyWhatIf({
                        dimension: sug.dimension,
                        delta_score: sug.delta_score,
                        estimated_effort_hours: sug.estimated_effort_hours
                      })
                    }
                  >
                    Apply (v{verdict.version + 1})
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {onChallenge && (
        <div style={{ marginTop: "1.2rem", borderTop: "1px solid var(--border)", paddingTop: "0.9rem" }}>
          <strong>Challenge a Claim (M12 Critic)</strong>
          <div className="grid-2" style={{ marginTop: "0.5rem" }}>
            <div className="field">
              <label>Dimension</label>
              <select value={chalDim} onChange={(e) => setChalDim(e.target.value)}>
                {verdict.scores.map((s) => (
                  <option key={s.dimension} value={s.dimension}>
                    {s.dimension}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>Supporting Evidence IDs (comma separated)</label>
              <input
                value={chalEvIds}
                onChange={(e) => setChalEvIds(e.target.value)}
                placeholder="card_dev_hn01#c0"
              />
            </div>
          </div>
          <div className="field">
            <label>Counter-Claim</label>
            <input
              value={chalClaim}
              onChange={(e) => setChalClaim(e.target.value)}
              placeholder="e.g. Existing OSS CI runners already group flaky failures"
            />
          </div>
          <button
            className="btn secondary"
            type="button"
            onClick={() => {
              if (!chalClaim.trim()) return;
              const ids = chalEvIds
                .split(",")
                .map((x) => x.trim())
                .filter(Boolean);
              onChallenge(chalDim, chalClaim, ids);
              setChalClaim("");
            }}
          >
            Submit Challenge
          </button>
        </div>
      )}

      <div className="muted" style={{ marginTop: "1rem", fontSize: "0.78rem" }}>
        Versions — Engine: <code>{verdict.versions.engine}</code> | Rubrics:{" "}
        <code>{verdict.versions.rubrics}</code> | Weights: <code>{verdict.versions.profile_weights}</code> |
        KB: <code>{verdict.versions.kb_collection}</code>
      </div>
    </div>
  );
};
