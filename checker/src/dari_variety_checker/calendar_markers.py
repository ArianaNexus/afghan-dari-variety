"""Month names and Solar Hijri date arithmetic.

Month names come from Unicode CLDR: locale ``fa_AF`` for Afghan Dari and
locale ``fa`` for Iranian Persian (see the lexicon's CLDR-derived entries for
the release tag). Many month names are also everyday words (سرطان is "cancer",
میزان is "amount", جدی is "serious", تیر is "arrow", مهر is "affection", and
می is a verbal prefix), and all twelve Afghan solar names are also names of
the zodiac. A month name therefore counts only when it stands in a date
context, unless it has no other common reading.

Date context, in order of strictness:

- a day before the name: a number from 1 to 31, or an ordinal word («ششم جدی»),
  with «ماه» or «برج» allowed in between («۱۵ برج حمل»);
- the word «ماه» directly before or after the name («ماه سرطان», «تیر ماه»);
- a year after the name («حمل ۱۴۰۴», «حمل سال ۱۴۰۴»), in the range that fits
  the calendar.

The words «برج», «سال», «تاریخ» and «اول» alone are not a date context:
«برج سرطان» is also the sign of the zodiac, and «رقم اول میزان» is not a date.
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

AF_SOLAR = ["حمل", "ثور", "جوزا", "سرطان", "اسد", "سنبله", "میزان", "عقرب", "قوس", "جدی", "دلو", "حوت"]
IR_SOLAR = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
AF_GREG = ["جنوری", "فبروری", "مارچ", "اپریل", "می", "جون", "جولای", "اگست", "سپتمبر", "اکتوبر", "نومبر", "دسمبر"]
IR_GREG = ["ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر"]

# Forms outside CLDR that are attested in one standard. They are listed for
# review by native linguists of that standard before they are scored.
IR_GREG_VARIANTS = {7: ["ژوییه"]}
AF_GREG_VARIANTS = {8: ["آگست"]}
# Iranian solar month names written as one word with «ماه» («آذرماه»).
IR_SOLAR_JOINED = {name + "ماه": n for n, name in enumerate(IR_SOLAR, 1)}

# Forms used by both audiences: reported, never counted as a marker.
# «می» is May in Afghan usage and is also written by Iranian outlets;
# «آگوست» occurs in Afghan-audience news and is not the CLDR form of either locale.
SHARED = {"می": 5, "آگوست": 8}

# Names with no other common reading: counted without date context.
UNAMBIGUOUS = set(
    ["فروردین", "اردیبهشت", "خرداد", "مرداد", "شهریور", "اسفند",
     "ژانویه", "فوریه", "آوریل", "ژوئن", "ژوئیه", "ژوییه", "سپتامبر", "اکتبر", "نوامبر", "دسامبر",
     "جنوری", "فبروری", "مارچ", "اپریل", "اگست", "آگست", "سپتمبر", "اکتوبر", "نومبر", "دسمبر"]
) | set(IR_SOLAR_JOINED)
# Names that are also everyday words or numbers' neighbours: the strictest context.
EVERYDAY = set(["میزان", "سرطان", "جدی", "دلو", "قوس", "حمل", "اسد", "تیر", "مهر", "دی", "بهمن", "مه", "می"])
# «میزان ۱۴۰۰» can be an amount, so a bare year after it is not enough.
_NO_BARE_YEAR = set(["میزان"])

_ORD_UNITS = ["یکم", "دوم", "سوم", "چهارم", "پنجم", "ششم", "هفتم", "هشتم", "نهم", "دهم", "یازدهم", "دوازدهم", "سیزدهم",
              "چهاردهم", "پانزدهم", "شانزدهم", "هفدهم", "هجدهم", "هژدهم", "نوزدهم", "بیستم", "سیم", "سیام"]
_ORDINALS = set(_ORD_UNITS) | set("و" + u for u in _ORD_UNITS[:9])
_WEAK_ORDINALS = set(["اول", "یکم"])
_MONTH_WORDS = set(["ماه", "برج"])

# Lunar Hijri month names are shared by both standards. They are recognized so
# that a reviewer sees them; the date arithmetic below does not cover them.
LUNAR = set(["محرم", "ربیعالاول", "ربیعالثانی", "جمادیالاول", "جمادیالثانی", "رجب", "شعبان", "رمضان", "شوال", "ذیقعده", "ذیحجه",
             "ذیالقعده", "ذیالحجه"])


def _is_day(tok: str) -> bool:
    return tok.isdigit() and 1 <= int(tok) <= 31


def _is_year(tok: str, calendar: str) -> bool:
    if not (tok.isdigit() and len(tok) == 4):
        return False
    y = int(tok)
    return 1300 <= y <= 1420 if calendar == "solar" else 1900 <= y <= 2100


def _day_before(tokens: Sequence[str], i: int, everyday: bool) -> bool:
    if i <= 0:
        return False
    prev = tokens[i - 1]
    if prev in _MONTH_WORDS and i >= 2:
        prev = tokens[i - 2]
    if _is_day(prev) or prev in _ORDINALS:
        return True
    return (not everyday) and prev in _WEAK_ORDINALS


def in_date_context(tokens: Sequence[str], i: int, calendar: str = "solar") -> bool:
    """True when the month name at ``tokens[i]`` stands in a date."""
    tok = tokens[i]
    everyday = tok in EVERYDAY
    n = len(tokens)
    prev = tokens[i - 1] if i > 0 else ""
    nxt = tokens[i + 1] if i + 1 < n else ""
    nxt2 = tokens[i + 2] if i + 2 < n else ""
    if _day_before(tokens, i, everyday):
        return True
    if tok == "می":
        # «ماه می‌شود» is the verbal prefix; only a day before or a year after makes it May
        return _is_year(nxt, "gregorian")
    if prev == "ماه" or nxt == "ماه":
        return True
    if nxt == "سال" and _is_year(nxt2, calendar):
        return True
    if _is_year(nxt, calendar) and tok not in _NO_BARE_YEAR:
        return True
    return False


def month_table() -> List[Tuple[str, str, int, str]]:
    """(form, side, month_number, calendar) for every listed month form."""
    rows = []
    for i, f in enumerate(AF_SOLAR, 1):
        rows.append((f, "afghan", i, "solar"))
    for i, f in enumerate(IR_SOLAR, 1):
        rows.append((f, "iranian", i, "solar"))
    for f, i in IR_SOLAR_JOINED.items():
        rows.append((f, "iranian", i, "solar"))
    for i, f in enumerate(AF_GREG, 1):
        rows.append((f, "afghan", i, "gregorian"))
    for i, f in enumerate(IR_GREG, 1):
        rows.append((f, "iranian", i, "gregorian"))
    for i, fs in IR_GREG_VARIANTS.items():
        for f in fs:
            rows.append((f, "iranian", i, "gregorian"))
    for i, fs in AF_GREG_VARIANTS.items():
        for f in fs:
            rows.append((f, "afghan", i, "gregorian"))
    for f, i in SHARED.items():
        if not any(r[0] == f for r in rows):
            rows.append((f, "afghan", i, "gregorian"))
    return rows


_TABLE = None


def find_months(tokens: Sequence[str]):
    """Yield (index, form, side, month_number, calendar, counted) for month
    names in a normalized token sequence. ``counted`` is False for forms used
    by both audiences. Names that need a date context and stand outside one
    are not yielded at all."""
    global _TABLE
    if _TABLE is None:
        _TABLE = {}
        for form, side, num, cal in month_table():
            _TABLE.setdefault(form, []).append((side, num, cal))
    for i, tok in enumerate(tokens):
        rows = _TABLE.get(tok)
        if not rows:
            continue
        if tok not in UNAMBIGUOUS and not in_date_context(tokens, i, rows[0][2]):
            continue
        for side, num, cal in rows:
            yield (i, tok, side, num, cal, tok not in SHARED)


def find_lunar(tokens: Sequence[str]):
    """Yield (index, form) for Lunar Hijri month names (shared; information only)."""
    for i, tok in enumerate(tokens):
        if tok in LUNAR:
            yield (i, tok)


# ---------------------------------------------------------------------------
# Solar Hijri (Jalali) arithmetic, after the algorithm published by Borkowski
# and used by the open-source "jalaali" libraries. Valid for 1178-1633 SH.
# Afghanistan and Iran name the months differently and have differed on the
# leap rule, so comparisons allow one day of tolerance.
# ---------------------------------------------------------------------------
_BREAKS = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178]


def _div(a: int, b: int) -> int:
    """Integer division truncated toward zero, as the reference algorithm uses."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def _mod(a: int, b: int) -> int:
    return a - _div(a, b) * b


def _jal_cal(jy: int):
    bl = len(_BREAKS)
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    if jy < jp or jy >= _BREAKS[bl - 1]:
        raise ValueError("Solar Hijri year out of range: %d" % jy)
    jump = 0
    for i in range(1, bl):
        jm = _BREAKS[i]
        jump = jm - jp
        if jy < jm:
            break
        leap_j = leap_j + _div(jump, 33) * 8 + _div(_mod(jump, 33), 4)
        jp = jm
    n = jy - jp
    leap_j = leap_j + _div(n, 33) * 8 + _div(_mod(n, 33) + 3, 4)
    if _mod(jump, 33) == 4 and jump - n == 4:
        leap_j += 1
    leap_g = _div(gy, 4) - _div((_div(gy, 100) + 1) * 3, 4) - 150
    march = 20 + leap_j - leap_g
    if jump - n < 6:
        n = n - jump + _div(jump + 4, 33) * 33
    leap = _mod(_mod(n + 1, 33) - 1, 4)
    if leap == -1:
        leap = 4
    return leap, gy, march


def _g2d(gy: int, gm: int, gd: int) -> int:
    d = (_div((gy + _div(gm - 8, 6) + 100100) * 1461, 4)
         + _div(153 * _mod(gm + 9, 12) + 2, 5) + gd - 34840408)
    d = d - _div(_div(gy + 100100 + _div(gm - 8, 6), 100) * 3, 4) + 752
    return d


def _d2g(jdn: int):
    j = 4 * jdn + 139361631
    j = j + _div(_div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
    i = _div(_mod(j, 1461), 4) * 5 + 308
    gd = _div(_mod(i, 153), 5) + 1
    gm = _mod(_div(i, 153), 12) + 1
    gy = _div(j, 1461) - 100100 + _div(8 - gm, 6)
    return gy, gm, gd


def _j2d(jy: int, jm: int, jd: int) -> int:
    _, gy, march = _jal_cal(jy)
    return _g2d(gy, 3, march) + (jm - 1) * 31 - _div(jm, 7) * (jm - 7) + jd - 1


def gregorian_to_solar(gy: int, gm: int, gd: int) -> Tuple[int, int, int]:
    """Convert a Gregorian date to the Solar Hijri calendar (year, month, day)."""
    jdn = _g2d(gy, gm, gd)
    jy = gy - 621
    leap, gy2, march = _jal_cal(jy)
    jdn1f = _g2d(gy2, 3, march)
    k = jdn - jdn1f
    if k >= 0:
        if k <= 185:
            return jy, 1 + _div(k, 31), _mod(k, 31) + 1
        k -= 186
    else:
        jy -= 1
        k += 179
        if leap == 1:
            k += 1
    return jy, 7 + _div(k, 30), _mod(k, 30) + 1


def solar_to_gregorian(jy: int, jm: int, jd: int) -> Tuple[int, int, int]:
    """Convert a Solar Hijri date to the Gregorian calendar (year, month, day)."""
    return _d2g(_j2d(jy, jm, jd))


def dates_agree(greg: Tuple[int, int, int], solar: Tuple[int, int, int], tolerance_days: int = 1) -> bool:
    """True when a Gregorian date and a Solar Hijri date name the same day,
    within the tolerance."""
    return abs(_g2d(*greg) - _j2d(*solar)) <= tolerance_days
