"""Side-by-side AI-draft + Human Verification review console for M10t."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from jobs.finetune.review_cli import import_human_review_csv

CSV_PATH = Path("data/finetune/human_review_sheet.csv")
DATA_DIR = Path("data/finetune")
SNAPSHOT_PATH = Path("data/snapshots/kb_cards.jsonl")
RUBRICS_DIR = Path("rubrics")
DRAFTS_PATH = Path("data/finetune/ai_review_drafts.json")

EXTRA_FIELDS = [
    "assigned_to",
    "review_decision",
    "uncertain",
    "evidence_flag",
    "reasoning_flag",
    "evidence_inspected",
    "reviewed_at",
]

_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>M10t Side-by-Side AI Draft & Human Verification</title>
<style>
  :root { --bg:#0b1120; --panel:#162033; --ink:#090e1a; --line:#2b3952; --text:#e2e8f0; --muted:#94a3b8; }
  * { box-sizing: border-box; }
  body { font-family: system-ui, -apple-system, sans-serif; margin: 16px auto; max-width: 1320px; padding: 0 14px; background: var(--bg); color: var(--text); }
  .bar { display: flex; flex-wrap: wrap; gap: 10px; justify-content: space-between; align-items: center; background: var(--panel); padding: 12px 16px; border-radius: 10px; border: 1px solid var(--line); margin-bottom: 12px; }
  .stats { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12.5px; margin-top: 6px; }
  .pill { background: var(--ink); border: 1px solid var(--line); padding: 4px 10px; border-radius: 99px; }
  .filters { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
  .fbtn { background: var(--panel); color: var(--text); border: 1px solid var(--line); padding: 6px 11px; border-radius: 7px; font-size: 12.5px; cursor: pointer; }
  .fbtn.active { background: #2563eb; border-color: #60a5fa; color: #fff; }
  .cols { display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 14px; align-items: start; }
  @media (max-width: 960px) { .cols { grid-template-columns: 1fr; } }
  .card { background: var(--panel); padding: 16px; border-radius: 10px; border: 1px solid var(--line); margin-bottom: 12px; }
  .attn { border-color: #f59e0b; box-shadow: 0 0 0 1px #f59e0b33; }
  .box { background: var(--ink); border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; margin-top: 6px; font-size: 13px; line-height: 1.45; white-space: pre-wrap; }
  h3, h4 { margin: 0 0 6px 0; }
  label { display: block; margin-top: 10px; font-size: 11.5px; color: var(--muted); font-weight: 700; text-transform: uppercase; letter-spacing: .04em; }
  input[type=number], input[type=text], select, textarea { width: 100%; padding: 8px 10px; margin-top: 4px; background: var(--ink); color: #f8fafc; border: 1px solid #475569; border-radius: 6px; font-size: 13.5px; }
  .btns { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  button { padding: 8px 13px; border-radius: 7px; border: 1px solid transparent; font-weight: 600; cursor: pointer; font-size: 13px; }
  .ai-btn { background: #16a34a; color: #fff; }
  .mod-btn { background: #0f766e; color: #fff; }
  .cor-btn { background: #2563eb; color: #fff; }
  .unc-btn { background: #b45309; color: #fff; }
  .nav { background: #334155; color: #f8fafc; }
  .flag { background: var(--ink); color: #fca5a5; border-color: #7f1d1d; }
  .flag.active { background: #991b1b; color: #fff; }
  .sp { padding: 5px 11px; background: var(--ink); color: var(--text); border: 1px solid #475569; border-radius: 6px; font-size: 12.5px; }
  .sp.active { background: #2563eb; border-color: #60a5fa; color: #fff; }
  .badge { padding: 4px 10px; border-radius: 99px; font-size: 12px; font-weight: 700; }
  .done { background: #14532d; color: #86efac; }
  .edited { background: #1e3a8a; color: #93c5fd; }
  .amb { background: #451a03; color: #fde68a; }
  .todo { background: #1e293b; border: 1px solid #64748b; color: #cbd5e1; }
  .warn { background: #451a03; color: #fde68a; border: 1px solid #b45309; padding: 8px 10px; border-radius: 8px; font-size: 12.5px; margin-bottom: 10px; }
  details { background: var(--ink); border: 1px solid var(--line); border-radius: 8px; padding: 9px 12px; margin-top: 8px; }
  summary { cursor: pointer; font-weight: 600; font-size: 13px; }
  a { color: #60a5fa; }
  .err { color: #fca5a5; font-size: 13px; margin-top: 8px; font-weight: 600; }
  .chkline { display: flex; align-items: center; gap: 8px; background: #0f172a; border: 1px solid #334155; padding: 9px 11px; border-radius: 8px; margin-top: 10px; font-size: 13px; }
</style>
</head>
<body>
<div class="bar">
  <div>
    <strong>M10t AI-Draft + Human Verification Dashboard</strong>
    <div style="font-size:12px;color:var(--muted);">Per Guide 6.1, each example is one (idea, evidence, dimension) row. AI drafts never count until a human inspects and submits.</div>
    <div class="stats" id="stats">Loading progress...</div>
  </div>
  <div style="display:flex;gap:8px;align-items:center;">
    <button class="nav" onclick="toggleRubric()">Rubric Guide</button>
    <select id="reviewer" style="width:auto;">
      <option value="mazhar3077">Syed Mazhar Nisar (mazhar3077)</option>
      <option value="Adnan3974">Adnan Ali (Adnan3974)</option>
    </select>
  </div>
</div>

<div class="filters" id="filterBar">
  <button class="fbtn active" data-f="all" onclick="setFilter('all')">All Rows (72)</button>
  <button class="fbtn" data-f="mazhar" onclick="setFilter('mazhar')">Mazhar's Assigned (36)</button>
  <button class="fbtn" data-f="adnan" onclick="setFilter('adnan')">Adnan's Assigned (36)</button>
  <button class="fbtn" data-f="pending" onclick="setFilter('pending')">Pending Review</button>
  <button class="fbtn" data-f="completed" onclick="setFilter('completed')">Completed Review</button>
  <button class="fbtn" data-f="differs" onclick="setFilter('differs')">AI Differs from Model</button>
  <button class="fbtn" data-f="evidence_issues" onclick="setFilter('evidence_issues')">Evidence / Attention</button>
  <button class="fbtn" data-f="uncertain" onclick="setFilter('uncertain')">Uncertain Rows</button>
</div>

<div class="card" id="rubricBox" style="display:none;">
  <h4 id="rubricTitle">Rubric Reference</h4>
  <div id="rubricAnchors" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;font-size:12.5px;"></div>
</div>

<div class="cols">
  <!-- LEFT COLUMN: Idea + Original Model + AI Audit + Evidence -->
  <div>
    <div class="card" id="leftCard">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <h3 id="title">Loading...</h3>
        <span id="status" class="badge todo">UNREVIEWED</span>
      </div>
      <div id="assignBanner" style="font-size:12.5px;color:var(--muted);margin-bottom:8px;"></div>
      <div id="attentionBanner" class="warn" style="display:none;"></div>

      <label>Idea Name & Description</label>
      <div class="box" id="ideaBox"></div>

      <label>Concise AI Audit vs Original Model</label>
      <div class="box" id="aiSummaryBox"></div>

      <details>
        <summary>Expand Detailed AI Reasoning & Audit Checks</summary>
        <div class="box" id="aiDetailBox"></div>
      </details>

      <label>Evidence Cards (Full KB Content & Source URLs)</label>
      <div id="evidenceCards"></div>
    </div>
  </div>

  <!-- RIGHT COLUMN: Side-by-Side Comparison & Human Decision -->
  <div>
    <div class="card">
      <h4>Side-by-Side Comparison</h4>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:8px;">
        <div class="box" id="origCol" style="margin-top:0;"></div>
        <div class="box" id="aiCol" style="margin-top:0;"></div>
      </div>
    </div>

    <div class="card">
      <h4>Your Human Decision (Explicit Inspection Required)</h4>
      <div class="chkline">
        <input type="checkbox" id="chkInspected" style="width:auto;" />
        <label for="chkInspected" style="margin:0;text-transform:none;font-size:13px;color:var(--text);font-weight:500;">
          I personally inspected the KB evidence cards and both the model prediction and AI audit.
        </label>
      </div>

      <label>Final Human Score (0 to 5)</label>
      <div class="score-pills" style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;" id="scorePills">
        <button type="button" class="sp" onclick="setScore(0)">0</button>
        <button type="button" class="sp" onclick="setScore(1)">1</button>
        <button type="button" class="sp" onclick="setScore(2)">2</button>
        <button type="button" class="sp" onclick="setScore(3)">3</button>
        <button type="button" class="sp" onclick="setScore(4)">4</button>
        <button type="button" class="sp" onclick="setScore(5)">5</button>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
        <div><label>Numeric Score</label><input id="score" type="number" step="0.1" min="0" max="5" /></div>
        <div><label>Confidence (0-1)</label><input id="conf" type="number" step="0.05" min="0" max="1" /></div>
      </div>

      <label>Human Explanation / Justification (Required when changing or rejecting AI/model)</label>
      <textarea id="reason" rows="3" placeholder="Enter your brief explanation grounded in KB evidence IDs..."></textarea>

      <label>Issue Flags</label>
      <div class="btns" style="margin-top:6px;">
        <button type="button" id="btnEvFlag" class="flag" onclick="toggleFlag('ev')">Flag Invalid / Insufficient Evidence</button>
        <button type="button" id="btnReFlag" class="flag" onclick="toggleFlag('re')">Flag Incorrect Reasoning</button>
      </div>

      <label>Reviewer Comments (optional)</label>
      <input id="notes" type="text" placeholder="Optional note..." />
      <div id="msgErr" class="err"></div>

      <div class="btns">
        <button type="button" class="ai-btn" onclick="submitDecision('approved_ai')">Approve AI Recommendation</button>
        <button type="button" class="mod-btn" onclick="submitDecision('accepted_model')">Accept Original Model Score</button>
        <button type="button" class="cor-btn" onclick="submitDecision('corrected')">Correct Score / Reject AI</button>
        <button type="button" class="unc-btn" onclick="submitDecision('uncertain')">Uncertain / Skip Later</button>
      </div>
      <div class="btns">
        <button type="button" class="nav" onclick="go(-1)">Previous (K)</button>
        <button type="button" class="nav" onclick="go(1)">Next (J)</button>
      </div>
    </div>
  </div>
</div>

<script>
let allRows = [], viewRows = [], rubrics = {}, filterMode = 'all', idx = 0, evFlag = false, reFlag = false;

function matchesFilter(r) {
  const chk = String(r.human_checked).toUpperCase() === 'TRUE';
  const unc = String(r.uncertain).toUpperCase() === 'TRUE';
  const draft = r.ai_draft || {};
  const rec = draft.ai_recommendation || {};
  const ev = draft.evidence || {};
  if (filterMode === 'mazhar') return r.assigned_to === 'mazhar3077';
  if (filterMode === 'adnan') return r.assigned_to === 'Adnan3974';
  if (filterMode === 'pending') return !chk && !unc;
  if (filterMode === 'completed') return chk;
  if (filterMode === 'differs') return !!rec.differs_from_model;
  if (filterMode === 'evidence_issues') return !!rec.needs_careful_attention || !!rec.suggest_evidence_flag || !ev.relevant_to_idea || ev.insufficient_evidence;
  if (filterMode === 'uncertain') return unc && !chk;
  return true;
}

function setFilter(f) {
  filterMode = f;
  document.querySelectorAll('#filterBar .fbtn').forEach(b => b.classList.toggle('active', b.dataset.f === f));
  viewRows = allRows.filter(matchesFilter);
  idx = 0;
  render();
}

function toggleRubric() {
  const b = document.getElementById('rubricBox');
  b.style.display = b.style.display === 'none' ? 'block' : 'none';
}

function updateStats(s) {
  document.getElementById('stats').innerHTML =
    `<span class="pill">Completed genuine reviews: <b>${s.checked_count}/60</b> (Remaining: <b>${s.remaining}</b>)</span>` +
    `<span class="pill">Mazhar: <b>${s.mazhar_checked}/36</b> | Adnan: <b>${s.adnan_checked}/36</b></span>` +
    `<span class="pill">Accepted Model: <b>${s.accepted_model_count}</b> | Approved AI: <b>${s.approved_ai_count}</b> | Corrected: <b>${s.corrected_count}</b></span>` +
    `<span class="pill">Flagged issues: <b>${s.flagged_count}</b> | Uncertain/skipped: <b>${s.uncertain_count}</b> | Unique ideas: <b>${s.unique_ideas_checked}/12</b></span>`;
}

async function load() {
  const res = await fetch('/api/rows');
  const data = await res.json();
  allRows = data.rows;
  rubrics = data.rubrics || {};
  updateStats(data.stats);
  setFilter('all');
}

function setScore(v) {
  document.getElementById('score').value = v;
  document.querySelectorAll('#scorePills .sp').forEach((el, i) => el.classList.toggle('active', Math.round(v) === i));
}

function toggleFlag(kind) {
  if (kind === 'ev') evFlag = !evFlag; else reFlag = !reFlag;
  document.getElementById('btnEvFlag').classList.toggle('active', evFlag);
  document.getElementById('btnReFlag').classList.toggle('active', reFlag);
}

function render() {
  if (viewRows.length === 0) {
    document.getElementById('title').textContent = 'No rows match this filter';
    return;
  }
  const r = viewRows[idx];
  const draft = r.ai_draft || {};
  const rec = draft.ai_recommendation || {};
  const cs = rec.concise_summary || {};
  const chk = String(r.human_checked).toUpperCase() === 'TRUE';
  const unc = String(r.uncertain).toUpperCase() === 'TRUE';

  document.getElementById('msgErr').textContent = '';
  document.getElementById('title').textContent = `[${idx+1}/${viewRows.length}] ${r.example_id} (${r.split} | ${r.dimension})`;
  document.getElementById('assignBanner').textContent = `Assigned Reviewer: ${r.assigned_to || 'Unassigned'} | AI Attention Flag: ${rec.needs_careful_attention ? 'NEEDS CAREFUL REVIEW' : 'Routine Check'} | AI Confidence: ${rec.ai_confidence ?? 'n/a'}`;

  const ab = document.getElementById('attentionBanner');
  document.getElementById('leftCard').classList.toggle('attn', !!rec.needs_careful_attention);
  if (rec.needs_careful_attention) {
    ab.style.display = 'block';
    ab.textContent = `Careful Attention Needed: ${cs.why_it_matters || ''}`;
  } else {
    ab.style.display = 'none';
  }

  const st = document.getElementById('status');
  if (chk && r.review_decision === 'corrected') { st.textContent = `COMPLETED: CORRECTED (${r.reviewer_github})`; st.className = 'badge edited'; }
  else if (chk && r.review_decision === 'approved_ai') { st.textContent = `COMPLETED: APPROVED AI (${r.reviewer_github})`; st.className = 'badge done'; }
  else if (chk) { st.textContent = `COMPLETED: ACCEPTED MODEL (${r.reviewer_github})`; st.className = 'badge done'; }
  else if (unc) { st.textContent = 'UNCERTAIN / SKIPPED (0 COUNT)'; st.className = 'badge amb'; }
  else { st.textContent = 'PENDING REVIEW'; st.className = 'badge todo'; }

  document.getElementById('ideaBox').textContent = `${draft.idea_name || r.idea_id}\n${draft.idea_description || r.idea_and_evidence_preview}`;

  const checklist = (cs.human_verification_checklist || []).map((x, i) => `  ${i+1}. ${x}`).join('\n');
  document.getElementById('aiSummaryBox').innerHTML =
    `<b>Original model decision:</b> ${cs.original_model_decision || ''}\n` +
    `<b>AI review recommendation:</b> ${cs.ai_review_recommendation || ''}\n` +
    `<b>Evidence check:</b> ${cs.evidence_check || ''}\n` +
    `<b>Why it matters:</b> ${cs.why_it_matters || ''}\n` +
    `<b>Human verification checklist:</b>\n${checklist}`;

  document.getElementById('aiDetailBox').textContent =
    `${cs.detailed_explanation || ''}\n\nAudit Flags: ${JSON.stringify(draft.ai_checks || {}, null, 2)}`;

  document.getElementById('origCol').innerHTML =
    `<b>ORIGINAL MODEL</b>\nScore: <b>${r.proposed_score}/5</b> (conf ${r.proposed_confidence})\nReason: ${r.proposed_reason}`;
  document.getElementById('aiCol').innerHTML =
    `<b>AI AUDIT DRAFT</b>\nRecommended: <b>${rec.recommended_score ?? r.proposed_score}/5</b> (${rec.recommended_action || 'Accept'})\nDiffers from model: <b>${rec.differs_from_model ? 'YES' : 'NO'}</b>`;

  const cardsDiv = document.getElementById('evidenceCards');
  const cards = (draft.evidence && draft.evidence.cards) || r.evidence_cards || [];
  if (cards.length === 0) {
    cardsDiv.innerHTML = `<div class="box" style="color:#fde68a;">Zero KB evidence cards linked (Insufficient Evidence scenario).</div>`;
  } else {
    cardsDiv.innerHTML = cards.map((c, i) => `
      <details ${i === 0 ? 'open' : ''}>
        <summary>[${c.id}] ${c.name} (${c.source} | ${c.stage || 'n/a'} | ${(c.published_at || '').slice(0, 10)})</summary>
        <div style="font-size:12.5px;margin-top:6px;line-height:1.45;">
          <div><b>URL:</b> <a href="${c.url}" target="_blank" rel="noreferrer">${c.url}</a></div>
          <div><b>Summary:</b> ${c.summary}</div>
          <div><b>Problem:</b> ${c.problem}</div>
          <div style="color:var(--muted);margin-top:4px;"><b>Snapshot Text:</b> ${c.text}</div>
        </div>
      </details>
    `).join('');
  }

  document.getElementById('chkInspected').checked = chk && String(r.evidence_inspected).toUpperCase() === 'TRUE';
  const defaultScore = chk ? Number(r.human_score) : Number(rec.recommended_score ?? r.proposed_score);
  setScore(defaultScore);
  document.getElementById('conf').value = chk ? r.human_confidence : (rec.recommended_confidence ?? r.proposed_confidence);
  document.getElementById('reason').value = chk ? r.human_reason : (rec.differs_from_model ? (cs.why_it_matters || r.proposed_reason) : r.proposed_reason);
  document.getElementById('notes').value = r.notes || '';

  evFlag = chk || unc ? String(r.evidence_flag).toUpperCase() === 'TRUE' : !!rec.suggest_evidence_flag;
  reFlag = chk || unc ? String(r.reasoning_flag).toUpperCase() === 'TRUE' : !!rec.suggest_reasoning_flag;
  document.getElementById('btnEvFlag').classList.toggle('active', evFlag);
  document.getElementById('btnReFlag').classList.toggle('active', reFlag);

  const rub = rubrics[r.dimension] || {};
  document.getElementById('rubricTitle').textContent = `Rubric Anchors for '${r.dimension}' (0-5 scale)`;
  const anc = rub.anchors || {};
  document.getElementById('rubricAnchors').innerHTML = ['5','4','3','2','1','0']
    .filter(k => anc[k] !== undefined)
    .map(k => `<div class="box" style="margin:0;"><b>Score ${k}:</b> ${anc[k]}</div>`)
    .join('');
}

async function submitDecision(decision) {
  const r = viewRows[idx];
  const draft = r.ai_draft || {};
  const rec = draft.ai_recommendation || {};
  const cs = rec.concise_summary || {};
  const errEl = document.getElementById('msgErr');

  if (decision !== 'uncertain' && !document.getElementById('chkInspected').checked) {
    errEl.textContent = 'Check "I personally inspected the KB evidence cards..." before submitting a genuine review.';
    return;
  }

  let scoreVal = Number(document.getElementById('score').value);
  let confVal = Number(document.getElementById('conf').value);
  let reasonVal = document.getElementById('reason').value.trim();

  if (decision === 'approved_ai') {
    scoreVal = Number(rec.recommended_score ?? scoreVal);
    confVal = Number(rec.recommended_confidence ?? confVal);
    if (!reasonVal) reasonVal = cs.why_it_matters || r.proposed_reason;
  } else if (decision === 'accepted_model') {
    scoreVal = Number(r.proposed_score);
    confVal = Number(r.proposed_confidence);
    if (!reasonVal) reasonVal = r.proposed_reason;
  } else if (decision === 'corrected') {
    const baseScore = Number(rec.recommended_score ?? r.proposed_score);
    if (!reasonVal || (Math.abs(scoreVal - baseScore) > 0.001 && reasonVal === String(r.proposed_reason).trim())) {
      errEl.textContent = 'Provide a short human justification whenever correcting a score or rejecting the AI recommendation.';
      return;
    }
  }

  const payload = {
    example_id: r.example_id,
    human_score: scoreVal,
    human_confidence: confVal,
    human_reason: reasonVal,
    notes: document.getElementById('notes').value.trim(),
    reviewer_github: document.getElementById('reviewer').value,
    human_checked: decision !== 'uncertain' ? 'TRUE' : 'FALSE',
    uncertain: decision === 'uncertain' ? 'TRUE' : 'FALSE',
    review_decision: decision,
    evidence_flag: evFlag ? 'TRUE' : 'FALSE',
    reasoning_flag: reFlag ? 'TRUE' : 'FALSE',
    evidence_inspected: decision !== 'uncertain' ? 'TRUE' : 'FALSE',
  };
  const res = await fetch('/api/save', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
  const data = await res.json();
  const updated = { ...r, ...data.row, ai_draft: r.ai_draft, evidence_cards: r.evidence_cards };
  const masterIdx = allRows.findIndex(x => x.example_id === r.example_id);
  if (masterIdx >= 0) allRows[masterIdx] = updated;
  viewRows[idx] = updated;
  updateStats(data.stats);
  if (idx < viewRows.length - 1) idx++;
  render();
}

function go(d) { idx = Math.max(0, Math.min(viewRows.length - 1, idx + d)); render(); }
document.addEventListener('keydown', (e) => {
  if (['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === 'j') go(1);
  else if (k === 'k') go(-1);
});
load();
</script>
</body>
</html>"""


def _read_csv_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        for col in EXTRA_FIELDS:
            if col not in fields:
                fields.append(col)
        rows = []
        for r in reader:
            for col in EXTRA_FIELDS:
                r.setdefault(col, "FALSE" if col in ("uncertain", "evidence_flag", "reasoning_flag", "evidence_inspected") else "")
            rows.append(r)
        return fields, rows


def _write_csv_rows(csv_path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _load_enrichment(
    data_dir: Path,
    snapshot_path: Path,
    rubrics_dir: Path,
    drafts_path: Path,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    drafts: dict[str, Any] = {}
    if drafts_path.exists():
        drafts = dict((json.loads(drafts_path.read_text(encoding="utf-8")) or {}).get("drafts") or {})

    cards_by_id: dict[str, dict[str, Any]] = {}
    if snapshot_path.exists():
        for line in snapshot_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                cards_by_id[str(c["id"])] = c

    rubrics: dict[str, Any] = {}
    if rubrics_dir.exists():
        for p in sorted(rubrics_dir.glob("*.yaml")):
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            if "dimension" in data:
                anc = {str(k): v for k, v in (data.get("anchors") or {}).items()}
                rubrics[str(data["dimension"])] = {"version": data.get("version", 1), "anchors": anc}

    return drafts, cards_by_id, rubrics


def _compute_stats(rows: list[dict[str, str]], target: int = 60) -> dict[str, Any]:
    checked_rows = [
        r
        for r in rows
        if str(r.get("human_checked", "")).upper() == "TRUE"
        and str(r.get("uncertain", "")).upper() != "TRUE"
        and str(r.get("evidence_inspected", "TRUE")).upper() in ("TRUE", "")
        and str(r.get("reviewer_github", "")).strip()
    ]
    approved_ai = sum(1 for r in checked_rows if r.get("review_decision") == "approved_ai")
    accepted_model = sum(1 for r in checked_rows if r.get("review_decision") in ("accepted_model", "accepted", ""))
    corrected = sum(1 for r in checked_rows if r.get("review_decision") == "corrected")
    flagged = sum(
        1
        for r in rows
        if str(r.get("evidence_flag", "")).upper() == "TRUE" or str(r.get("reasoning_flag", "")).upper() == "TRUE"
    )
    uncertain = sum(
        1
        for r in rows
        if str(r.get("uncertain", "")).upper() == "TRUE" and str(r.get("human_checked", "")).upper() != "TRUE"
    )
    mazhar_chk = sum(1 for r in checked_rows if r.get("assigned_to") == "mazhar3077" or r.get("reviewer_github") == "mazhar3077")
    adnan_chk = sum(1 for r in checked_rows if r.get("assigned_to") == "Adnan3974" or r.get("reviewer_github") == "Adnan3974")
    return {
        "checked_count": len(checked_rows),
        "remaining": max(0, target - len(checked_rows)),
        "accepted_model_count": accepted_model,
        "approved_ai_count": approved_ai,
        "corrected_count": corrected,
        "flagged_count": flagged,
        "uncertain_count": uncertain,
        "mazhar_checked": mazhar_chk,
        "adnan_checked": adnan_chk,
        "unique_ideas_checked": len({r["idea_id"] for r in checked_rows}),
    }


def _enrich_rows(rows: list[dict[str, str]], drafts: dict[str, Any]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for r in rows:
        item: dict[str, Any] = dict(r)
        d = drafts.get(r["example_id"], {})
        item["ai_draft"] = d
        item["evidence_cards"] = (d.get("evidence") or {}).get("cards") or []
        enriched.append(item)
    return enriched


def create_handler(
    csv_path: Path,
    data_dir: Path,
    snapshot_path: Path = SNAPSHOT_PATH,
    rubrics_dir: Path = RUBRICS_DIR,
    drafts_path: Path = DRAFTS_PATH,
) -> type[BaseHTTPRequestHandler]:
    drafts, _, rubrics = _load_enrichment(data_dir, snapshot_path, rubrics_dir, drafts_path)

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
                stats = _compute_stats(rows)
                self._send_json(
                    200,
                    {
                        "rows": _enrich_rows(rows, drafts),
                        "checked_count": stats["checked_count"],
                        "stats": stats,
                        "rubrics": rubrics,
                    },
                )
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
            now = datetime.now(UTC).isoformat()
            for row in rows:
                if row["example_id"] == body["example_id"]:
                    for k in (
                        "human_score",
                        "human_confidence",
                        "human_reason",
                        "notes",
                        "reviewer_github",
                        "human_checked",
                        "uncertain",
                        "review_decision",
                        "evidence_flag",
                        "reasoning_flag",
                        "evidence_inspected",
                    ):
                        if k in body:
                            row[k] = str(body[k])
                    row["reviewed_at"] = now if str(row.get("human_checked", "")).upper() == "TRUE" else ""
                    updated_row = row
                    break
            if updated_row is None:
                self._send_json(404, {"error": "Example ID not found"})
                return
            _write_csv_rows(csv_path, fields, rows)
            import_human_review_csv(csv_path=csv_path, data_dir=data_dir)
            stats = _compute_stats(rows)
            self._send_json(200, {"row": updated_row, "checked_count": stats["checked_count"], "stats": stats})

    return ReviewHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Start side-by-side AI draft + human verification console.")
    parser.add_argument("--csv", default=str(CSV_PATH))
    parser.add_argument("--data-dir", default=str(DATA_DIR))
    parser.add_argument("--snapshot", default=str(SNAPSHOT_PATH))
    parser.add_argument("--rubrics", default=str(RUBRICS_DIR))
    parser.add_argument("--drafts", default=str(DRAFTS_PATH))
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = HTTPServer(
        ("127.0.0.1", args.port),
        create_handler(Path(args.csv), Path(args.data_dir), Path(args.snapshot), Path(args.rubrics), Path(args.drafts)),
    )
    print(f"Side-by-side human review UI running at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
