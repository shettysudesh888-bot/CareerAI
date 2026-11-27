"""Text helpers shared by validation, quality assessment, skill matching and evidence search."""
from __future__ import annotations

import re
import unicodedata

# Markdown resumes commonly use both heading markers and list markers.  Keep this
# deliberately structural: it improves parsing without changing the text used for
# ranking or pretending that Markdown syntax is a skill.
BULLET_RE = re.compile(r"^\s*(?:[-*+•●▪◦‣⁃∙·o>]|\d{1,2}[.)])\s+")
MARKDOWN_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$")
MARKDOWN_EMPHASIS_RE = re.compile(r"^(?:\*\*|__)(.*?)(?:\*\*|__)\s*:?")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b(?:linkedin|github)\.com/\S*", re.I)
YEAR_RE = re.compile(r"\b(?:19[6-9]\d|20[0-4]\d)\b")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'+#.-]*")


def clean_text(text: str) -> str:
    """Normalise extracted text: Unicode NFKC, unify newlines, drop control characters, collapse spaces."""
    t = unicodedata.normalize("NFKC", text or "")
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    t = "".join(ch for ch in t if ch == "\n" or ch == "\t" or unicodedata.category(ch)[0] != "C")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def redact_contact(text: str) -> str:
    """Remove e-mail addresses, phone numbers and URLs (used before scoring and before any external call)."""
    t = EMAIL_RE.sub("[email]", text)
    t = URL_RE.sub("[link]", t)
    t = PHONE_RE.sub(lambda m: "[phone]" if sum(c.isdigit() for c in m.group()) >= 8 else m.group(), t)
    return t


def lines(text: str) -> list[str]:
    return [l.strip() for l in text.split("\n") if l.strip()]


def strip_bullet(line: str) -> str:
    value = BULLET_RE.sub("", line).strip()
    heading = MARKDOWN_HEADING_RE.match(value)
    if heading:
        value = heading.group(1).strip()
    emphasis = MARKDOWN_EMPHASIS_RE.match(value)
    if emphasis:
        value = emphasis.group(1).strip()
    return value


def sentences(text: str, min_words: int = 4, max_items: int = 80) -> list[str]:
    """Evidence units: bullet lines and sentences with at least `min_words` words, in document order."""
    out = []
    for l in lines(text):
        l = strip_bullet(l)
        for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z(])", l):
            s = s.strip(" -–—|")
            if len(s.split()) >= min_words and len(s) <= 400:
                out.append(s)
    seen, uniq = set(), []
    for s in out:
        k = s.lower()
        if k not in seen:
            seen.add(k); uniq.append(s)
    return uniq[:max_items]


def words(text: str) -> list[str]:
    return WORD_RE.findall(text)


def syllables(word: str) -> int:
    w = word.lower().strip("'.-")
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith(("le", "ee")):
        n -= 1
    return max(1, n)


def norm_phrase(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"[‐-―]", "-", s)
    return re.sub(r"\s+", " ", s).strip()
