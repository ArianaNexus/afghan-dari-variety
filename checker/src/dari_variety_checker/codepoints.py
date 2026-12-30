"""Code-point and orthography audit. Counts; never fixes.

The audit reads the RAW text. It reports what an evaluator needs to see before
scoring: letters typed with Arabic code points where Persian-script standards
use other ones, zero-width non-joiner use, digit sets, and Pashto letters
(which are correct inside Pashto-origin terms in Dari text).
"""
from __future__ import annotations

from collections import Counter
from typing import Dict

CLASSES = {
    "arabic_yeh_064A": "ي",
    "alef_maksura_0649": "ى",
    "farsi_yeh_06CC": "ی",
    "arabic_kaf_0643": "ك",
    "keheh_06A9": "ک",
    "zwnj_200C": "‌",
    "zwj_200D": "‍",
    "tatweel_0640": "ـ",
    "heh_yeh_above_06C0": "ۀ",
    "hamza_above_0654": "ٔ",
    "teh_marbuta_0629": "ة",
    "heh_goal_06C1": "ہ",
    "heh_doachashmee_06BE": "ھ",
    "waw_hamza_0624": "ؤ",
    "yeh_hamza_0626": "ئ",
    "afghani_sign_060B": "؋",
    "rial_sign_FDFC": "﷼",
    "arabic_percent_066A": "٪",
    "arabic_comma_060C": "،",
    "arabic_decimal_066B": "٫",
    "arabic_thousands_066C": "٬",
}

# Letters used in Pashto and not in the Persian alphabet of either standard.
PASHTO_LETTERS = "ټډړڼښږڅځګېۍئ".replace("ئ", "")  # yeh-hamza is shared; excluded
PASHTO_SET = set(PASHTO_LETTERS)

ASCII_DIGITS = set("0123456789")
ARABIC_INDIC = set(chr(0x0660 + i) for i in range(10))
EXT_ARABIC_INDIC = set(chr(0x06F0 + i) for i in range(10))


def audit(text: str) -> Dict[str, int]:
    """Return counts for one text."""
    c = Counter(text)
    out = {name: c.get(ch, 0) for name, ch in CLASSES.items()}
    out["pashto_letters"] = sum(c.get(ch, 0) for ch in PASHTO_SET)
    out["digits_ascii"] = sum(c.get(ch, 0) for ch in ASCII_DIGITS)
    out["digits_arabic_indic_0660"] = sum(c.get(ch, 0) for ch in ARABIC_INDIC)
    out["digits_ext_arabic_indic_06F0"] = sum(c.get(ch, 0) for ch in EXT_ARABIC_INDIC)
    out["arabic_script_letters"] = sum(
        n for ch, n in c.items() if "؀" <= ch <= "ۿ" and ch.isalpha()
    )
    out["chars"] = len(text)
    return out


def flags(text: str):
    """Code-point findings an evaluator should look at, as (code, count, note)."""
    a = audit(text)
    out = []
    if a["arabic_kaf_0643"]:
        out.append(("ORTH-KAF", a["arabic_kaf_0643"],
                    "Arabic kaf (U+0643) where Persian-script text uses keheh (U+06A9)"))
    if a["arabic_yeh_064A"]:
        out.append(("ORTH-YEH", a["arabic_yeh_064A"],
                    "Arabic yeh (U+064A); correct in Pashto-spelled names, a defect inside Dari words"))
    if a["alef_maksura_0649"]:
        out.append(("ORTH-ALEF-MAKSURA", a["alef_maksura_0649"],
                    "Alef maksura (U+0649) used as yeh"))
    sets = [k for k in ("digits_ascii", "digits_arabic_indic_0660", "digits_ext_arabic_indic_06F0") if a[k]]
    if len(sets) > 1:
        out.append(("ORTH-DIGITS-MIXED", len(sets), "More than one digit set in one text: " + ", ".join(sets)))
    if a["digits_arabic_indic_0660"]:
        out.append(("ORTH-DIGITS-ARABIC", a["digits_arabic_indic_0660"],
                    "Arabic-Indic digits (U+0660-0669); Persian-script locales use U+06F0-06F9"))
    return out
