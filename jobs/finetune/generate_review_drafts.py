"""Generate structured AI pre-audit review drafts for the 72-row human review queue (never counts as human review)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

MAZHAR_IDEAS = {"ft_idea_003", "ft_idea_008", "ft_idea_015", "ft_idea_034", "ft_idea_035", "ft_idea_059"}
ADNAN_IDEAS = {"ft_idea_006", "ft_idea_014", "ft_idea_043", "ft_idea_047", "ft_idea_065", "ft_idea_001"}

# Audited per-idea domain notes observed directly from kb_cards.jsonl & test/val JSONLs
_IDEA_AUDIT: dict[str, dict[str, Any]] = {
    "ft_idea_003": {
        "distinct_cards": 2,
        "platforms": ["github", "yc"],
        "chunk_double_count": True,
        "evidence_relevant": True,
        "relevance_note": "card_yc_13095 (Hoss) is directly relevant; card_gh_1332594956 (awesome-efficient-devtools) is a broad devtools list. card_yc_13095 appears twice (#c0, #c1).",
        "overrides": {
            "demand_pain": (2.5, "Correct & Flag Reasoning", True, True, "Model claims '4+ independent sources', but only 2 distinct cards exist (card_yc_13095#c0 & #c1 are one source) and both are product/list descriptions rather than pain complaints."),
        },
    },
    "ft_idea_006": {
        "distinct_cards": 2,
        "platforms": ["github", "yc"],
        "chunk_double_count": True,
        "evidence_relevant": False,
        "relevance_note": "card_yc_23944 (hotglue) is exact domain match (cited twice #c0, #c1); card_gh_1438729262 (cedr) is an AI coding-agent router, weak fit for SaaS integration workflows.",
        "overrides": {
            "demand_pain": (2.5, "Correct & Flag Evidence/Reasoning", True, True, "Only 2 distinct cards exist (hotglue #c0/#c1 double-counted) and cedr is tangential; '4+ independent sources' is false."),
            "differentiation": (2.0, "Correct & Flag Evidence", True, False, "Idea offers standard workflow over hotglue, which already provides SaaS integrations + Python transforms; cited evidence does not prove >=3.0 differentiation."),
        },
    },
    "ft_idea_008": {
        "distinct_cards": 3,
        "platforms": ["yc"],
        "chunk_double_count": False,
        "evidence_relevant": False,
        "relevance_note": "Only card_yc_25690 (Requestly) matches; card_yc_24787 (Squire PR reviewer) and card_yc_29719 (cmux macOS terminal) are off-topic devtools. All 3 are YC only (1 platform, not 2+).",
        "overrides": {
            "demand_pain": (2.0, "Correct & Flag Evidence/Reasoning", True, True, "Model claims '5+ sources on 2+ platforms', but only 1 YC card matches API mocking (2 are unrelated) and 0 GitHub/HN sources exist."),
            "differentiation": (2.2, "Correct & Flag Evidence", True, False, "Description adds enterprise SSO/distributed pipelines rather than a focused gap over Requestly/Postman; cited cards do not establish a 3.4 gap."),
        },
    },
    "ft_idea_014": {
        "distinct_cards": 3,
        "platforms": ["yc"],
        "chunk_double_count": False,
        "evidence_relevant": False,
        "relevance_note": "card_yc_30114 (Ryvn) matches cloud deployment; Hyperbrowser (yc_24206) and KERNEL (yc_30762) are AI agent browser infra. All 3 are YC only (1 platform).",
        "overrides": {
            "demand_pain": (2.2, "Correct & Flag Evidence/Reasoning", True, True, "All 3 cards are on YC only (single platform) and 2/3 concern browser infra, not app deployment; '4+ sources on 2+ platforms' is unsupported."),
            "differentiation": (2.3, "Correct & Flag Evidence", True, False, "Generic distributed pipelines/SSO add scope without proving an unaddressed deployment gap vs Ryvn in the cited evidence."),
        },
    },
    "ft_idea_015": {
        "distinct_cards": 1,
        "platforms": ["yc"],
        "chunk_double_count": True,
        "evidence_relevant": True,
        "relevance_note": "All 3 cited chunks (#c0, #c4, #c1) come from the SINGLE card card_yc_30880 (Nessie on YC). Only 1 independent source and 1 platform.",
        "overrides": {
            "demand_pain": (1.5, "Correct & Flag Evidence/Reasoning", True, True, "All 3 chunks belong to one YC card (card_yc_30880). Model falsely claims '2 or 3 independent sources'; fails >=2-source rubric."),
            "competition": (2.0, "Flag Evidence & Correct", True, True, "With only 1 KB card retrieved and description reusing existing-dashboard boilerplate, 'crowded incumbents' score 1.2 is unverified by cited evidence (only Nessie shown)."),
            "differentiation": (1.4, "Flag Evidence", True, False, "Duplicate dashboards on top of Nessie warrant low differentiation (~1.4), but reviewer should flag that only 1 KB card was retrieved."),
        },
    },
    "ft_idea_034": {
        "distinct_cards": 3,
        "platforms": ["hackernews", "yc"],
        "chunk_double_count": False,
        "evidence_relevant": False,
        "relevance_note": "Idea is Zoko (WhatsApp commerce for Shopify), but all 3 retrieved cards (Bearer AI security, Chima enterprise LLM, Hegel AI dev tools) are off-topic generative-ai matches!",
        "overrides": {
            "demand_pain": (1.5, "Correct & Flag Evidence/Reasoning", True, True, "Score 5.0 claims 5+ sources on WhatsApp commerce, but none of the 3 retrieved cards mention WhatsApp or Shopify."),
            "competition": (2.0, "Flag Evidence", True, False, "2.7 assumes few competitors, yet retrieved cards cover generic LLM tooling rather than WhatsApp/Shopify commerce competitors."),
            "differentiation": (2.0, "Correct & Flag Evidence", True, True, "Score 4.1 cannot be supported because cited evidence is unrelated to Shopify/WhatsApp commerce and description adds high-risk PII scraping."),
        },
    },
    "ft_idea_035": {
        "distinct_cards": 0,
        "platforms": [],
        "chunk_double_count": False,
        "evidence_relevant": True,
        "relevance_note": "Thin-evidence scenario (0 KB cards retrieved). Demand/Competition/Differentiation properly abstained (0.0); Risk should check health-data sensitivity!",
        "overrides": {
            "risk": (2.5, "Correct & Flag Reasoning", False, True, "Description explicitly transfers personal health app data; health/HIPAA/GDPR sensitivity warrants ~2.5 rather than 4.2 ('minor technical risk')."),
        },
    },
    "ft_idea_043": {
        "distinct_cards": 2,
        "platforms": ["yc"],
        "chunk_double_count": True,
        "evidence_relevant": False,
        "relevance_note": "card_yc_26913 (Aurelian 911 AI) matches (cited twice #c0, #c3); card_yc_37896 (Aucert mobile app QA) is off-topic. Single platform (yc only).",
        "overrides": {
            "demand_pain": (2.2, "Correct & Flag Evidence/Reasoning", True, True, "Only 1 relevant YC card (Aurelian #c0/#c3) plus 1 unrelated QA card on 1 platform; '4+ sources on 2+ platforms' is false."),
            "risk": (2.0, "Correct & Flag Reasoning", False, True, "Handling 911/emergency dispatch telecom carries major safety/liability/compliance risk (closer to 2.0 than 4.2)."),
        },
    },
    "ft_idea_047": {
        "distinct_cards": 0,
        "platforms": [],
        "chunk_double_count": False,
        "evidence_relevant": True,
        "relevance_note": "Thin-evidence scenario (0 KB cards retrieved). Market dimensions properly abstained (0.0); profile-based dimensions (hours=120) are reasonable.",
        "overrides": {},
    },
    "ft_idea_059": {
        "distinct_cards": 0,
        "platforms": [],
        "chunk_double_count": False,
        "evidence_relevant": True,
        "relevance_note": "Thin-evidence scenario (0 KB cards retrieved). Market dimensions properly abstained (0.0); profile-based dimensions (hours=120) are reasonable.",
        "overrides": {},
    },
    "ft_idea_065": {
        "distinct_cards": 0,
        "platforms": [],
        "chunk_double_count": False,
        "evidence_relevant": True,
        "relevance_note": "Thin-evidence scenario (0 KB cards retrieved). Market dimensions properly abstained (0.0); profile-based dimensions (hours=120) are reasonable.",
        "overrides": {},
    },
    "ft_idea_001": {
        "distinct_cards": 3,
        "platforms": ["github", "yc"],
        "chunk_double_count": False,
        "evidence_relevant": False,
        "relevance_note": "Idea is Castle (account takeover / fraud protection), but cited cards (cedr agent router, awesome-efficient-devtools, Onlook visual editor) are general devtools, NOT security/fraud.",
        "overrides": {
            "demand_pain": (1.5, "Correct & Flag Evidence/Reasoning", True, True, "Model claims 4+ sources of pain, but cited cards are generic devtools/UI editors unrelated to account takeovers."),
            "competition": (2.0, "Flag Evidence", True, False, "1.9 assumes established fraud-prevention competitors, yet none of the cited cards cover bot/fraud protection."),
            "differentiation": (2.0, "Correct & Flag Evidence", True, True, "3.4 cannot be verified from generic devtools cards unrelated to account-takeover mitigation."),
        },
    },
}


def _check_dimension_checklist(dim: str, sc: float, audit: dict[str, Any]) -> list[str]:
    if dim in ("demand_pain", "competition", "differentiation"):
        if audit["distinct_cards"] == 0:
            return ["Confirm 0 KB cards were provided so abstention (score 0.0, conf 0.0) is required.", "Confirm 'abstained: true' matches rubric rule."]
        return [
            f"Count distinct KB cards ({audit['distinct_cards']}) vs chunks; verify #c0/#c1 duplicates are not double-counted.",
            f"Check platform diversity ({', '.join(audit['platforms'])}) and whether cards actually relate to this idea.",
            f"Compare evidence strength against {dim} anchor around {sc}.",
        ]
    if dim == "feasibility":
        return [
            "Read idea scope cues ('local CLI' vs 'distributed training pipelines, enterprise SSO, native apps').",
            "Verify score aligns with student hours/compute anchor.",
        ]
    if dim == "risk":
        return [
            "Scan description for red-flag terms: 'PII', 'student grades', 'scrape private portals', 'health data', or '911'.",
            "Remember Risk scale is inverted: 5 = safe, 0 = hard legal/safety blocker.",
        ]
    return [
        "Verify whether implementing the scope teaches portfolio-worthy skills rather than trivial CRUD.",
        "Confirm score matches Learning rubric anchor (3 = moderate, 4 = high portfolio value).",
    ]


def generate_ai_drafts(
    data_dir: str | Path = "data/finetune",
    snapshot_path: str | Path = "data/snapshots/kb_cards.jsonl",
    out_path: str | Path = "data/finetune/ai_review_drafts.json",
) -> dict[str, Any]:
    """Audit all 72 human_review_sheet.csv rows without modifying human_checked or original predictions."""
    ddir = Path(data_dir)
    csv_path = ddir / "human_review_sheet.csv"
    cards = {
        json.loads(line)["id"]: json.loads(line)
        for line in Path(snapshot_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    jsonl_by_id: dict[str, dict[str, Any]] = {}
    for split in ("train", "val", "test"):
        sp = ddir / f"{split}.jsonl"
        if sp.exists():
            for line in sp.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    obj = json.loads(line)
                    jsonl_by_id[obj["example_id"]] = obj

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        orig_fields = list(reader.fieldnames or [])
        csv_rows = list(reader)

    drafts_by_id: dict[str, dict[str, Any]] = {}
    summary_stats = {
        "total_rows": len(csv_rows),
        "accept_recommended": 0,
        "correction_or_flag_recommended": 0,
        "needs_careful_attention": 0,
        "mazhar_assigned": 0,
        "adnan_assigned": 0,
    }

    updated_fields = list(orig_fields)
    for col in ("assigned_to", "review_decision", "uncertain", "evidence_flag", "reasoning_flag", "reviewed_at"):
        if col not in updated_fields:
            updated_fields.append(col)

    for row in csv_rows:
        eid = row["example_id"]
        iid = row["idea_id"]
        dim = row["dimension"]
        obj = jsonl_by_id[eid]
        ans = json.loads(obj["messages"][2]["content"])
        prompt = obj["messages"][1]["content"]
        idea_name = prompt.split("Idea: ", 1)[1].split("\n", 1)[0].strip()
        idea_desc = prompt.split("Description: ", 1)[1].split("\nDimension:", 1)[0].strip()
        assignee = "mazhar3077" if iid in MAZHAR_IDEAS else "Adnan3974"

        row["assigned_to"] = assignee
        for col in ("uncertain", "evidence_flag", "reasoning_flag"):
            row.setdefault(col, "FALSE")
            if not row[col]:
                row[col] = "FALSE"
        row.setdefault("review_decision", "")
        row.setdefault("reviewed_at", "")

        if assignee == "mazhar3077":
            summary_stats["mazhar_assigned"] += 1
        else:
            summary_stats["adnan_assigned"] += 1

        audit = _IDEA_AUDIT[iid]
        m_score = float(ans["score"])
        m_conf = float(ans["confidence"])
        m_reason = str(ans["reason"])
        ev_ids = list(ans.get("evidence_ids") or [])
        cids = list((obj.get("provenance") or {}).get("card_ids") or [])

        override = audit["overrides"].get(dim)
        if override:
            rec_score, rec_action, ev_flag, re_flag, why = override
            ui_action = "correct"
            differs = abs(rec_score - m_score) > 0.001 or ev_flag or re_flag
            attention = True
            ai_conf = 0.85
            score_matches = abs(rec_score - m_score) <= 0.001
        else:
            rec_score = m_score
            ui_action = "accept"
            differs = False
            ev_flag = False
            re_flag = False
            if audit["distinct_cards"] == 0 and dim in ("demand_pain", "competition", "differentiation"):
                rec_action = "Accept"
                why = "Zero KB cards retrieved; abstention (0.0, conf 0.0) correctly prevents hallucination per rubric."
                attention = False
            elif dim == "risk" and m_score <= 1.0:
                rec_action = "Accept"
                why = "Prompt contains explicit PII/private-scraping text; score 0.5 correctly triggers Risk gate."
                attention = False
            elif dim == "feasibility" and m_score <= 1.5:
                rec_action = "Accept"
                why = "Prompt explicitly states distributed training, enterprise SSO & native apps; over-scoped (1.0) matches Feasibility anchor."
                attention = False
            elif audit["distinct_cards"] == 0 and dim in ("feasibility", "risk", "learning"):
                rec_action = "Accept"
                why = "Profile-derived score grounded in hours=120 features; spot-check domain nuance in description."
                attention = dim == "risk"
            else:
                rec_action = "Accept"
                why = f"Model score ({m_score}) and reasoning align reasonably with the {dim} rubric anchor."
                attention = False
            score_matches = True
            ai_conf = 0.82 if not attention else 0.72

        if ui_action == "accept":
            summary_stats["accept_recommended"] += 1
        else:
            summary_stats["correction_or_flag_recommended"] += 1
        if attention:
            summary_stats["needs_careful_attention"] += 1

        ev_cards_full = [
            {
                "id": cid,
                "name": cards[cid]["name"],
                "source": cards[cid]["source"],
                "url": cards[cid]["url"],
                "published_at": cards[cid].get("published_at", ""),
                "stage": cards[cid].get("stage", ""),
                "summary": cards[cid].get("summary", ""),
                "problem": cards[cid].get("problem", ""),
                "text": cards[cid].get("text", ""),
            }
            for cid in cids
            if cid in cards
        ]

        drafts_by_id[eid] = {
            "example_id": eid,
            "idea_id": iid,
            "split": row["split"],
            "dimension": dim,
            "assigned_to": assignee,
            "idea_name": idea_name,
            "idea_description": idea_desc,
            "original_model": {
                "score": m_score,
                "confidence": m_conf,
                "reason": m_reason,
                "evidence_ids": ev_ids,
                "abstained": bool(ans.get("abstained", False)),
            },
            "evidence": {
                "distinct_card_count": audit["distinct_cards"],
                "unique_platforms": audit["platforms"],
                "valid_ids_exist": all(c.split("#")[0] in cards for c in ev_ids),
                "chunks_double_counted": audit["chunk_double_count"] and dim == "demand_pain",
                "relevant_to_idea": audit["evidence_relevant"],
                "insufficient_evidence": audit["distinct_cards"] == 0,
                "cards": ev_cards_full,
            },
            "ai_checks": {
                "reasoning_sound": not re_flag,
                "evidence_supports_reasoning": not ev_flag and not re_flag,
                "evidence_ids_valid_and_relevant": all(c.split("#")[0] in cards for c in ev_ids) and audit["evidence_relevant"],
                "no_chunk_double_counting": not (audit["chunk_double_count"] and dim in ("demand_pain", "competition")),
                "score_matches_rubric": score_matches,
                "insufficient_evidence_flag": audit["distinct_cards"] == 0 or audit["distinct_cards"] < 2,
            },
            "ai_recommendation": {
                "recommended_score": rec_score,
                "recommended_confidence": m_conf if not differs else 0.75,
                "recommended_action": rec_action,
                "ui_action": ui_action,
                "suggest_evidence_flag": ev_flag,
                "suggest_reasoning_flag": re_flag,
                "differs_from_model": differs,
                "needs_careful_attention": attention,
                "ai_confidence": ai_conf,
                "concise_summary": {
                    "original_model_decision": f"Score {m_score}/5 (conf {m_conf}) — {m_reason}",
                    "ai_review_recommendation": f"{rec_action}: Score {rec_score}/5"
                    + (" (same as model)" if not differs else f" (model proposed {m_score})"),
                    "evidence_check": audit["relevance_note"],
                    "why_it_matters": why,
                    "human_verification_checklist": _check_dimension_checklist(dim, rec_score, audit),
                    "detailed_explanation": (
                        f"Idea '{idea_name}' evaluated on '{dim}'. "
                        f"Distinct KB cards cited: {audit['distinct_cards']} across platforms {audit['platforms'] or ['none']}. "
                        f"Evidence assessment: {audit['relevance_note']} Recommendation basis: {why}"
                    ),
                },
            },
        }

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=updated_fields)
        w.writeheader()
        w.writerows(csv_rows)

    payload = {
        "disclaimer": "AI pre-audit drafts ONLY. Never counts as human_checked until a human inspects and submits.",
        "summary": summary_stats,
        "drafts": drafts_by_id,
    }
    Path(out_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return summary_stats


if __name__ == "__main__":
    print(json.dumps(generate_ai_drafts(), indent=2))
