import React, { useEffect, useState } from "react";
import { api, getApiBaseUrl } from "./api";
import { VerdictCard } from "./components/VerdictCard";
import type {
  CompareResponse,
  IdeaRecord,
  IdeaVersionRecord,
  RunStatus,
  StudentProfile,
  VerdictResult
} from "./types";

type View = "landing" | "auth" | "dashboard" | "profile" | "discover" | "validate" | "history" | "compare" | "runs" | "observability";

export const App: React.FC = () => {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("iv_token"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("register");
  const [view, setView] = useState<View>(() => (localStorage.getItem("iv_token") ? "dashboard" : "landing"));
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [skillsText, setSkillsText] = useState("python, react");
  const [interestsText, setInterestsText] = useState("devtools");

  const [nicheWish, setNicheWish] = useState("devtools");
  const [discoverRun, setDiscoverRun] = useState<RunStatus | null>(null);

  const [valTitle, setValTitle] = useState("");
  const [valDesc, setValDesc] = useState("");
  const [valTarget, setValTarget] = useState("");
  const [valEffort, setValEffort] = useState("");
  const [activeRun, setActiveRun] = useState<RunStatus | null>(null);
  const [liveEvents, setLiveEvents] = useState<string[]>([]);
  const [clarifyAnswers, setClarifyAnswers] = useState<Record<string, string>>({});

  const [ideas, setIdeas] = useState<IdeaRecord[]>([]);
  const [selectedVerdict, setSelectedVerdict] = useState<VerdictResult | null>(null);
  const [versions, setVersions] = useState<IdeaVersionRecord[]>([]);
  const [compareLeft, setCompareLeft] = useState("");
  const [compareRight, setCompareRight] = useState("");
  const [compareRes, setCompareRes] = useState<CompareResponse | null>(null);
  const [runs, setRuns] = useState<RunStatus[]>([]);
  const [metrics, setMetrics] = useState<Record<string, unknown> | null>(null);
  const [drift, setDrift] = useState<Record<string, unknown> | null>(null);

  useEffect(() => {
    if (!token) return;
    api
      .getProfile(token)
      .then((p) => {
        setProfile(p);
        setSkillsText(p.skills.join(", "));
        setInterestsText(p.interests.join(", "));
      })
      .catch(() => {
        localStorage.removeItem("iv_token");
        setToken(null);
      });
  }, [token]);

  const subscribeRunEvents = (runId: string) => {
    setLiveEvents([]);
    if (typeof EventSource === "undefined") return;
    const es = new EventSource(`${getApiBaseUrl()}/runs/${runId}/events`);
    es.onmessage = (ev) => setLiveEvents((prev) => [...prev, ev.data]);
    es.addEventListener("step", (ev) => setLiveEvents((prev) => [...prev, (ev as MessageEvent).data]));
    es.addEventListener("done", () => es.close());
    es.onerror = () => es.close();
  };

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        authMode === "register"
          ? await api.register(email, password, fullName)
          : await api.login(email, password);
      localStorage.setItem("iv_token", res.access_token);
      setToken(res.access_token);
      setView("profile");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !profile) return;
    setError(null);
    setLoading(true);
    try {
      const updated = await api.updateProfile(token, {
        skills: skillsText.split(",").map((s) => s.trim()).filter(Boolean),
        interests: interestsText.split(",").map((s) => s.trim()).filter(Boolean),
        hours_per_week: profile.hours_per_week,
        weeks_available: profile.weeks_available,
        team_size: profile.team_size,
        compute: profile.compute,
        goal: profile.goal,
        preferred_niche: profile.preferred_niche || null
      });
      setProfile(updated);
      setView("dashboard");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleValidate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    setLoading(true);
    try {
      const run = await api.validate(token, {
        title: valTitle,
        description: valDesc,
        target_user: valTarget,
        estimated_effort_hours: valEffort ? Number(valEffort) : null
      });
      setActiveRun(run);
      subscribeRunEvents(run.run_id);
      if (run.result && (run.result as { verdict?: VerdictResult }).verdict) {
        setSelectedVerdict((run.result as { verdict: VerdictResult }).verdict);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleDiscover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    setLoading(true);
    try {
      const run = await api.discover(token, nicheWish || null);
      setDiscoverRun(run);
      subscribeRunEvents(run.run_id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const loadHistory = async () => {
    if (!token) return;
    const list = await api.listIdeas(token);
    setIdeas(list);
    if (list.length >= 2) {
      setCompareLeft(list[0].idea_id);
      setCompareRight(list[1].idea_id);
    }
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">Idea Validator — GO / NO-GO</div>
        <nav className="nav-links">
          {!token ? (
            <>
              <button className={`nav-btn ${view === "landing" ? "active" : ""}`} onClick={() => setView("landing")}>
                Home
              </button>
              <button className={`nav-btn ${view === "auth" ? "active" : ""}`} onClick={() => setView("auth")}>
                Login / Register
              </button>
            </>
          ) : (
            <>
              {(["dashboard", "discover", "validate", "profile", "history", "compare", "runs", "observability"] as View[]).map(
                (v) => (
                  <button
                    key={v}
                    className={`nav-btn ${view === v ? "active" : ""}`}
                    onClick={() => {
                      setView(v);
                      if (v === "history" || v === "compare") void loadHistory();
                      if (v === "runs" && token) void api.listRuns(token).then(setRuns);
                      if (v === "observability") {
                        void api.getMetrics().then(setMetrics);
                        void api.getDrift().then(setDrift);
                      }
                    }}
                  >
                    {v.charAt(0).toUpperCase() + v.slice(1)}
                  </button>
                )
              )}
              <button
                className="nav-btn"
                onClick={() => {
                  localStorage.removeItem("iv_token");
                  setToken(null);
                  setView("landing");
                }}
              >
                Logout
              </button>
            </>
          )}
        </nav>
      </header>

      <main className="main-container">
        {error && <div className="error-box">{error}</div>}
        {loading && <div className="card">Running workflow...</div>}

        {view === "landing" && (
          <div className="card">
            <h1>Evidence-Backed Project Discovery & GO / NO-GO Validation</h1>
            <p className="muted">
              Discover gaps from real engineering sources or validate your own startup, portfolio, or course project
              with deterministic scoring, hard gates, sensitivity checks, and versioned What-If analysis.
            </p>
            <button className="btn" onClick={() => setView("auth")}>
              Get Started
            </button>
          </div>
        )}

        {view === "auth" && (
          <div className="card" style={{ maxWidth: 460 }}>
            <h2>{authMode === "register" ? "Create Account" : "Sign In"}</h2>
            <form onSubmit={handleAuth}>
              {authMode === "register" && (
                <div className="field">
                  <label>Full Name</label>
                  <input value={fullName} onChange={(e) => setFullName(e.target.value)} required />
                </div>
              )}
              <div className="field">
                <label>Email</label>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
              <div className="field">
                <label>Password (min 8 chars)</label>
                <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
              </div>
              <div style={{ display: "flex", gap: "0.75rem" }}>
                <button className="btn" type="submit">
                  {authMode === "register" ? "Register" : "Login"}
                </button>
                <button
                  className="btn secondary"
                  type="button"
                  onClick={() => setAuthMode(authMode === "register" ? "login" : "register")}
                >
                  Switch to {authMode === "register" ? "Login" : "Register"}
                </button>
              </div>
            </form>
          </div>
        )}

        {view === "dashboard" && profile && (
          <div className="grid-2">
            <div className="card">
              <h2>Student Profile (v{profile.profile_version})</h2>
              <p className="muted">
                Goal: <strong>{profile.goal}</strong> | Capacity: {profile.hours_per_week}h/wk x {profile.weeks_available}w
                (Team {profile.team_size}) | Compute: {profile.compute}
              </p>
              <button className="btn secondary" onClick={() => setView("profile")}>
                Edit Profile
              </button>
            </div>
            <div className="card">
              <h2>Quick Actions</h2>
              <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
                <button className="btn" onClick={() => setView("discover")}>
                  Discover Ideas
                </button>
                <button className="btn secondary" onClick={() => setView("validate")}>
                  Validate Own Idea
                </button>
              </div>
            </div>
          </div>
        )}

        {view === "profile" && profile && (
          <div className="card">
            <h2>Student Profile (v{profile.profile_version})</h2>
            <form onSubmit={handleSaveProfile} className="grid-2">
              <div className="field">
                <label>Skills (comma-separated)</label>
                <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
              </div>
              <div className="field">
                <label>Interests (comma-separated)</label>
                <input value={interestsText} onChange={(e) => setInterestsText(e.target.value)} />
              </div>
              <div className="field">
                <label>Hours per week (per member)</label>
                <input
                  type="number"
                  value={profile.hours_per_week}
                  onChange={(e) => setProfile({ ...profile, hours_per_week: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label>Weeks available</label>
                <input
                  type="number"
                  value={profile.weeks_available}
                  onChange={(e) => setProfile({ ...profile, weeks_available: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label>Team size</label>
                <input
                  type="number"
                  value={profile.team_size}
                  onChange={(e) => setProfile({ ...profile, team_size: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label>Goal</label>
                <select
                  value={profile.goal}
                  onChange={(e) => setProfile({ ...profile, goal: e.target.value as StudentProfile["goal"] })}
                >
                  <option value="startup">Startup</option>
                  <option value="portfolio">Portfolio</option>
                  <option value="course_project">Course Project</option>
                </select>
              </div>
              <div className="field">
                <label>Compute</label>
                <select
                  value={profile.compute}
                  onChange={(e) => setProfile({ ...profile, compute: e.target.value as StudentProfile["compute"] })}
                >
                  <option value="laptop">Laptop</option>
                  <option value="free_gpu">Free GPU (Colab/Kaggle)</option>
                  <option value="paid">Paid Cloud</option>
                </select>
              </div>
              <div className="field">
                <label>Preferred Niche</label>
                <input
                  value={profile.preferred_niche || ""}
                  onChange={(e) => setProfile({ ...profile, preferred_niche: e.target.value })}
                />
              </div>
              <div>
                <button className="btn" type="submit">
                  Save Profile
                </button>
              </div>
            </form>
          </div>
        )}

        {view === "discover" && (
          <div>
            <div className="card">
              <h2>Discover Ideas</h2>
              <form onSubmit={handleDiscover}>
                <div className="field">
                  <label>Preferred Niche (optional)</label>
                  <input value={nicheWish} onChange={(e) => setNicheWish(e.target.value)} placeholder="devtools, education..." />
                </div>
                <button className="btn" type="submit">
                  Run Discover Workflow
                </button>
              </form>
            </div>
            {discoverRun?.result && (
              <div>
                <h3>Ranked Surviving Ideas</h3>
                {((discoverRun.result as { ideas?: { idea_id: string; title: string; description: string; verdict: VerdictResult; evidence: RunStatus["evidence"] }[] }).ideas || []).map((item) => (
                  <div key={item.idea_id}>
                    <h4>{item.title}</h4>
                    <p className="muted">{item.description}</p>
                    <VerdictCard verdict={item.verdict} evidence={item.evidence} />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {view === "validate" && (
          <div>
            <div className="card">
              <h2>Validate an Idea</h2>
              <form onSubmit={handleValidate}>
                <div className="field">
                  <label>Idea Title</label>
                  <input value={valTitle} onChange={(e) => setValTitle(e.target.value)} required minLength={3} />
                </div>
                <div className="field">
                  <label>Description</label>
                  <textarea rows={3} value={valDesc} onChange={(e) => setValDesc(e.target.value)} required minLength={10} />
                </div>
                <div className="grid-2">
                  <div className="field">
                    <label>Target User (optional; triggers clarification if blank)</label>
                    <input value={valTarget} onChange={(e) => setValTarget(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Estimated Effort Hours (optional)</label>
                    <input type="number" value={valEffort} onChange={(e) => setValEffort(e.target.value)} />
                  </div>
                </div>
                <button className="btn" type="submit">
                  Run Validate Workflow
                </button>
              </form>
            </div>

            {activeRun && (
              <div className="card">
                <h3>Live Agent Activity — Run <code>{activeRun.run_id}</code> ({activeRun.status})</h3>
                <div className="muted">Cost: ${activeRun.total_cost_usd.toFixed(4)} | Tokens: {activeRun.total_tokens}</div>
                <ul>
                  {activeRun.traces.map((t) => (
                    <li key={t.step_id}>
                      <strong>[{t.agent}]</strong> {t.tool} ({t.kind}) — {t.output} ({t.latency_ms} ms)
                    </li>
                  ))}
                </ul>
                {liveEvents.length > 0 && (
                  <div className="muted">SSE Events received: {liveEvents.length}</div>
                )}

                {activeRun.status === "awaiting_clarification" && token && (
                  <div style={{ marginTop: "1rem" }}>
                    <h4>Clarifying Questions</h4>
                    {activeRun.questions.map((q) => (
                      <div key={q.question_id} className="field">
                        <label>{q.prompt}</label>
                        <input
                          value={clarifyAnswers[q.field] || ""}
                          onChange={(e) => setClarifyAnswers({ ...clarifyAnswers, [q.field]: e.target.value })}
                          placeholder={q.options.join(" / ")}
                        />
                      </div>
                    ))}
                    <button
                      className="btn"
                      onClick={async () => {
                        const updated = await api.answerRun(token, activeRun.run_id, clarifyAnswers);
                        setActiveRun(updated);
                        if (updated.result && (updated.result as { verdict?: VerdictResult }).verdict) {
                          setSelectedVerdict((updated.result as { verdict: VerdictResult }).verdict);
                        }
                      }}
                    >
                      Submit Answers
                    </button>
                  </div>
                )}

                {activeRun.status === "awaiting_approval" && activeRun.pending_approval && token && (
                  <div className="error-box" style={{ borderColor: "#f59e0b", background: "rgba(245,158,11,0.12)" }}>
                    <strong>Budget Approval Required:</strong> {activeRun.pending_approval.reason} (Est. $
                    {activeRun.pending_approval.estimated_cost_usd})
                    <div style={{ marginTop: "0.6rem", display: "flex", gap: "0.5rem" }}>
                      <button
                        className="btn"
                        onClick={async () => {
                          const updated = await api.approveRun(token, activeRun.run_id, true, "User approved");
                          setActiveRun(updated);
                          if (updated.result && (updated.result as { verdict?: VerdictResult }).verdict) {
                            setSelectedVerdict((updated.result as { verdict: VerdictResult }).verdict);
                          }
                        }}
                      >
                        Approve
                      </button>
                      <button
                        className="btn secondary"
                        onClick={async () => {
                          const updated = await api.approveRun(token, activeRun.run_id, false, "Declined");
                          setActiveRun(updated);
                        }}
                      >
                        Decline
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {selectedVerdict && token && (
              <VerdictCard
                verdict={selectedVerdict}
                evidence={activeRun?.evidence || []}
                onApplyWhatIf={async (sug) => {
                  const v2 = await api.applyWhatIf(token, selectedVerdict.idea_id, {
                    dimension: sug.dimension || undefined,
                    delta_score: sug.delta_score,
                    revised_effort_hours: sug.estimated_effort_hours || undefined
                  });
                  setSelectedVerdict(v2);
                }}
                onChallenge={async (dim, claim, ids) => {
                  const res = await api.challengeIdea(token, selectedVerdict.idea_id, {
                    dimension: dim,
                    claim,
                    evidence_ids: ids
                  });
                  setSelectedVerdict(res.updated_verdict);
                }}
              />
            )}
          </div>
        )}

        {view === "history" && (
          <div className="card">
            <h2>Idea History & Versions</h2>
            {ideas.length === 0 && <p className="muted">No saved ideas yet. Run Discover or Validate first.</p>}
            {ideas.map((idea) => (
              <div key={idea.idea_id} style={{ padding: "0.75rem 0", borderBottom: "1px solid var(--border)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <div>
                    <strong>{idea.title}</strong> <span className="muted">({idea.source}, v{idea.latest_version})</span>
                  </div>
                  <div style={{ display: "flex", gap: "0.5rem" }}>
                    {idea.verdict && <span className={`badge ${idea.verdict.verdict}`}>{idea.verdict.verdict} ({idea.verdict.score.toFixed(1)})</span>}
                    {token && (
                      <button
                        className="btn secondary"
                        onClick={async () => {
                          const vs = await api.getVersions(token, idea.idea_id);
                          setVersions(vs);
                        }}
                      >
                        Versions
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
            {versions.length > 0 && (
              <div style={{ marginTop: "1rem" }}>
                <h3>Versions</h3>
                {versions.map((v) => (
                  <div key={v.version} className="gate-pill" style={{ marginBottom: "0.4rem" }}>
                    v{v.version}: {v.verdict?.verdict} ({v.verdict?.score.toFixed(1)})
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {view === "compare" && token && (
          <div className="card">
            <h2>Compare Two Ideas (6 Dimensions)</h2>
            <div className="grid-2">
              <div className="field">
                <label>Left Idea</label>
                <select value={compareLeft} onChange={(e) => setCompareLeft(e.target.value)}>
                  {ideas.map((i) => (
                    <option key={i.idea_id} value={i.idea_id}>
                      {i.title}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Right Idea</label>
                <select value={compareRight} onChange={(e) => setCompareRight(e.target.value)}>
                  {ideas.map((i) => (
                    <option key={i.idea_id} value={i.idea_id}>
                      {i.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <button
              className="btn"
              onClick={async () => {
                if (compareLeft && compareRight) {
                  setCompareRes(await api.compare(token, compareLeft, compareRight));
                }
              }}
            >
              Compare
            </button>
            {compareRes && (
              <div style={{ marginTop: "1rem" }}>
                <p>Score Delta (Left - Right): <strong>{compareRes.score_delta}</strong></p>
                <div className="grid-2">
                  {Object.entries(compareRes.dimension_deltas).map(([dim, delta]) => (
                    <div key={dim} className="gate-pill">
                      {dim}: {delta > 0 ? `+${delta}` : delta}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {view === "runs" && (
          <div className="card">
            <h2>Run History</h2>
            {runs.map((r) => (
              <div key={r.run_id} className="gate-pill" style={{ marginBottom: "0.4rem" }}>
                {r.run_id} — {r.workflow} — {r.status} — ${r.total_cost_usd.toFixed(4)}
              </div>
            ))}
          </div>
        )}

        {view === "observability" && (
          <div className="grid-2">
            <div className="card">
              <h2>AgenticOps Metrics</h2>
              {metrics && (
                <div className="grid-2" style={{ marginBottom: "0.75rem" }}>
                  <div className="gate-pill">Total Runs: {String(metrics.total_runs ?? 0)}</div>
                  <div className="gate-pill">Avg Cost/Run: ${String(metrics.avg_cost_usd_per_run ?? 0)}</div>
                  <div className="gate-pill">Fallback Rate: {String(metrics.fallback_rate ?? 0)}</div>
                  <div className="gate-pill">Blocked Injections: {String(metrics.blocked_injections ?? 0)}</div>
                </div>
              )}
              <pre>{JSON.stringify(metrics, null, 2)}</pre>
            </div>
            <div className="card">
              <h2>KB & Verdict Drift Report</h2>
              <pre>{JSON.stringify(drift, null, 2)}</pre>
            </div>
          </div>
        )}
      </main>
    </div>
  );
};
