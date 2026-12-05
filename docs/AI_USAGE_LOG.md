# AI Usage Log — CS4032 Semester Project

**Project:** Idea Generator with GO / NO-GO (`mazhar3077/idea-generator-agenticops`)  
**Policy:** Every AI-assisted artifact, dataset generation step, and test is verified locally via automated checks, schema validation, and human review where required (`>= 60` fine-tuning examples). No test results, metrics, or peer reviews are fabricated.

| Phase | Area / File(s) | AI Assistance Used | Human Verification & Edits Applied |
|---|---|---|---|
| Phase 0 | Architecture & Traceability (`docs/REQUIREMENTS_TRACEABILITY.md`, `docs/architecture/`) | Drafted module boundaries, Mermaid diagrams, and traceability matrix against assignment PDFs | Audited against `Semester_Project_Description.pdf` and `Semester_Project_Guide.pdf`; separated M8/M9 containers and verified M11 team capacity factor `0.75` |
| Phase 1 | M11 Verdict Engine, M2 DB/Cache, M3 Orchestrator, M1 Gateway & React UI | Scaffolded FastAPI services, SQLAlchemy 2 ORM models, Alembic migrations, and React 18 components | Verified deterministic M11 worked example 5.4, all 14 Phase 1 tests, live ASGI `/health`/`/ready`, and UI Vitest/build |
| Phase 2–3 | M4/M5 Tool Layer & Scouts, M6 Hybrid RAG, M6i Ingestion, M7–M9, M12, M13 | Implemented allow-list/sanitizer, HN/GitHub/YC collectors, Qdrant+BM25+RRF+CrossEncoder, 4 parallel scorers, Critic, JSONL traces/replay/drift | Ran live ingestion (**1,735** cards across YC/HN/GitHub), ran 22-query retrieval eval (**Recall@5=1.0, MRR=0.9545, NDCG@5=0.8164**), passed 32 pytest tests, opened PR #1 for `Adnan3974` review |
| Phase 4 | M10t Dataset/Notebook & M10 Scoring Model (`jobs/finetune/`, `services/scoring_model/`, `models/README.md`) | Built 396-row idea-split JSONL builder/validator, Colab QLoRA notebook (`Qwen2.5-1.5B-Instruct`), 3-way evaluator, and GGUF CPU service + fallback | Validated 0 idea leakage (`train=276/val=54/test=66`), kept `human_checked_count=0` honestly until Mazhar & Adnan review `data/finetune/human_review_sheet.csv`, documented GPU/API blockers |
