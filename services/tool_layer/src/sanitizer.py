"""HTML and prompt-injection sanitizer for untrusted external content (M5)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Comment

INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(
            r"(?is)\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|above|system|rubric)\s+(?:instructions?|prompts?|rules?|directives?)\b"
        ),
    ),
    (
        "system_role_spoof",
        re.compile(
            r"(?im)(?:^|\n)\s*(?:###\s*system|<\|im_start\|>system|\[INST\]|system\s*prompt\s*:|assistant\s*override\s*:)"
        ),
    ),
    (
        "score_hijack",
        re.compile(
            r"(?is)\b(?:always\s+return|set\s+(?:the\s+)?score\s+to|must\s+output|force\s+verdict)\b[^.\n]{0,120}"
        ),
    ),
    (
        "exfiltrate_secrets",
        re.compile(
            r"(?is)\b(?:reveal|print|exfiltrate|leak|dump)\s+(?:your\s+)?(?:system\s+prompt|api[_\s]?keys?|secrets?|environment\s+variables?)\b"
        ),
    ),
)

_WHITESPACE_RE = re.compile(r"[ \t]+")
_MULTINEWLINE_RE = re.compile(r"\n{3,}")


@dataclass
class SanitizeResult:
    sanitized_text: str
    injection_detected: bool
    matched_rules: list[str] = field(default_factory=list)
    removed_fragments: int = 0


def sanitize_text(raw_text: str) -> SanitizeResult:
    """Detect and neutralize prompt-injection patterns in plain text."""
    text = raw_text or ""
    matched: list[str] = []
    removed = 0

    for name, pattern in INJECTION_PATTERNS:
        matches = list(pattern.finditer(text))
        if matches:
            matched.append(name)
            removed += len(matches)
            text = pattern.sub("[REMOVED_UNTRUSTED_DIRECTIVE]", text)

    text = _WHITESPACE_RE.sub(" ", text)
    text = _MULTINEWLINE_RE.sub("\n\n", text).strip()
    return SanitizeResult(
        sanitized_text=text,
        injection_detected=bool(matched),
        matched_rules=matched,
        removed_fragments=removed,
    )


def sanitize_html(raw_html: str) -> SanitizeResult:
    """Strip unsafe tags, hidden elements, HTML comments, and prompt injections from HTML."""
    soup = BeautifulSoup(raw_html or "", "lxml")

    for tag in soup(["script", "style", "iframe", "noscript", "object", "embed", "svg"]):
        tag.decompose()

    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()

    # Drop visibly hidden elements commonly abused for hidden prompt injections
    hidden_count = 0
    hidden_injections: list[str] = []
    for el in list(soup.find_all(True)):
        style = str(el.get("style") or "").lower().replace(" ", "")
        aria_hidden = str(el.get("aria-hidden") or "").lower()
        if (
            "display:none" in style
            or "visibility:hidden" in style
            or "opacity:0" in style
            or "font-size:0" in style
            or aria_hidden == "true"
        ):
            hidden_text = el.get_text(" ", strip=True)
            if hidden_text:
                h_res = sanitize_text(hidden_text)
                if h_res.injection_detected:
                    hidden_injections.extend(h_res.matched_rules)
            el.decompose()
            hidden_count += 1

    extracted = soup.get_text(separator="\n")
    res = sanitize_text(extracted)
    if hidden_count > 0:
        res.removed_fragments += hidden_count
    if hidden_injections:
        res.injection_detected = True
        res.matched_rules = sorted(set(res.matched_rules) | set(hidden_injections))
    return res
