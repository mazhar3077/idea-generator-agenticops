# Idea Generator with GO / NO-GO (CS4032 Semester Project)

An interactive multi-agent decision-support system that helps students **Discover** and **Validate** software project and startup ideas using evidence-backed scoring, hard gates, deterministic verdicts, sensitivity analysis, and AgenticOps observability.

> **Current Status:** Phase 1 Foundation Complete (Core contracts, M11 Deterministic Verdict Engine, M2 Data/Cache/Migrations, M3 Orchestrator foundation, M1 Gateway + React UI, Dockerfiles, CI workflow, and foundational Kubernetes manifests).

---

## Quick Start (Local Windows / Linux Without Docker)

### 1. Backend Setup & Database Migration
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\alembic -c jobs\migrations\alembic.ini upgrade head
```

### 2. Run Backend API Gateway (port 8000)
```powershell
.\.venv\Scripts\uvicorn services.gateway.src.main:app --host 127.0.0.1 --port 8000
```

### 3. Run Frontend UI (port 5173)
```powershell
cd services/ui
npm install
npm run dev
```
Open `http://localhost:5173` (runtime API address configured via `services/ui/public/env.js`).

---

## Running Tests & Quality Checks

### Backend Unit, Integration & Lint/Type Checks
```powershell
.\.venv\Scripts\pytest tests -v
.\.venv\Scripts\ruff check schemas services tests jobs/migrations
.\.venv\Scripts\mypy schemas services/verdict_engine services/profile_cache services/orchestrator services/gateway
```

### Frontend Component Tests & Production Build
```powershell
cd services/ui
npm test
npm run build
```

---

## Documentation Index
- [Requirements Traceability Matrix](docs/REQUIREMENTS_TRACEABILITY.md)
- [Architecture Specification](docs/architecture/ARCHITECTURE.md)
- [Docker Image Inventory](docs/architecture/DOCKER_INVENTORY.md)
- [Kubernetes Deployment Inventory](docs/architecture/K8S_INVENTORY.md)
- [Evidence & Screenshot Index](docs/EVIDENCE_INDEX.md)
- [Submission Checklist](docs/SUBMISSION_CHECKLIST.md)
