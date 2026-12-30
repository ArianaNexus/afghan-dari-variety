"""Dari Variety Checker: rule-based variety risk flags for Afghan Dari text.

The checker flags; people decide. See the design note for the method and its
limits.
"""
from .check import check_text, score_opportunities, Flag, Result, LABELS
from .lexicon import Lexicon, Entry
from .normalize import normalize_chars, tokenize, tokenize_joined, spec_hash, SPEC
from . import codepoints, calendar_markers

__version__ = "0.1.0"
__all__ = ["check_text", "score_opportunities", "Flag", "Result", "LABELS", "Lexicon", "Entry",
           "normalize_chars", "tokenize", "tokenize_joined", "spec_hash", "SPEC", "codepoints", "calendar_markers", "__version__"]
