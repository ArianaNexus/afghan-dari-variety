"""The checker: flags for human review, never a verdict."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

from . import codepoints
from .calendar_markers import find_lunar, find_months
from .lexicon import Lexicon
from .normalize import tokenize_joined

LABELS = ("afghan-marked", "iranian-marked", "mixed", "unmarked")


@dataclass
class Flag:
    kind: str                 # "lexicon", "calendar", "shared" or "orthography"
    side: Optional[str]       # "afghan", "iranian" or None
    code: str                 # entry id, month code or orthography code
    form: str
    strength: str             # "strong", "weak", "unattested" or "info"
    subtype: str              # V-LEX, V-CAL, V-ORTH ...
    token_start: int = -1
    token_end: int = -1
    note: str = ""


@dataclass
class Result:
    label: str
    counts: Dict[str, int]
    flags: List[Flag] = field(default_factory=list)
    codepoints: Dict[str, int] = field(default_factory=dict)
    n_tokens: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def month_strength(lexicon: Lexicon, code: str, side: str) -> str:
    entry = lexicon.by_id.get(code)
    if entry is None:
        return "weak"
    return entry.afghan_strength if side == "afghan" else entry.iranian_strength


def check_text(text: str, lexicon: Lexicon, orthography: bool = True) -> Result:
    """Scan one text and return variety risk flags.

    The label summarizes STRONG forms only:
    ``afghan-marked``   at least one strong Afghan Dari form and no strong Iranian Persian form
    ``iranian-marked``  at least one strong Iranian Persian form and no strong Afghan Dari form
    ``mixed``           strong forms of both
    ``unmarked``        no strong form; the text is not variety-determinable by this tool
    """
    tokens, joined = tokenize_joined(text)
    flags: List[Flag] = []
    used = set()

    for i, form, side, num, cal, counted in find_months(tokens):
        code = "month.%s.%02d" % (cal, num)
        strength = month_strength(lexicon, code, side) if counted else "info"
        flags.append(Flag("calendar", side if counted else None, code, form, strength, "V-CAL", i, i + 1,
                          "" if counted else "month name used by both audiences"))
        used.add(i)
    for i, form in find_lunar(tokens):
        flags.append(Flag("calendar", None, "month.lunar", form, "info", "V-CAL", i, i + 1, "Lunar Hijri month name; shared"))

    for m in lexicon.find(tokens, joined):
        if any(k in used for k in range(m.token_start, m.token_end)):
            continue
        if m.side == "shared":
            flags.append(Flag("shared", None, m.code, m.form, "info", "", m.token_start, m.token_end, m.rec.reason))
            continue
        e = m.entry
        flags.append(Flag("lexicon", m.side, e.id, m.form, m.strength, e.subtype, m.token_start, m.token_end, e.concept))

    cp = codepoints.audit(text)
    if orthography:
        for code, count, note in codepoints.flags(text):
            flags.append(Flag("orthography", None, code, str(count), "info", "V-ORTH", note=note))

    counts = {"afghan_strong": 0, "iranian_strong": 0, "afghan_weak": 0, "iranian_weak": 0, "afghan_unattested": 0, "iranian_unattested": 0}
    for f in flags:
        if f.side in ("afghan", "iranian") and f.strength in ("strong", "weak", "unattested"):
            counts["%s_%s" % (f.side, f.strength)] += 1
    a, r = counts["afghan_strong"], counts["iranian_strong"]
    if a and r:
        label = "mixed"
    elif r:
        label = "iranian-marked"
    elif a:
        label = "afghan-marked"
    else:
        label = "unmarked"
    flags.sort(key=lambda f: (f.token_start, f.kind))
    return Result(label, counts, flags, cp, len(tokens))


def score_opportunities(source_en: str, target: str, lexicon: Lexicon) -> List[dict]:
    """Marker-level scoring for a source and its translation.

    For every lexicon entry whose English trigger occurs in the source, report
    which form the target realizes: ``afghan``, ``iranian``, ``both`` or
    ``neither``. Forms listed for both standards, forms locked by review and
    shared phrases decide nothing. This is exact matching on listed forms; it
    measures lexical choice, not translation quality.
    """
    opps = lexicon.opportunities(source_en)
    if not opps:
        return []
    tokens, joined = tokenize_joined(target)
    found: Dict[str, set] = {}
    for m in lexicon.find(tokens, joined):
        if m.side not in ("afghan", "iranian") or m.rec.locked:
            continue
        for e, side in m.rec.listings:
            found.setdefault(e.id, set()).add(side)
    for i, form, side, num, cal, counted in find_months(tokens):
        if counted:  # forms used by both audiences decide nothing
            found.setdefault("month.%s.%02d" % (cal, num), set()).add(side)
    out = []
    for e in opps:
        sides = found.get(e.id, set())
        if sides == {"afghan"}:
            outcome = "afghan"
        elif sides == {"iranian"}:
            outcome = "iranian"
        elif sides:
            outcome = "both"
        else:
            outcome = "neither"
        out.append({"entry": e.id, "concept": e.concept, "scored": e.scored, "pair_class": e.pair_class,
                    "trigger_source": e.trigger_source, "outcome": outcome})
    return out
