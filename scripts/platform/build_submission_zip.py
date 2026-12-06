"""Build and integrity-verify the clean final CS4032 submission archive."""

from __future__ import annotations

import hashlib
import subprocess
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SUBMISSION_DIR = REPO_ROOT / "submission"
ZIP_PATH = SUBMISSION_DIR / "24i-3077_24i-3129_SCD_Project.zip"
MANIFEST_PATH = SUBMISSION_DIR / "MANIFEST.md"
CHECKSUMS_PATH = SUBMISSION_DIR / "checksums.sha256"

EXCLUDED_SEGMENTS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "submission",
}
EXCLUDED_EXTENSIONS = {".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".gguf", ".safetensors", ".pt", ".pth", ".bin", ".pem", ".key"}
EXCLUDED_NAMES = {".env", ".env.local", ".DS_Store", "Thumbs.db"}

REQUIRED_ARCHIVE_ENTRIES = [
    "README.md",
    ".env.example",
    "Jenkinsfile",
    "docker-compose.yml",
    "docs/reports/final_report.pdf",
    "docs/AI_USAGE_LOG.md",
    "docs/CONTRIBUTIONS.md",
    "docs/REQUIREMENTS_TRACEABILITY.md",
    "docs/EVIDENCE_INDEX.md",
    "docs/SUBMISSION_CHECKLIST.md",
    "docs/decisions/001-hybrid-rag.md",
    "docs/decisions/002-deterministic-verdict.md",
    "docs/decisions/003-qlora-scoring-model.md",
    "eval/results/finetune_comparison.json",
    "eval/results/train_experiments.json",
    "eval/results/platform_ci_evidence.json",
    "eval/results/retrieval_eval.json",
    "eval/results/verdict_tuning.json",
    "eval/results/full_eval_report.json",
    "docs/screenshots/jenkins_stage_view.png",
    "docs/screenshots/ui_verdict_card.png",
    "docs/screenshots/ops_dashboard.png",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _purpose_for(rel: str) -> str:
    if rel.startswith("docs/reports/"):
        return "Final academic project report PDF / generator"
    if rel.startswith("docs/decisions/"):
        return "Architecture Design Decision Record (ADR)"
    if rel.startswith("docs/screenshots/"):
        return "Genuine UI / Observability / Jenkins execution screenshot"
    if rel.startswith("docs/"):
        return "Project documentation, traceability, evidence index, or team record"
    if rel.startswith("k8s/"):
        return "Kubernetes manifest / Kustomize deployment configuration"
    if rel.startswith(".github/"):
        return "GitHub Actions CI/CD verification workflow"
    if rel.startswith("services/"):
        return "Microservice source code, tests, or Dockerfile"
    if rel.startswith("jobs/"):
        return "Batch job (ingestion, finetune, evaluation, migrations) or Dockerfile"
    if rel.startswith("eval/results/"):
        return "Observed evaluation JSON result, CI summary, or cluster/Jenkins log"
    if rel.startswith("eval/"):
        return "Retrieval / verdict evaluation dataset or test harness"
    if rel.startswith("data/"):
        return "KB snapshot or M10t fine-tuning split / review sheet"
    if rel.startswith("schemas/") or rel.startswith("rubrics/") or rel.startswith("prompts/") or rel.startswith("config/"):
        return "Versioned Pydantic contract, scoring rubric, prompt, or config"
    if rel.startswith("scripts/"):
        return "Automation, platform verification, or packaging script"
    if rel.startswith("tests/"):
        return "Automated unit, contract, behaviour, or integration test suite"
    return "Root project configuration, build, or setup guide"


def _is_excluded(rel: str) -> bool:
    p = Path(rel)
    if p.name in EXCLUDED_NAMES or p.name.startswith(".env.") and p.name != ".env.example":
        return True
    if p.suffix.lower() in EXCLUDED_EXTENSIONS:
        return True
    return any(part in EXCLUDED_SEGMENTS for part in p.parts)


def collect_project_files() -> list[Path]:
    """Collect tracked project files cleanly via git ls-files plus this packaging script."""
    out = subprocess.check_output(["git", "ls-files"], cwd=REPO_ROOT, text=True)
    rels = {line.strip().replace("\\", "/") for line in out.splitlines() if line.strip()}
    rels.add("scripts/platform/build_submission_zip.py")
    kept = [REPO_ROOT / r for r in sorted(rels) if not _is_excluded(r) and (REPO_ROOT / r).is_file()]
    return kept


def build_submission_archive() -> dict[str, object]:
    """Create submission ZIP, manifest, checksums, and verify archive integrity."""
    SUBMISSION_DIR.mkdir(parents=True, exist_ok=True)
    files = collect_project_files()

    manifest_lines = [
        "# Submission Archive Manifest - CS4032 Semester Project",
        "",
        f"**Archive:** `{ZIP_PATH.name}`  ",
        "**Team:** Syed Mazhar Nisar (24i-3077), Adnan Ali (24i-3129)  ",
        f"**Total Included Files:** {len(files)}",
        "",
        "| File Path | Size (Bytes) | SHA-256 | Purpose |",
        "|---|---|---|---|",
    ]
    checksum_lines: list[str] = []

    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fpath in files:
            rel = fpath.relative_to(REPO_ROOT).as_posix()
            digest = _sha256(fpath)
            size = fpath.stat().st_size
            zf.write(fpath, arcname=rel)
            manifest_lines.append(f"| `{rel}` | {size} | `{digest[:16]}...` | {_purpose_for(rel)} |")
            checksum_lines.append(f"{digest}  {rel}")

    zip_digest = _sha256(ZIP_PATH)
    checksum_lines.append(f"{zip_digest}  {ZIP_PATH.name}")
    manifest_lines.extend(["", f"**Archive SHA-256:** `{zip_digest}`", f"**Archive Size (Bytes):** {ZIP_PATH.stat().st_size}"])

    MANIFEST_PATH.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    CHECKSUMS_PATH.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        corrupt = zf.testzip()
        if corrupt is not None:
            raise RuntimeError(f"Corrupt ZIP member detected: {corrupt}")
        names = set(zf.namelist())
        bad_members = [n for n in names if _is_excluded(n)]
        if bad_members:
            raise RuntimeError(f"Excluded files found in archive: {bad_members[:5]}")
        missing = [req for req in REQUIRED_ARCHIVE_ENTRIES if req not in names]
        if missing:
            raise RuntimeError(f"Required files missing from archive: {missing}")

    top_dirs: dict[str, int] = {}
    for n in names:
        top = n.split("/", 1)[0] if "/" in n else "(root)"
        top_dirs[top] = top_dirs.get(top, 0) + 1

    return {
        "zip_path": str(ZIP_PATH),
        "zip_bytes": ZIP_PATH.stat().st_size,
        "zip_sha256": zip_digest,
        "file_count": len(names),
        "crc_check": "OK (None)",
        "top_level_counts": dict(sorted(top_dirs.items())),
    }


if __name__ == "__main__":
    import json

    print(json.dumps(build_submission_archive(), indent=2))
