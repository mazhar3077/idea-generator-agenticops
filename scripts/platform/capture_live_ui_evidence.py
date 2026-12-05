"""Capture genuine browser screenshots and live AgenticOps trace/replay evidence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from scripts.agenticops.replay_trace import replay_run_trace


def _wait_http(url: str, expected_substr: str = "", timeout_sec: float = 90.0) -> None:
    deadline = time.time() + timeout_sec
    with httpx.Client(trust_env=False, timeout=2.0) as client:
        while time.time() < deadline:
            try:
                r = client.get(url)
                if r.status_code == 200 and (not expected_substr or expected_substr in r.text):
                    return
            except Exception:
                pass
            time.sleep(0.6)
    raise TimeoutError(f"Server did not become ready at {url}")


def main() -> None:
    shots_dir = Path("docs/screenshots")
    shots_dir.mkdir(parents=True, exist_ok=True)
    demo_db = Path("data/demo_evidence.db")
    if demo_db.exists():
        demo_db.unlink()

    env = os.environ.copy()
    env["DATABASE_URL"] = "sqlite:///./data/demo_evidence.db"
    env["REDIS_URL"] = "memory://"
    env["USE_DEV_FIXTURES"] = "0"
    env["VERDICT_ENGINE_URL"] = "local"
    env["JWT_SECRET"] = "demo-evidence-secret-key-2026"

    gw_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "services.gateway.src.main:app", "--host", "127.0.0.1", "--port", "8019"],
        env=env,
    )
    ui_proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", "3019", "--bind", "127.0.0.1", "-d", "services/ui/dist"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    env_js = Path("services/ui/dist/env.js")
    orig_env_js = env_js.read_text(encoding="utf-8") if env_js.exists() else ""
    env_js.write_text('window.__ENV__ = { API_BASE_URL: "http://127.0.0.1:8019" };\n', encoding="utf-8")

    captured: list[str] = []
    try:
        _wait_http("http://127.0.0.1:8019/health", expected_substr="gateway", timeout_sec=90.0)
        _wait_http("http://127.0.0.1:3019/", expected_substr="root", timeout_sec=30.0)

        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="msedge",
                headless=True,
                args=["--proxy-bypass-list=127.0.0.1,localhost"],
            )
            page = browser.new_page(viewport={"width": 1366, "height": 900})
            page.on("requestfailed", lambda req: print("REQ_FAILED:", req.url, req.failure))
            page.on("pageerror", lambda err: print("PAGEERROR:", err))
            page.on("console", lambda msg: print("CONSOLE:", msg.type, msg.text) if msg.type == "error" else None)
            page.on("response", lambda resp: print("HTTP_ERR:", resp.status, resp.url) if resp.status >= 400 else None)
            page.goto("http://127.0.0.1:3019/", wait_until="networkidle")

            # 1. Register
            page.get_by_role("button", name="Get Started").click()
            page.locator("input").nth(0).fill("Mazhar Student")
            page.locator("input[type='email']").fill(f"mazhar_{int(time.time())}@nu.edu.pk")
            page.locator("input[type='password']").fill("strongpassword123")
            page.get_by_role("button", name="Register", exact=True).click()
            page.get_by_role("button", name="Save Profile").wait_for(timeout=15000)

            # 2. Profile Editor -> Save
            page.locator("input").nth(0).fill("python, react, docker, kubernetes")
            page.locator("input").nth(1).fill("devtools, ai-agents")
            page.screenshot(path=str(shots_dir / "ui_profile.png"), full_page=True)
            captured.append("docs/screenshots/ui_profile.png")
            page.get_by_role("button", name="Save Profile").click()
            page.get_by_text("Quick Actions").wait_for(timeout=10000)

            # 3. Discover Workflow (real KB + M7 + M8 + M9 + M11)
            page.get_by_role("button", name="Discover Ideas").click()
            page.get_by_role("button", name="Run Discover Workflow").click()
            page.get_by_text("Ranked Surviving Ideas").wait_for(timeout=45000)
            page.screenshot(path=str(shots_dir / "ui_discover_results.png"), full_page=True)
            captured.append("docs/screenshots/ui_discover_results.png")

            # 4. Validate Workflow (real KB + M9 + M11 + M13 traces)
            page.get_by_role("button", name="Validate", exact=True).click()
            page.locator("input").nth(0).fill("Local-First Pytest Flaky CI Triage CLI")
            page.locator("textarea").fill(
                "Offline-first CLI and GitHub PR bot clustering flaky pytest CI failures for small engineering teams."
            )
            page.locator("input").nth(1).fill("Small DevOps teams")
            page.locator("input[type='number']").fill("55")
            page.get_by_role("button", name="Run Validate Workflow").click()
            page.get_by_text("Live Agent Activity").wait_for(timeout=45000)
            page.get_by_text("(completed)").wait_for(timeout=45000)
            page.screenshot(path=str(shots_dir / "ui_live_agents.png"), full_page=False)
            captured.append("docs/screenshots/ui_live_agents.png")

            # Capture run_id from Live Agent Activity heading
            run_heading = page.locator("h3", has_text="Live Agent Activity").inner_text()
            run_id = run_heading.split("Run ")[1].split(" ")[0].strip()

            # Verdict Card screenshot
            vc = page.locator("[data-testid='verdict-card']").first
            vc.scroll_into_view_if_needed()
            page.screenshot(path=str(shots_dir / "ui_verdict_card.png"), full_page=True)
            captured.append("docs/screenshots/ui_verdict_card.png")

            # 5. Challenge flow (using pre-filled real KB evidence ID)
            claim_input = page.locator("input[placeholder*='Existing OSS']").first
            claim_input.fill("Existing developer testing tools already handle CI pipelines")
            page.get_by_role("button", name="Submit Challenge").click()
            time.sleep(1.5)
            page.screenshot(path=str(shots_dir / "ui_challenge.png"), full_page=True)
            captured.append("docs/screenshots/ui_challenge.png")

            # 6. What-If Version 2 (if Apply (v2) button is visible, else run a tighter-scope PIVOT idea)
            apply_btn = page.locator("button:has-text('Apply (v')").first
            if apply_btn.count() == 0:
                page.locator("input").nth(0).fill("Developer Log and Telemetry Summarizer")
                page.locator("textarea").fill("Local dashboard summarizing logs and metrics for engineering teams.")
                page.locator("input").nth(1).fill("Backend devs")
                page.locator("input[type='number']").fill("150")
                page.get_by_role("button", name="Run Validate Workflow").click()
                page.locator("button:has-text('Apply (v')").first.wait_for(timeout=30000)
                apply_btn = page.locator("button:has-text('Apply (v')").first
            if apply_btn.count() > 0:
                apply_btn.click()
                page.get_by_text("Version v2", exact=False).first.wait_for(timeout=15000)
                page.screenshot(path=str(shots_dir / "ui_whatif_v2.png"), full_page=True)
                captured.append("docs/screenshots/ui_whatif_v2.png")

            # 7. Insufficient Evidence flow
            page.locator("input").nth(0).fill("Unverified Niche App")
            page.locator("textarea").fill("Concept with thin_evidence so system must abstain honestly.")
            page.locator("input").nth(1).fill("Niche users")
            page.locator("input[type='number']").fill("30")
            page.get_by_role("button", name="Run Validate Workflow").click()
            page.get_by_text("INSUFFICIENT_EVIDENCE").first.wait_for(timeout=30000)
            page.screenshot(path=str(shots_dir / "ui_insufficient_evidence.png"), full_page=True)
            captured.append("docs/screenshots/ui_insufficient_evidence.png")

            # 8. Observability Dashboard (/metrics + /drift)
            page.get_by_role("button", name="Observability", exact=True).click()
            page.get_by_text("AgenticOps Metrics").wait_for(timeout=10000)
            page.get_by_text("KB & Verdict Drift Report").wait_for(timeout=10000)
            time.sleep(1.0)
            page.screenshot(path=str(shots_dir / "ops_dashboard.png"), full_page=True)
            captured.append("docs/screenshots/ops_dashboard.png")

            browser.close()

        # 9. Deterministic trace replay of the live Validate run_id
        replay_res = replay_run_trace(run_id)
        Path("eval/results/sample_trace_replay.json").write_text(
            json.dumps(replay_res, indent=2), encoding="utf-8"
        )
        print(json.dumps({"captured_screenshots": captured, "trace_replay": replay_res}, indent=2))
    finally:
        gw_proc.terminate()
        ui_proc.terminate()
        gw_proc.wait(timeout=5)
        ui_proc.wait(timeout=5)
        if orig_env_js:
            env_js.write_text(orig_env_js, encoding="utf-8")
        if demo_db.exists():
            try:
                demo_db.unlink()
            except PermissionError:
                pass


if __name__ == "__main__":
    main()
