"""Text normalization for matching.

Two rules govern this module.

1. Normalization is for MATCHING ONLY. The code-point audit always runs on the
   raw text, so a normalizer can never hide a code-point defect.
2. Normalization never crosses a variety boundary. A mapping is applied only
   when both standards treat the two spellings as the same letter (for example
   Arabic kaf and Persian keheh). Spellings that differ between the standards
   (for example the hamza seat in the word for "responsible") are left alone.

The specification below is the one the design note declares; changing it
changes the hash printed by ``spec_hash()``.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import List, Tuple

ZWNJ = "‌"
ZWJ = "‍"

# Letters that are one letter in both standards but have two code points.
_LETTER_MAP = {
    "ي": "ی",  # ARABIC LETTER YEH            -> FARSI YEH
    "ى": "ی",  # ARABIC LETTER ALEF MAKSURA   -> FARSI YEH
    "ك": "ک",  # ARABIC LETTER KAF            -> KEHEH
    "ۀ": "ه",  # HEH WITH YEH ABOVE           -> HEH (ezafe mark dropped)
    "ہ": "ه",  # HEH GOAL                     -> HEH
    "ھ": "ه",  # HEH DOACHASHMEE              -> HEH
    "ە": "ه",  # AE                           -> HEH
    "ة": "ه",  # TEH MARBUTA                  -> HEH
    "أ": "ا",  # ALEF WITH HAMZA ABOVE        -> ALEF (typing variant in both standards)
    "إ": "ا",  # ALEF WITH HAMZA BELOW        -> ALEF
    # Pashto letters inside Pashto-origin terms written in Dari text. Folded for
    # matching only, so that the Pashto and the Dari spelling of one term meet.
    "ګ": "گ",  # KAF WITH RING                -> GAF
    "ۍ": "ی",  # YEH WITH TAIL                -> FARSI YEH
    "ې": "ی",  # E                            -> FARSI YEH
}

# Marks and invisible characters removed for matching: short vowels, tanween,
# sukun, shadda, the marks U+0653 to U+065F (which include hamza above and
# below used as an ezafe mark), superscript alef, Quranic annotation marks,
# tatweel, bidirectional controls, soft hyphen, word joiner and the byte-order
# mark.
_REMOVE = set(
    [chr(c) for c in range(0x064B, 0x0660)]
    + [chr(c) for c in range(0x06D6, 0x06EE)]
    + ["ٰ", "ـ", "؜", "­", "⁠"]
    + ["‎", "‏", "‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩", "﻿"]
)

_DIGIT_MAP = {}
for i in range(10):
    _DIGIT_MAP[chr(0x0660 + i)] = str(i)  # Arabic-Indic
    _DIGIT_MAP[chr(0x06F0 + i)] = str(i)  # Extended Arabic-Indic

SPEC = {
    "version": "0.2",
    "unicode_form": "NFC; Arabic presentation forms (U+FB50 to U+FDFF, U+FE70 to U+FEFC) are mapped to their base letters first",
    "letter_map": {f"U+{ord(k):04X}": f"U+{ord(v):04X}" for k, v in sorted(_LETTER_MAP.items())},
    "removed": sorted(f"U+{ord(c):04X}" for c in _REMOVE),
    "digits": "Arabic-Indic and Extended Arabic-Indic digits map to ASCII digits",
    "zwnj": "ZWNJ and ZWJ end a token; a match is rejected when a token joined to it by ZWNJ is neither part of the form nor a listed suffix; raw text keeps them",
    "suffixes": "a joined plural in ha (with its ezafe and possessive endings) may follow the last word of a form; a proper name may also carry the relational ending in yeh; no other ending is removed",
    "not_mapped": "hamza on waw and on yeh (U+0624, U+0626), alef madda (U+0622), and Pashto letters other than U+06AB, U+06CD and U+06D0",
}


def spec_hash() -> str:
    """SHA-256 of the normalization specification (first 16 hex digits)."""
    blob = repr(sorted(SPEC.items())).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def _presentation(ch: str) -> str:
    o = ord(ch)
    if 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFC:
        return unicodedata.normalize("NFKC", ch)
    return ch


def normalize_chars(text: str) -> str:
    """Character-level normalization. Keeps ZWNJ so callers can see it."""
    if any(0xFB50 <= ord(c) <= 0xFEFC for c in text):
        text = "".join(_presentation(c) for c in text)
    text = unicodedata.normalize("NFC", text)
    out = []
    for ch in text:
        if ch in _REMOVE:
            continue
        ch = _LETTER_MAP.get(ch, ch)
        ch = _DIGIT_MAP.get(ch, ch)
        out.append(ch)
    return "".join(out)


_TOKEN_RE = re.compile(r"[0-9]+|[^\W\d_]+", re.UNICODE)


def tokenize(text: str) -> List[Tuple[str, int, int]]:
    """Normalize and split into tokens with character offsets into the
    normalized string. ZWNJ, ZWJ, whitespace and punctuation end a token, so
    «شفاخانه‌ها» yields two tokens, «شفاخانه» and «ها».
    """
    norm = normalize_chars(text)
    return [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(norm)]


def tokenize_joined(text: str) -> Tuple[List[str], List[bool]]:
    """Tokens plus, for each token, whether it is joined to the token before
    it by a zero-width (non-)joiner with nothing else in between. The matcher
    uses this to tell a suffix («شفاخانه‌ها») from the second half of a
    compound («والی‌زاده»)."""
    norm = normalize_chars(text)
    toks: List[str] = []
    joined: List[bool] = []
    prev_end = -1
    for m in _TOKEN_RE.finditer(norm):
        s = m.start()
        gap = norm[prev_end:s] if prev_end >= 0 else " "
        joined.append(bool(gap) and all(c in (ZWNJ, ZWJ) for c in gap))
        toks.append(m.group(0))
        prev_end = m.end()
    return toks, joined


def norm_form(form: str) -> List[str]:
    """Normalize a lexicon form into its token sequence."""
    return [t for t, _, _ in tokenize(form)]


# Endings that may follow the last word of a form when written JOINED to it:
# the plural in «ها» with its ezafe and possessive endings. A joined «ی» is not
# removed, because it usually builds another word («پزشکی» is "medical", not
# "physician"; «عسکری» is a surname and an adjective, not "soldier").
_SUFFIXES = ["هایشان", "هایتان", "هایمان", "هایش", "هایت", "هایم", "هایی", "های", "ها"]

# Endings that may follow a form as a separate token joined by ZWNJ.
ATTACHED_SUFFIXES = frozenset(_SUFFIXES + ["ی", "یی", "ای", "ام", "ات", "اش", "مان", "تان", "شان", "اند", "ایم", "اید", "است", "ست", "تر", "ترین"])


# A proper name may also carry the relational ending («امریکایی», «جاپانی»,
# «امریکاییان»): the name inside is still the same spelling choice. This is
# applied to names only (entries of subtype V-NE), never to common nouns.
_NISBA = ["ییها", "یها", "ییان", "یان", "یی", "ی"]


def nisba_stems(token: str) -> List[str]:
    out = []
    for suf in _NISBA:
        if token.endswith(suf) and len(token) - len(suf) >= 3:
            out.append(token[: -len(suf)])
    return out


def stems(token: str) -> List[str]:
    """Candidate stems of a token: the token itself, then the token with one
    joined plural ending removed. A stem shorter than three letters is never
    produced."""
    out = [token]
    for suf in _SUFFIXES:
        if token.endswith(suf) and len(token) - len(suf) >= 3:
            out.append(token[: -len(suf)])
    return out
