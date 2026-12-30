"""Contrast lexicon: loading and matching.

An entry pairs the forms used in Afghan Dari with the forms used in Iranian
Persian for one concept. Each FORM carries a strength of its own:

- ``strong``: attested in news written for its own audience and near-absent
  from news written for the other. Strong forms decide the segment label.
- ``weak``: also used by the other audience, ambiguous, or shared. Weak forms
  are reported and never decide anything.
- ``unattested``: too rare in its own audience's news to be tested. Never
  counted.

Three kinds of form never count for either side: a form the lexicon lists on
both sides (a false friend such as «ماما»), a form locked by review because it
has a second everyday sense, and a shared phrase that contains a marker
(«سازمان ملل متحد», «ولایت فقیه»). Shared phrases are matched first, so the
marker inside them is not counted.

The lexicon is data. Every entry records its evidence and its review status.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .normalize import ATTACHED_SUFFIXES, nisba_stems, norm_form, stems

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_LEXICON = DATA_DIR / "contrast-lexicon.json"


@dataclass
class Entry:
    id: str
    concept: str
    domain: str
    subtype: str
    afghan: List[str]
    iranian: List[str]
    afghan_strength: str = "weak"
    iranian_strength: str = "weak"
    status: str = "candidate"
    evidence: str = ""
    en_triggers: List[str] = field(default_factory=list)
    notes: str = ""
    locked: Dict[str, List[str]] = field(default_factory=dict)
    form_strength: Dict[str, Dict[str, str]] = field(default_factory=dict)
    scored: bool = False
    pair_class: str = ""
    trigger_source: str = ""
    strength_basis: str = ""

    @staticmethod
    def from_dict(d: dict) -> "Entry":
        return Entry(
            id=d["id"], concept=d.get("concept", ""), domain=d.get("domain", ""),
            subtype=d.get("subtype", "V-LEX"), afghan=list(d.get("afghan", [])),
            iranian=list(d.get("iranian", [])),
            afghan_strength=d.get("afghan_strength", d.get("strength", "weak")),
            iranian_strength=d.get("iranian_strength", d.get("strength", "weak")),
            status=d.get("status", "candidate"), evidence=d.get("evidence", ""),
            en_triggers=list(d.get("en_triggers", [])), notes=d.get("notes", ""),
            locked={k: list(v) for k, v in (d.get("locked") or {}).items()},
            form_strength={k: dict(v) for k, v in (d.get("form_strength") or {}).items()},
            scored=bool(d.get("scored", False)), pair_class=d.get("pair_class", ""),
            trigger_source=d.get("trigger_source", ""), strength_basis=d.get("strength_basis", ""),
        )

    def strength_of(self, side: str, form: str) -> str:
        """Strength of one listed form. Falls back to the side's summary when
        the lexicon file carries no per-form record."""
        if form in self.locked.get(side, ()):
            return "weak"
        fs = self.form_strength.get(side)
        if fs and form in fs:
            return fs[form]
        return self.afghan_strength if side == "afghan" else self.iranian_strength


@dataclass
class FormRec:
    key: Tuple[str, ...]
    form: str                      # the form as first listed
    side: str                      # "afghan", "iranian" or "shared"
    strength: str                  # "strong", "weak", "unattested" or "info"
    locked: bool = False
    listings: List[Tuple[Entry, str]] = field(default_factory=list)   # (entry, side)
    reason: str = ""
    name: bool = False             # a proper name: the relational ending is allowed


@dataclass
class Match:
    rec: FormRec
    token_start: int
    token_end: int       # exclusive
    surface: str         # normalized surface matched

    @property
    def side(self) -> str:
        return self.rec.side

    @property
    def strength(self) -> str:
        return self.rec.strength

    @property
    def form(self) -> str:
        return self.rec.form

    @property
    def entry(self) -> Optional[Entry]:
        return self.rec.listings[0][0] if self.rec.listings else None

    @property
    def code(self) -> str:
        return self.rec.listings[0][0].id if self.rec.listings else "shared-phrase"


class Lexicon:
    def __init__(self, entries: Iterable[Entry], shared_phrases: Iterable[dict] = ()):
        self.entries: List[Entry] = list(entries)
        self.by_id: Dict[str, Entry] = {e.id: e for e in self.entries}
        self.meta: dict = {}
        self.forms: Dict[Tuple[str, ...], FormRec] = {}
        for e in self.entries:
            if e.id.startswith("month."):
                continue  # month names are matched by the calendar module, in date context
            for side, forms in (("afghan", e.afghan), ("iranian", e.iranian)):
                for form in forms:
                    key = tuple(norm_form(form))
                    if not key:
                        continue
                    rec = self.forms.get(key)
                    locked = form in e.locked.get(side, ())
                    if rec is None:
                        rec = FormRec(key, form, side, e.strength_of(side, form), locked)
                        self.forms[key] = rec
                    else:
                        rec.locked = rec.locked or locked
                        if rec.side != side and rec.side != "shared":
                            rec.side = "shared"
                            rec.reason = "listed for both standards"
                    rec.listings.append((e, side))
                    if e.subtype == "V-NE":
                        rec.name = True
        for rec in self.forms.values():
            if rec.side == "shared":
                rec.strength = "info"
            elif rec.locked:
                rec.strength = "weak"
        for sp in shared_phrases:
            key = tuple(norm_form(sp.get("form", "")))
            if not key:
                continue
            rec = self.forms.get(key)
            if rec is None:
                self.forms[key] = FormRec(key, sp["form"], "shared", "info", False, [], sp.get("reason", "shared phrase"))
            else:
                rec.side, rec.strength, rec.reason = "shared", "info", sp.get("reason", "shared phrase")
        # index: first token -> forms, longest first
        self._index: Dict[str, List[FormRec]] = {}
        for rec in self.forms.values():
            self._index.setdefault(rec.key[0], []).append(rec)
        for k in self._index:
            self._index[k].sort(key=lambda r: -len(r.key))
        self._triggers = {e.id: [re.compile(p, re.IGNORECASE) for p in e.en_triggers] for e in self.entries if e.en_triggers}

    @classmethod
    def load(cls, path: Optional[Path] = None, statuses: Optional[Sequence[str]] = None) -> "Lexicon":
        path = Path(path) if path else DEFAULT_LEXICON
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        entries = [Entry.from_dict(d) for d in data["entries"]]
        if statuses:
            entries = [e for e in entries if e.status in statuses]
        lex = cls(entries, data.get("shared_phrases", ()))
        lex.meta = {k: v for k, v in data.items() if k != "entries"}
        return lex

    def __len__(self) -> int:
        return len(self.entries)

    @staticmethod
    def _match_at(tokens: Sequence[str], i: int, toks: Tuple[str, ...], name: bool = False) -> int:
        """Return the index after the match of form tokens ``toks`` starting at
        text token ``i``, or -1. The last form token may carry one joined
        plural ending; a free-standing ezafe «ی» between form tokens is skipped."""
        n = len(tokens)
        L = len(toks)
        j = i
        for k, ft in enumerate(toks):
            if j >= n:
                return -1
            last = k == L - 1
            if last:
                if ft not in stems(tokens[j]) and not (name and ft in nisba_stems(tokens[j])):
                    return -1
            else:
                if tokens[j] != ft:
                    return -1
            j += 1
            if not last and j < n and tokens[j] == "ی":
                j += 1
        return j

    def find(self, tokens: Sequence[str], joined: Optional[Sequence[bool]] = None) -> List[Match]:
        """Longest-match scan over a normalized token sequence.

        ``joined[i]`` says that token ``i`` is joined to token ``i - 1`` by a
        zero-width non-joiner. When it is given, a match is rejected if it is
        only part of a longer written word: the token before it is joined to
        it, or the token after it is joined and is not a listed ending."""
        out: List[Match] = []
        i = 0
        n = len(tokens)
        while i < n:
            hit = None
            seen = set()
            cands: List[FormRec] = []
            for st in stems(tokens[i]):
                for rec in self._index.get(st, ()):
                    if rec.key not in seen:
                        seen.add(rec.key)
                        cands.append(rec)
            for st in nisba_stems(tokens[i]):
                for rec in self._index.get(st, ()):
                    if rec.name and len(rec.key) == 1 and rec.key not in seen:
                        seen.add(rec.key)
                        cands.append(rec)
            if cands:
                cands.sort(key=lambda r: -len(r.key))
                for rec in cands:
                    if len(rec.key) > 1 and tokens[i] != rec.key[0]:
                        continue
                    j = self._match_at(tokens, i, rec.key, rec.name)
                    if j < 0:
                        continue
                    if joined is not None:
                        if joined[i]:
                            continue  # second half of a compound
                        if j < n and joined[j] and tokens[j] not in ATTACHED_SUFFIXES:
                            continue  # first half of a compound
                    hit = (rec, j)
                    break
            if hit:
                rec, j = hit
                out.append(Match(rec, i, j, " ".join(tokens[i:j])))
                i = j
            else:
                i += 1
        return out

    def opportunities(self, source_en: str) -> List[Entry]:
        """Entries whose English trigger appears in a source segment. Patterns
        ignore case except where they say otherwise with ``(?-i:...)``."""
        out = []
        for e in self.entries:
            for pat in self._triggers.get(e.id, ()):
                if pat.search(source_en):
                    out.append(e)
                    break
        return out
