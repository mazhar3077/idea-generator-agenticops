"""Fast batch human-review local web console with keyboard shortcuts & autosave (never fabricates checks)."""

from __future__ import annotations

import argparse
import csv
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jobs.finetune.review_cli import import_human_review_csv

CSV_PATH = Path("data/finetune/human_review_sheet.csv")
DATA_DIR = Path("data/finetune")

_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>M10t Fast Human Review Console (72 Rows)</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; margin: 24px auto; max-width: 900px; background: #0f172a; color: #e2e8f0; }
  .bar { display: flex; justify-content: space-between; align-items: center; background: #1e293b; padding: 12px 16px; border-radius: 8px; margin-bottom: 16px; }
  .card { background: #1e293b; padding: 20px; border-radius: 8px; border: 1px solid #334155; }
  pre { white-space: pre-wrap; background: #0b1120; padding: 12px; border-radius: 6px; border: 1px solid #334155; font-size: 13px; }
  label { display: block; margin-top: 10px; font-size: 13px; color: #94a3b8; }
  input, select, textarea { width: 100%; padding: 8px; margin-top: 4px; background: #0b1120; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; box-sizing: border-box; }
  .btns { display: flex; gap: 10px; margin-top: 16px; flex-wrap: wrap; }
  button { padding: 10px 16px; border-radius: 6px; border: none; font-weight: 600; cursor: pointer; }
  .accept { background: #16a34a; color: #fff; }
  .nav { background: #334155; color: #f8fafc; }
  .badge { padding: 4px 10px; border-radius: 99px; font-size: 12px; font-weight: 700; }
  .done { background: #14532d; color: #86efac; }
  .todo { background: #451a03; color: #fde68a; }
</style>
</head>
<body>
<div class="bar">
  <div><strong>M10t Human Review Queue</strong> | <span id="prog">0 / 72 checked (min 60)</span></div>
  <div>
    Reviewer:
    <select id="reviewer" style="width:auto;display:inline-block;">
      <option value="mazhar3077">Syed Mazhar Nisar (mazhar3077)</option>
      <option value="Adnan3974">Adnan Ali (Adnan3974)</option>
    </select>
  </div>
</div>
<div class="card">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <h3 id="title" style="margin:0;">Loading...</h3>
    <span id="status" class="badge todo">UNCHECKED</span>
  </div>
  <label>Idea + Retrieved Evidence Preview</label>
  <pre id="preview"></pre>
  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
    <div><label>Score (0-5, keys 0..5)</label><input id="score" type="number" step="0.1" min="0" max="5" /></div>
    <div><label>Confidence (0-1)</label><input id="conf" type="number" step="0.05" min="0" max="1" /></div>
  </div>
  <label>Reasoning (grounded in evidence IDs)</label>
  <textarea id="reason" rows="3"></textarea>
  <label>Reviewer Notes (optional)</label>
  <input id="notes" type="text" placeholder="Optional disagreement or rubric note" />
  <div class="btns">
    <button class="accept" onclick="saveAndNext(true)">Accept & Save (A)</button>
    <button class="nav" onclick="go(-1)">Prev (K)</button>
    <button class="nav" onclick="go(1)">Next (J)</button>
    <button class="nav" onclick="jumpNextUnchecked()">Next Unchecked (U)</button>
  </div>
  <p style="font-size:12px;color:#94a3b8;margin-top:12px;">Shortcuts: <b>A</b>=Accept/Autosave & Next, <b>0-5</b>=Set Score, <b>J/K</b>=Next/Prev, <b>U</b>=Jump to next unchecked. Autosaves directly to CSV & JSONL.</p>
</div>
<script>
let rows = [], idx = 0;
async function load() {
  const res = await fetch('/api/rows');
  const data = await res.json();
  rows = data.rows;
  document.getElementById('prog').textContent = `${data.checked_count} / ${rows.length} checked (min 60)`;
  render();
}
function render() {
  const r = rows[idx]; if (!r) return;
  document.getElementById('title').textContent = `[${idx+1}/${rows.length}] ${r.example_id} (${r.split} | ${r.dimension})`;
  const st = document.getElementById('status');
  const chk = String(r.human_checked).toUpperCase() === 'TRUE';
  st.textContent = chk ? `CHECKED (${r.reviewer_github})` : 'UNCHECKED';
  st.className = 'badge ' + (chk ? 'done' : 'todo');
  document.getElementById('preview').textContent = r.idea_and_evidence_preview;
  document.getElementById('score').value = r.human_score || r.proposed_score;
  document.getElementById('conf').value = r.human_confidence || r.proposed_confidence;
  document.getElementById('reason').value = r.human_reason || r.proposed_reason;
  document.getElementById('notes').value = r.notes || '';
}
async function saveAndNext(markChecked) {
  const r = rows[idx];
  const payload = {
    example_id: r.example_id,
    human_score: document.getElementById('score').value,
    human_confidence: document.getElementById('conf').value,
    human_reason: document.getElementById('reason').value,
    notes: document.getElementById('notes').value,
    reviewer_github: document.getElementById('reviewer').value,
    human_checked: markChecked ? 'TRUE' : 'FALSE',
  };
  const res = await fetch('/api/save', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
  const data = await res.json();
  rows[idx] = data.row;
  document.getElementById('prog').textContent = `${data.checked_count} / ${rows.length} checked (min 60)`;
  if (idx < rows.length - 1) idx++;
  render();
}
function go(d) { idx = Math.max(0, Math.min(rows.length - 1, idx + d)); render(); }
function jumpNextUnchecked() {
  const f = rows.findIndex((r, i) => i > idx && String(r.human_checked).toUpperCase() !== 'TRUE');
  if (f >= 0) idx = f; else { const a = rows.findIndex(r => String(r.human_checked).toUpperCase() !== 'TRUE'); if (a >= 0) idx = a; }
  render();
}
document.addEventListener('keydown', (e) => {
  if (['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === 'a') { e.preventDefault(); saveAndNext(true); }
  else if (k === 'j') go(1);
  else if (k === 'k') go(-1);
  else if (k === 'u') jumpNextUnchecked();
  else if ('012345'.includes(k)) { document.getElementById('score').value = k; }
});
load();
</script>
</body>
</html>"""


def _read_csv_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        return fields, list(reader)


def _write_csv_rows(csv_path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def create_handler(csv_path: Path, data_dir: Path) -> type[BaseHTTPRequestHandler]:
    class ReviewHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/rows":
                _, rows = _read_csv_rows(csv_path)
                chk = sum(1 for r in rows if str(r.get("human_checked", "")).upper() == "TRUE" and r.get("reviewer_github"))
                self._send_json(200, {"rows": rows, "checked_count": chk})
                return
            body = _HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            if urlparse(self.path).path != "/api/save":
                self._send_json(404, {"error": "Not found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            fields, rows = _read_csv_rows(csv_path)
            updated_row = None
            for row in rows:
                if row["example_id"] == body["example_id"]:
                    for k in ("human_score", "human_confidence", "human_reason", "notes", "reviewer_github", "human_checked"):
                        if k in body:
                            row[k] = str(body[k])
                    updated_row = row
                    break
            if updated_row is None:
                self._send_json(404, {"error": "Example ID not found"})
                return
            _write_csv_rows(csv_path, fields, rows)
            summary = import_human_review_csv(csv_path=csv_path, data_dir=data_dir)
            self._send_json(200, {"row": updated_row, "checked_count": summary.get("imported_human_checked", 0)})

    return ReviewHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Start fast local M10t human-review web console.")
    parser.add_argument("--csv", default=str(CSV_PATH))
    parser.add_argument("--data-dir", default=str(DATA_DIR))
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), create_handler(Path(args.csv), Path(args.data_dir)))
    print(f"Human review UI running at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
