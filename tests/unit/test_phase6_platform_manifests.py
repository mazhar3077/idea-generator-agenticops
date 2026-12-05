"""Unit checks for Phase 6 Docker, GitHub Actions, Jenkinsfile, and Kubernetes manifests."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_DOCKERFILES: dict[str, str] = {
    "gateway": "services/gateway/Dockerfile",
    "ui": "services/ui/Dockerfile",
    "verdict-engine": "services/verdict_engine/Dockerfile",
    "orchestrator": "services/orchestrator/Dockerfile",
    "profile-cache": "services/profile_cache/Dockerfile",
    "migrations": "jobs/migrations/Dockerfile",
    "tool-layer": "services/tool_layer/Dockerfile",
    "scouts": "services/scouts/Dockerfile",
    "knowledge-base": "services/knowledge_base/Dockerfile",
    "ingestion": "jobs/ingestion/Dockerfile",
    "niche-analyst": "services/niche_analyst/Dockerfile",
    "ideation": "services/ideation/Dockerfile",
    "validators": "services/validators/Dockerfile",
    "critic": "services/critic/Dockerfile",
    "agenticops": "services/agenticops/Dockerfile",
    "evaluation": "jobs/evaluation/Dockerfile",
    "scoring-model": "services/scoring_model/Dockerfile",
    "finetune": "jobs/finetune/Dockerfile",
}


def test_all_18_dockerfiles_are_multistage_nonroot_and_pinned() -> None:
    assert len(EXPECTED_DOCKERFILES) == 18
    for name, rel_path in EXPECTED_DOCKERFILES.items():
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        from_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("FROM ")]
        assert len(from_lines) >= 2, f"{name} Dockerfile must be multi-stage"
        for fl in from_lines:
            assert ":latest" not in fl, f"{name} must use pinned base image tag: {fl}"
        assert "USER " in text, f"{name} Dockerfile must run as non-root USER"


def test_ci_workflows_and_jenkinsfile_cover_18_images_and_sha_tags() -> None:
    pr_checks = yaml.safe_load((REPO_ROOT / ".github/workflows/pr-checks.yml").read_text(encoding="utf-8"))
    matrix_items = pr_checks["jobs"]["docker-and-scan"]["strategy"]["matrix"]["include"]
    names = {item["name"]: item["dockerfile"] for item in matrix_items}
    assert names == EXPECTED_DOCKERFILES

    k8s_verify = yaml.safe_load((REPO_ROOT / ".github/workflows/k8s-verify.yml").read_text(encoding="utf-8"))
    assert "kind-calico-deploy" in k8s_verify["jobs"]

    jenkinsfile = (REPO_ROOT / "Jenkinsfile").read_text(encoding="utf-8")
    for required in ("pollSCM", "GIT_SHA", "push_images.sh", "smoke_test.sh", "check_eval.sh", "Pipeline failed, nothing promoted"):
        assert required in jenkinsfile, f"Jenkinsfile missing {required}"

    for script_name in ("push_images.sh", "smoke_test.sh", "check_eval.sh", "test_network_policy.sh", "demo_rollout_rollback.sh"):
        raw = (REPO_ROOT / "scripts/platform" / script_name).read_bytes()
        assert b"\r\n" not in raw, f"{script_name} must use LF line endings for Linux runners"


def test_kubernetes_manifests_complete_with_network_isolation_and_rollout_safety() -> None:
    k8s_files = list((REPO_ROOT / "k8s").rglob("*.yaml"))
    assert len(k8s_files) >= 24

    kinds_by_name: dict[tuple[str, str], dict] = {}
    for yf in k8s_files:
        docs = [d for d in yaml.safe_load_all(yf.read_text(encoding="utf-8")) if d]
        for doc in docs:
            kind = doc["kind"]
            meta = doc["metadata"]
            name = meta["name"]
            if kind != "Namespace":
                assert meta.get("namespace") == "idea-validator", f"{yf} {kind}/{name} missing namespace"
            kinds_by_name[(kind, name)] = doc

    for required_key in [
        ("Namespace", "idea-validator"),
        ("StatefulSet", "postgres"),
        ("StatefulSet", "redis"),
        ("StatefulSet", "qdrant"),
        ("ConfigMap", "verdict-config"),
        ("ConfigMap", "budgets-config"),
        ("Secret", "app-secrets"),
        ("Ingress", "idea-ingress"),
        ("HorizontalPodAutoscaler", "gateway-hpa"),
        ("Job", "db-migrate"),
        ("Job", "kb-initial-ingest"),
        ("Job", "eval-harness"),
        ("CronJob", "scout-hn"),
        ("CronJob", "kb-scheduled-ingest"),
        ("NetworkPolicy", "default-deny-egress"),
        ("NetworkPolicy", "allow-dns-and-internal"),
        ("NetworkPolicy", "allow-tool-layer-egress"),
    ]:
        assert required_key in kinds_by_name, f"Missing Kubernetes object {required_key}"

    tool_egress = kinds_by_name[("NetworkPolicy", "allow-tool-layer-egress")]
    assert tool_egress["spec"]["podSelector"]["matchLabels"] == {"app": "tool-layer"}

    for dep_name in ("gateway", "verdict-engine", "ui", "orchestrator", "profile-cache", "tool-layer"):
        dep = kinds_by_name[("Deployment", dep_name)]
        container = dep["spec"]["template"]["spec"]["containers"][0]
        assert ":latest" not in container["image"]
        assert "readinessProbe" in container
        assert "livenessProbe" in container
        assert "limits" in container.get("resources", {})
        if dep_name in ("gateway", "verdict-engine", "ui", "orchestrator", "profile-cache", "tool-layer"):
            assert dep["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
