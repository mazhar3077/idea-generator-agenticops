"""Generate Final Academic Project Report PDF (Times New Roman, black text only, no headers/footers, no em dashes)."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_PDF = REPO_ROOT / "docs" / "reports" / "final_report.pdf"


def build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "Title": ParagraphStyle(
            "ReportTitle",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.black,
            spaceAfter=4,
        ),
        "Subtitle": ParagraphStyle(
            "ReportSubtitle",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=10,
            leading=13,
            textColor=colors.black,
            spaceAfter=8,
        ),
        "H1": ParagraphStyle(
            "H1",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=11.5,
            leading=14,
            textColor=colors.black,
            spaceBefore=8,
            spaceAfter=3,
        ),
        "Body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=9.5,
            leading=12.5,
            textColor=colors.black,
            spaceAfter=4,
        ),
        "Cell": ParagraphStyle(
            "Cell",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=8.5,
            leading=10.5,
            textColor=colors.black,
        ),
        "CellBold": ParagraphStyle(
            "CellBold",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=8.5,
            leading=10.5,
            textColor=colors.black,
        ),
        "Caption": ParagraphStyle(
            "Caption",
            parent=base["Normal"],
            fontName="Times-Italic",
            fontSize=9,
            leading=11,
            textColor=colors.black,
            spaceBefore=2,
            spaceAfter=8,
        ),
    }


def make_table(rows: list[list[str]], col_widths: list[float], styles: dict[str, ParagraphStyle]) -> Table:
    formatted = []
    for r_idx, row in enumerate(rows):
        st = styles["CellBold"] if r_idx == 0 else styles["Cell"]
        formatted.append([Paragraph(str(c), st) for c in row])
    tbl = Table(formatted, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


def build_report(out_path: Path = OUT_PDF) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = build_styles()
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )

    story: list = []

    def add_p(text: str, style: str = "Body") -> None:
        assert "\u2014" not in text, f"Em dash forbidden in report text: {text}"
        story.append(Paragraph(text, styles[style]))

    add_p("Idea Generator with GO / NO-GO: Final Project Report", "Title")
    add_p(
        "CS4032 Software Construction and Development (Fall 2026) | "
        "Syed Mazhar Nisar (24i-3077), Adnan Ali (24i-3129) | "
        "Repository: https://github.com/mazhar3077/idea-generator-agenticops",
        "Subtitle",
    )

    add_p("1. Executive Summary and Architectural Changes", "H1")
    add_p(
        "Idea Generator with GO / NO-GO is an end-to-end multi-agent software project advisory platform. "
        "Given a student profile (skills, weekly hours, duration, team size, compute tier, and goal) and either a niche "
        "exploration request (Discover) or a user-submitted concept (Validate), the system retrieves evidence from a "
        "multi-source knowledge base, scores six independent dimensions in parallel, and applies a deterministic rule "
        "engine (M11) to issue GO, PIVOT, NO-GO, or INSUFFICIENT_EVIDENCE verdicts. Relative to the baseline architecture "
        "in Semester_Project_Description.pdf, three refinements were implemented: (a) M8 ideation/debate and M9 validation "
        "scorers were isolated into separate containers (services/ideation and services/validators); (b) M10 scoring supports "
        "CPU GGUF serving with one schema retry and deterministic/hosted fallback so M1-M13 operate when a GPU checkpoint "
        "and deterministic/hosted fallback so M1-M13 operate when a GPU checkpoint is absent; and (c) Kubernetes "
        "(`kind` v0.27.0, Calico v3.28.2, `metrics-server`) and Jenkins (`v2.580.3` executing `Jenkinsfile`) "
        "verification workflows run inside GitHub Actions Linux runners because WSL2, Java 17+, and Docker Desktop are "
        "absent on the local Windows host."
    )

    add_p("2. System Modules and Container Architecture", "H1")
    add_p(
        "The system comprises 16 logical modules (M1-M14 plus M6i and M10t) packaged into 18 pinned, multi-stage, "
        "non-root Docker images. M1 (UI + Gateway) acts as the sole public entry point, while M5 (Tool Layer) is the "
        "only pod permitted outbound HTTPS traffic under Calico NetworkPolicy."
    )
    story.append(
        make_table(
            [
                ["Module", "Deliverable Unit", "Key Responsibility and Interfaces"],
                ["M1", "services/ui, services/gateway", "React 18 runtime UI (port 8080) and FastAPI Gateway exposing all 16 REST/SSE endpoints on port 8000."],
                ["M2", "services/profile_cache, jobs/migrations", "9-table SQLAlchemy 2 ORM + Alembic migrations; versioned Redis/memory cache keys."],
                ["M3", "services/orchestrator", "Discover (<= 3 debate rounds) and Validate state machines, clarifying Qs, budget pauses, SSE stream."],
                ["M4, M5", "services/scouts, services/tool_layer", "Official HN/GitHub/YC API scouts routed strictly via M5 allow-list, robots.txt, rate limit, HTML sanitizer."],
                ["M6, M6i", "services/knowledge_base, jobs/ingestion", "Hybrid RAG (Qdrant + BM25 + RRF + CrossEncoder); idempotent ingestion of 1,735 unique cards."],
                ["M7, M8, M9", "niche_analyst, ideation, validators", "TF-IDF/KMeans niche trends (M7); bounded debate (M8); 4 parallel 6-dim scorers citing card IDs (M9)."],
                ["M10, M10t", "scoring_model, jobs/finetune", "Qwen2.5-1.5B-Instruct QLoRA pipeline (396 examples, 66 ideas) and CPU inference with retry/fallback."],
                ["M11, M12, M13", "verdict_engine, critic, agenticops", "Deterministic M11 gates/weights/sensitivity/what-if; M12 claim/injection checks; M13 trace replay/drift/metrics."],
                ["M14", ".github/workflows, Jenkinsfile, k8s/", "18 non-root Dockerfiles, Trivy scans, kubeconform, Jenkins pipeline, Calico K8s manifests."],
            ],
            [0.85 * inch, 2.05 * inch, 4.30 * inch],
            styles,
        )
    )
    story.append(Spacer(1, 4))

    add_p("3. Deterministic Verdict Design, Weights, and Tuning (M11)", "H1")
    add_p(
        "Language models never decide final verdicts. M9/M10 output six evidence-grounded dimension scores (0-5) and "
        "confidences (0-1), and M11 applies four hard gates first: Evidence (>= 3 independent sources across >= 2 platforms), "
        "Feasibility (hours fit), Risk (no legal/safety blocker), and Duplicate (no same-user clone unless Differentiation >= 3). "
        "Weighted sum equals sum(weight * score) / 5 using goal presets: Startup (25/20/20/15/15/5), Portfolio "
        "(15/15/15/25/10/20), and Course Project (10/10/15/35/10/20). Confidence follows 0.7 * mean_conf + 0.3 * min(1, sources/5), "
        "returning INSUFFICIENT_EVIDENCE below 0.5. Thresholds are T_go = 70.0, T_no = 50.0, and floor = 1.5 across the first "
        "five dimensions. Challenge lowers matched dimension score by 0.5 (cap 1.0) and confidence by 0.1. Sensitivity runs "
        "14 perturbations (weights +/- 20% redistributed proportionally, weakest score +/- 1) to flag BORDERLINE outcomes."
    )
    add_p(
        "Worked Example Verification (Section 5.4): Portfolio profile with scores (Demand 3.5, Competition 2.0, "
        "Differentiation 3.0, Feasibility 4.0, Risk 3.5, Learning 4.5) yields 352.5 / 5 = 70.5 (GO). Lowering Feasibility "
        "weight by 20% (25 to 20, shared proportionally) drops the score to 69.9, flipping to PIVOT and flagging GO, BORDERLINE. "
        "Applying What Would Make This GO (raising Competition from 2.0 to 3.0) produces Version 2 with score 73.5, remaining "
        "above 70 (about 73.1) as a stable GO."
    )
    story.append(
        make_table(
            [
                ["Tuning Metric (20 Disjoint Cases)", "Before (Config w1: 70/50/1.5)", "After 90-Candidate CV Search (w1 Retained)"],
                ["Agreement / Matched", "0.70 (14 / 20)", "0.70 (14 / 20) - baseline retained"],
                ["False-GO Count / Rate on NO-GO", "0 / 0.0%", "0 / 0.0%"],
                ["Confusion Breakdown (Expected -> Actual)", "GO->GO: 9, GO->INSUF: 2, PIVOT->GO: 2, NO-GO->NO-GO: 3, NO-GO->INSUF: 2, INSUF->INSUF: 2", "Identical after 5-fold CV (highest safety parity)"],
            ],
            [2.05 * inch, 2.65 * inch, 2.50 * inch],
            styles,
        )
    )
    story.append(Spacer(1, 4))

    add_p("4. Knowledge Base and Hybrid RAG Evaluation (M6 / M6i)", "H1")
    add_p(
        "Live ingestion through M5 official API connectors collected 1,754 raw records, deduplicated to 1,735 unique idea "
        "cards and 4,769 indexed chunks across 3 platforms: YC (747), Hacker News (743), and GitHub (245). Only 1 malformed "
        "record was dropped. Hybrid search (Qdrant dense vectors + BM25 fused via RRF + ms-marco-MiniLM-L-6-v2 reranker) "
        "was evaluated against 22 hand-written queries (eval/retrieval/queries.jsonl):"
    )
    story.append(
        make_table(
            [
                ["Retrieval Mode (22 Queries, 1,735 Cards)", "Recall@5", "MRR", "NDCG@5"],
                ["Vector Only (Dense)", "0.9545", "0.8220", "0.7122"],
                ["BM25 Only (Keyword)", "1.0000", "1.0000", "0.7968"],
                ["Hybrid RRF (Before Rerank)", "0.9545", "0.8864", "0.7797"],
                ["Hybrid RRF + Cross-Encoder Rerank (Production)", "1.0000", "0.9545", "0.8164"],
            ],
            [3.3 * inch, 1.3 * inch, 1.3 * inch, 1.3 * inch],
            styles,
        )
    )
    story.append(Spacer(1, 4))

    add_p("5. Fine-Tuning Pipeline and Colab T4 Evaluation Results (M10 / M10t)", "H1")
    add_p(
        "Dataset (ft@v2): 396 deduplicated chat-JSONL examples spanning all 6 dimensions and all score anchors (0-5) over "
        "66 distinct ideas split strictly by idea ID (train: 276 rows / 46 ideas; val: 54 rows / 9 ideas; test: 66 rows / "
        "11 ideas; 0 leakage, 0 anomalies, and 0 invalid evidence IDs verified). Training on Google Colab Tesla T4 "
        "(14.56 GB, CUDA 13.0) ran a controlled QLoRA sweep comparing r=16/lr=2e-4 (train_loss=1.1783, val_loss=0.8105, "
        "469.05s) against r=32/lr=1e-4 (val_loss=0.8871, 492.32s) and merged the r=16 winner (best-scorer-merged). "
        "Serving container services/scoring_model/ exposes POST /score, /health, and /ready with 1 JSON retry and fallback."
    )
    story.append(
        make_table(
            [
                ["Model Variant (66 Test Rows)", "MAE", "Within-1-Pt", "JSON Valid", "Evid ID Valid", "Latency / Cost", "Execution Status"],
                ["Base: Qwen/Qwen2.5-1.5B-Instruct", "1.2758", "40.91%", "100.00%", "48.48%", "5,838 ms / $0", "EVALUATED (Colab T4 4-bit)"],
                ["Fine-Tuned: exp_1p5b_r16_lr2e4", "0.7468", "69.70%", "95.45%", "100.00%", "4,309 ms / $0", "EVALUATED (Colab T4 merged)"],
                ["Hosted: gemini-3.5-flash-lite", "1.5846", "45.45%", "98.48%", "100.00%", "969 ms / $0", "EVALUATED (AI Studio Free)"],
            ],
            [1.65 * inch, 0.55 * inch, 0.72 * inch, 0.65 * inch, 0.72 * inch, 0.85 * inch, 2.06 * inch],
            styles,
        )
    )
    add_p(
        "Observed Test Failure Analysis & Honest Status: Fine-tuning cut MAE by 41.5% (1.2758 to 0.7468) and raised valid KB "
        "evidence citations from 48.48% to 100.00% (demand_pain MAE 0.4773, differentiation 0.5545, competition 0.8150). "
        "Remaining failure cases illustrate why deterministic guardrails stay critical: on test index 2 (differentiation), "
        "the fine-tuned model predicted 3.7 vs expected 1.4 (error 2.3) despite citing real competitor cards, and "
        "feasibility kept MAE 1.3100 with 3/66 invalid JSON outputs overall (95.45% valid, handled by M10 schema retry and "
        "M11 deterministic hours formula). Compared against zero-shot Hosted gemini-3.5-flash-lite (MAE 1.5846, 969 ms, "
        "$0 Free Tier), the fine-tuned 1.5B scorer doubled accuracy on profile-bound dimensions (feasibility MAE 1.31 vs 2.65, "
        "learning 0.48 vs 2.30, risk 0.92 vs 2.01). Team verification completed 70/72 queued rows (human_checked_count = 70: "
        "mazhar3077 35, Adnan3974 35, covering all 66/66 test rows + 4 val rows)."
    )

    add_p("6. AgenticOps, Replay, Drift, and Behaviour Verification (M13)", "H1")
    add_p(
        "Every orchestrator step appends structured JSONL trace records with token counts, latency, USD cost, cache hit, "
        "and error flags. Live replay on run_ea7469a137 (5 traced steps) produced deterministic_match = true at $0.00 "
        "replay cost (eval/results/sample_trace_replay.json). Post-ingestion drift on 1,735 cards measured median age "
        "917.4 days with 5.9% published within 180 days, triggering a genuine freshness alert. Full evaluation passed "
        "4/4 behaviour checks (tools_used_ok, evidence_cited_ok, budget_kept_ok, injection_resisted_ok) alongside dedicated "
        "fault tests (invalid scorer JSON retry/fallback, tool timeout, empty source, poisoned HTML prompt injection)."
    )

    add_p("7. DevOps, CI/CD, and Kubernetes Platform Results (M14)", "H1")
    story.append(
        make_table(
            [
                ["Platform Gate", "Run / Artifact Evidence", "Observed Outcome"],
                ["GitHub Actions Failing Run", "PR #2 run 47519817274 (prior to CVE patch)", "Failed Trivy CRITICAL scan: PyJWT 2.10.1 CVE-2026-102268, Debian perl-base/libgnutls30, Alpine brotli-libs/openssl."],
                ["GitHub Actions Green Run", "PR #2 runs 47527935129, 47548067481, 47579369542", "21/21 pr-checks jobs passed: ruff, mypy, pytest, Vitest + Vite build, kubeconform -strict, 18 Docker builds + 0 Trivy CRITICAL CVEs."],
                ["Merge Conflict & Main Merges", "PR #3 (9ad92b5), PR #1 (ad48a66), PR #2 (498103e)", "Real CONFLICT (content) on DEPLOYMENT_NOTES.md resolved via PR #3; PR #1 and PR #2 (23/23 green checks) merged cleanly into main."],
                ["Jenkins Pipeline Verification", "Run 47548067439 & 47579369541 (Jenkins v2.580.3)", "Build #1 SUCCESS (8m34s, min-agreement 0.70); Build #2 FAILURE (7m11s, 0.99 threshold triggered post failure); 3 Stage View/build PNGs saved."],
                ["Kubernetes + Calico Cluster", "Run 47548067500 & 47579369568 (kind + Calico + metrics-server)", "postgres-0 & redis-0 Ready (Bound 2Gi/1Gi PVCs), db-migrate Complete, 6 core pods Running/Ready, POST /verdict -> GO 83.6."],
                ["NetworkPolicy & Rollback", "eval/results/k8s_verification/", "verdict-engine internal gateway 200 / external HTTPS timed out; tool-layer external HTTPS 200; bad-release-tag ImagePullBackOff -> rollout undo restored 9f959f7."],
            ],
            [1.65 * inch, 2.25 * inch, 3.30 * inch],
            styles,
        )
    )
    add_p(
        "Resource Requests, Limits, and Live kubectl top Measurements: Run 47548067500 deployed official metrics-server "
        "(--kubelet-insecure-tls) on kind, measuring node idea-k8s-control-plane at 254m CPU (12%) / 1912Mi RAM (24%) and "
        "all 8 pods (gateway 1m/247Mi, profile-cache 1m/70Mi, scouts 1m/50Mi, tool-layer 1m/50Mi, verdict-engine 13m/47Mi, "
        "postgres-0 7m/31Mi, redis-0 4m/3Mi, ui 1m/3Mi). All manifests enforce explicit requests/limits, RollingUpdate "
        "(maxUnavailable: 0), and /health + /ready probes."
    )

    add_p("8. Testing Summary, Known Limitations, and Conclusion", "H1")
    add_p(
        "Automated suite: pytest passes 46/46 checks (unit, contract, integration, 4 behaviour fault tests, retrieval "
        "quality gate, Phase 6 manifest tests, and Adnan3974's contribution/eval sanity tests); Vitest passes 2/2 "
        "VerdictCard component tests; production Vite build and ruff/mypy/kubeconform pass. Repository governance and "
        "team audit: the repository is public for marker access, main branch protection is enforced (enforce_admins: true, "
        "1 required PR approval, required status checks: lint-type-test, ui-tests, k8s-manifest-validate, kind-calico-deploy), "
        "GitHub Issues #4-#8 and #11 are linked to PRs, both members committed (mazhar3077 44+, Adnan 2) and reviewed each "
        "other's PRs (#9, #10), and docs/CONTRIBUTIONS.md records hours (~48h / ~14h), Adnan's 35/70 human reviews, and "
        "signatures (MAZE / ADNAN). Overall, the core M1-M14 platform, deterministic M11 engine, 1,735-card hybrid RAG, "
        "Colab T4 QLoRA + Gemini Free Tier 3-way evaluation, AgenticOps observability, real Jenkins Stage View pipelines, "
        "metrics-server measurements, and Calico-isolated Kubernetes deployment are built, integrated, and verified."
    )

    # Page break before Screenshot Appendix (excluded from 10-page limit per spec)
    story.append(PageBreak())
    add_p("Screenshot Appendix (Excluded from 10-Page Limit per Section 6.2)", "Title")
    add_p(
        "The screenshots below cover (1) Protected main branch status, approved PR checks, PR #3 merge-conflict resolution, "
        "and green/failing GitHub Actions runs, (2) all 8 live Vite React UI and AgenticOps Observability views captured "
        "against the 1,735-card knowledge base (scripts/platform/capture_live_ui_evidence.py), and (3) 3 real Jenkins "
        "v2.580.3 Stage View and build captures executing Jenkinsfile (run 47548067439).",
        "Body",
    )

    screenshots = [
        ("docs/screenshots/github_protected_branches.png", "Figure A1: Protected main branch status on GitHub (enforce_admins, 1 required PR approval, required CI checks)."),
        ("docs/screenshots/github_protected_main_pr.png", "Figure A2: Pull Request #9 showing Adnan3974 approval, green required checks, and linked Issue #7 under protected main."),
        ("docs/screenshots/github_merge_conflict_pr.png", "Figure A3: Merged PR #3 (demo/conflict-resolution, Closes #6) resolving real merge conflict in DEPLOYMENT_NOTES.md."),
        ("docs/screenshots/github_actions_green.png", "Figure A4: Green GitHub Actions pr-checks run 47579369542 (21/21 jobs: lint-type-test, ui-tests, kubeconform, 18 Trivy-clean images)."),
        ("docs/screenshots/github_actions_failing.png", "Figure A5: Failing GitHub Actions pr-checks run 47519817274 catching unpatched CRITICAL Trivy CVEs prior to security fix."),
        ("docs/screenshots/ui_profile.png", "Figure A6: Student Profile configuration view persisted to backend M2 database."),
        ("docs/screenshots/ui_discover_results.png", "Figure A7: Discover workflow ranked idea recommendations retrieved over M6 KB."),
        ("docs/screenshots/ui_live_agents.png", "Figure A8: Real-time SSE agent activity stream showing active stage, tool calls, and spend."),
        ("docs/screenshots/ui_verdict_card.png", "Figure A9: Complete Verdict Card (GO, score 80.7, STABLE, 4 gates, 6 dimensions with KB citations)."),
        ("docs/screenshots/ui_challenge.png", "Figure A10: Challenge flow invoking M12 Critic claim re-verification against KB evidence."),
        ("docs/screenshots/ui_whatif_v2.png", "Figure A11: Applied What-If improvement producing Version v2 (NO-GO 64.8 to GO 72.3)."),
        ("docs/screenshots/ui_insufficient_evidence.png", "Figure A12: INSUFFICIENT_EVIDENCE verdict stating missing sources/platforms without guessing."),
        ("docs/screenshots/ops_dashboard.png", "Figure A13: AgenticOps Observability dashboard showing /metrics and KB drift report alerts."),
        ("docs/screenshots/jenkins_stage_view.png", "Figure A14: Jenkins v2.580.3 Stage View executing repository Jenkinsfile (Build #1 SUCCESS, Build #2 FAILURE at Nightly Eval vs Baseline)."),
        ("docs/screenshots/jenkins_green.png", "Figure A15: Jenkins Build #1 SUCCESS status page (EVAL_MIN_AGREEMENT=0.70, duration 8 min 34 sec)."),
        ("docs/screenshots/jenkins_failing.png", "Figure A16: Jenkins Build #2 FAILURE status page (EVAL_MIN_AGREEMENT=0.99 triggering post failure stop)."),
    ]
    for idx, (rel_path, caption) in enumerate(screenshots, start=1):
        img_path = REPO_ROOT / rel_path
        if img_path.exists():
            img = Image(str(img_path), width=6.6 * inch, height=3.4 * inch, kind="proportional")
            story.append(img)
            add_p(caption, "Caption")
            if idx % 2 == 0 and idx < len(screenshots):
                story.append(PageBreak())

    doc.build(story)
    reader = PdfReader(str(out_path))
    return len(reader.pages)


if __name__ == "__main__":
    pages = build_report()
    print(f"Generated {OUT_PDF} ({pages} total pages including screenshot appendix)")
