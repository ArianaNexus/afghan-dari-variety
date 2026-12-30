#!/usr/bin/env python3
"""Known-audience news study.

Part 1, attestation: for every form in the contrast lexicon, how often does it
occur in news written for readers in Afghanistan and in news written for
readers in Iran, and in how many outlets?

Part 2, two rules set from those counts.

- Pair rule (used at marker opportunities). A pair is KEPT APART in one
  audience's news when the other side's forms make up at most PAIR_CUT of
  that audience's uses of the pair and the one-sided 95% Clopper-Pearson upper
  bound of that share is at most MAX_SHARE. A pair is SCORED only if it is
  kept apart in the news of both audiences.
- Form rule (used for labels). A form is STRONG only if three things hold:
  (i) attested: it occurs at least MIN_USES times in at least MIN_OUTLETS
  outlets of its own audience; (ii) near-absent abroad: the one-sided 95%
  upper bound of its rate in the other audience's news is at most MAX_RATE
  per million tokens; (iii) displaced: the other audience's news keeps the
  pair apart, that is, it demonstrably uses its own form for the concept.
  A form that fails (i) is UNATTESTED. A form that passes (i) and (ii) but
  not (iii) is UNTESTED: its absence from the other audience's news may only
  mean that the topic is rare there. Neither is ever counted.

Part 3, validation on held-out text: with strengths set from one half of the
articles, label the paragraphs of the other half and compare each label with
the outlet's audience. A second pass leaves one outlet out at a time.

No human rating is involved, and no model output is scored here.
"""
import csv
import email.utils
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "checker" / "src"))
sys.path.insert(0, str(ROOT / "audits"))
from dari_variety_checker import Lexicon, codepoints  # noqa: E402
from dari_variety_checker.calendar_markers import find_months  # noqa: E402
from dari_variety_checker.normalize import norm_form, tokenize_joined  # noqa: E402
from stats import wilson, cp_upper  # noqa: E402

NEWS = Path(os.environ.get("NEWS_OUT", str(ROOT / "data" / "news")))
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

MIN_USES = 10          # form rule (i): uses in own-audience news
MIN_OUTLETS = 3        # form rule (i): outlets of its own audience
MAX_RATE = 10e-6       # form rule (ii): upper bound of the rate in the other audience's news
MAX_SHARE = 0.10       # pair rule: upper bound of the other form's share, each side
PAIR_MIN = 10          # descriptive groups: uses of the pair needed to describe it
PAIR_CUT = 0.05        # descriptive groups: observed share that counts as "almost never"
MIN_PAR_TOKENS = 15
PASHTO_SHARE = 0.004   # articles with a larger share of Pashto letters are excluded as Pashto text
SIDES = ("afghan", "iranian")
OTHER = {"afghan": "iranian", "iranian": "afghan"}
MONTH_SETS = [("solar", "afghan"), ("solar", "iranian"), ("gregorian", "afghan"), ("gregorian", "iranian")]


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    try:
        return email.utils.parsedate_to_datetime(s).date().isoformat()
    except Exception:
        return None


def load(lex):
    """Read the corpus and match every paragraph once."""
    outlets = json.loads((NEWS / "OUTLETS.json").read_text(encoding="utf-8"))
    arts = []
    dropped = Counter()
    for key, o in outlets.items():
        p = NEWS / (key + ".jsonl")
        if not p.exists():
            continue
        seen_par = set()
        for line in open(p, encoding="utf-8"):
            a = json.loads(line)
            cp = codepoints.audit(a["text"])
            if cp["arabic_script_letters"] and cp["pashto_letters"] / cp["arabic_script_letters"] > PASHTO_SHARE:
                dropped[key + ":pashto"] += 1
                continue
            pars = []
            zwnj = 0
            for par in a["text"].split("\n"):
                if par in seen_par:
                    continue  # repeated boilerplate inside one outlet
                seen_par.add(par)
                toks, joined = tokenize_joined(par)
                if len(toks) < MIN_PAR_TOKENS:
                    continue
                forms = Counter()
                used = set()
                months = Counter()
                for i, form, side, num, cal, counted in find_months(toks):
                    if counted:
                        months[(cal, side, num, form)] += 1
                    used.add(i)
                for m in lex.find(toks, joined):
                    if m.side == "shared" or any(k in used for k in range(m.token_start, m.token_end)):
                        continue
                    forms[m.rec.key] += 1
                pars.append({"n": len(toks), "forms": forms, "months": months})
                zwnj += par.count("‌")
            if not pars:
                dropped[key + ":short"] += 1
                continue
            arts.append({"outlet": key, "side": o["side"], "url": a["url"], "date": parse_date(a.get("date")), "pars": pars, "zwnj": zwnj})
    return outlets, arts, dropped


def totals(sel):
    """Per-form and per-month counts by outlet, and token totals by side."""
    form_by_outlet = defaultdict(Counter)      # outlet -> Counter(form key)
    month_by_outlet = defaultdict(Counter)     # outlet -> Counter((cal, side, num, form))
    tokens = Counter()
    for a in sel:
        fo, mo = form_by_outlet[a["outlet"]], month_by_outlet[a["outlet"]]
        for par in a["pars"]:
            fo.update(par["forms"])
            mo.update(par["months"])
            tokens[a["side"]] += par["n"]
    return form_by_outlet, month_by_outlet, tokens


def form_counts(lex, outlets, form_by_outlet):
    """Uses of every form in its own audience's news and in the other's."""
    side_of = {k: o["side"] for k, o in outlets.items()}
    out = {}
    for key, rec in lex.forms.items():
        if rec.side == "shared" and not rec.listings:
            continue
        own = other = own_out = 0
        per = {}
        for ok, c in form_by_outlet.items():
            n = c.get(key, 0)
            if not n:
                continue
            per[ok] = n
            if rec.side == "shared":
                continue
            if side_of[ok] == rec.side:
                own += n
                own_out += 1
            else:
                other += n
        out[key] = {"form": rec.form, "side": rec.side, "locked": rec.locked, "own": own, "own_outlets": own_out, "other": other, "by_outlet": per}
    return out


def form_evidence(lex, outlets, form_by_outlet, tokens, min_uses=MIN_USES, min_outlets=MIN_OUTLETS, max_rate=MAX_RATE, max_share=MAX_SHARE):
    """Apply the pair rule and the form rule. Returns (forms, pairs)."""
    fev = form_counts(lex, outlets, form_by_outlet)
    pairs = pair_stats(lex, fev, max_share)
    for key, d in fev.items():
        rec = lex.forms[key]
        if rec.side == "shared":
            d["strength"], d["basis"] = "weak", "listed for both standards; never counted"
            continue
        if rec.locked:
            d["strength"], d["basis"] = "weak", "locked by review; never counted"
            continue
        own, own_out, other = d["own"], d["own_outlets"], d["other"]
        n_other = tokens[OTHER[rec.side]]
        ub = cp_upper(other, n_other) if n_other else 1.0
        d["other_rate_upper_per_million"] = round(ub * 1e6, 2)
        own_name = "Afghan" if rec.side == "afghan" else "Iranian"
        oth_name = "Iranian" if rec.side == "afghan" else "Afghan"
        flag = "apart_in_iranian_news" if rec.side == "afghan" else "apart_in_afghan_news"
        displaced = any(pairs[e.id][flag] for e, sd in rec.listings if sd == rec.side and e.id in pairs)
        d["displaced"] = displaced
        if own < min_uses or own_out < min_outlets:
            d["strength"] = "unattested"
            d["basis"] = "%d uses in %d %s-audience outlets (needs %d uses in %d outlets)" % (own, own_out, own_name, min_uses, min_outlets)
        elif ub > max_rate:
            d["strength"] = "weak"
            d["basis"] = "%d uses in %s-audience news (upper bound %.1f per million tokens, above %d)" % (other, oth_name, ub * 1e6, round(max_rate * 1e6))
        elif not displaced:
            d["strength"] = "untested"
            d["basis"] = "%d uses in %d %s-audience outlets and %d in %s-audience news, but that news does not show which form it uses for the concept" % (
                own, own_out, own_name, other, oth_name)
        else:
            d["strength"] = "strong"
            d["basis"] = "%d uses in %d %s-audience outlets; %d uses in %s-audience news (upper bound %.1f per million tokens), which uses its own form" % (
                own, own_out, own_name, other, oth_name, ub * 1e6)
    return fev, pairs


def month_evidence(outlets, month_by_outlet, tokens, min_uses=MIN_USES, min_outlets=MIN_OUTLETS, max_rate=MAX_RATE, max_share=MAX_SHARE):
    """Month names form closed sets known from CLDR, and a corpus of a few
    months cannot attest every name. The form rule is therefore applied to
    each set as a whole: the twelve names of one calendar in one standard."""
    side_of = {k: o["side"] for k, o in outlets.items()}
    out = {}
    for cal, side in MONTH_SETS:
        own = other = 0
        own_outlets = set()
        for ok, c in month_by_outlet.items():
            for (c_cal, c_side, num, form), n in c.items():
                if c_cal != cal or c_side != side:
                    continue
                if side_of[ok] == side:
                    own += n
                    own_outlets.add(ok)
                else:
                    other += n
        n_other = tokens[OTHER[side]]
        ub = cp_upper(other, n_other) if n_other else 1.0
        out[(cal, side)] = {"own": own, "own_outlets": len(own_outlets), "other": other, "other_rate_upper_per_million": round(ub * 1e6, 2)}
    for cal, side in MONTH_SETS:
        d = out[(cal, side)]
        # (iii) displaced: in the other audience's news, this set's share of the calendar's month names
        o_own = out[(cal, OTHER[side])]["own"]          # the other audience's own names, in its own news
        n = d["other"] + o_own
        d["share_in_other_news_upper"] = round(cp_upper(d["other"], n), 4) if n else 1.0
        displaced = bool(n) and d["share_in_other_news_upper"] <= max_share
        if d["own"] < min_uses or d["own_outlets"] < min_outlets:
            d["strength"] = "unattested"
        elif d["other_rate_upper_per_million"] > max_rate * 1e6:
            d["strength"] = "weak"
        elif not displaced:
            d["strength"] = "untested"
        else:
            d["strength"] = "strong"
    return out


def strong_sets(fev, mev):
    sf = {"afghan": set(), "iranian": set()}
    for k, d in fev.items():
        if d["strength"] == "strong":
            sf[d["side"]].add(k)
    sm = set(k for k, d in mev.items() if d["strength"] == "strong")
    return sf, sm


def label(par, sf, sm):
    a = r = 0
    for k, n in par["forms"].items():
        if k in sf["afghan"]:
            a += n
        elif k in sf["iranian"]:
            r += n
    for (cal, side, num, form), n in par["months"].items():
        if (cal, side) in sm:
            if side == "afghan":
                a += n
            else:
                r += n
    if a and r:
        return "mixed", a, r
    if r:
        return "iranian-marked", a, r
    if a:
        return "afghan-marked", a, r
    return "unmarked", a, r


def evaluate(arts, sf, sm, tally=None):
    """Paragraph- and article-level label tables by audience."""
    par = {"afghan": Counter(), "iranian": Counter()}
    art = {"afghan": Counter(), "iranian": Counter()}
    by_outlet = defaultdict(Counter)
    for a in arts:
        A = R = 0
        for p in a["pars"]:
            lab, x, y = label(p, sf, sm)
            par[a["side"]][lab] += 1
            by_outlet[a["outlet"]][lab] += 1
            A += x
            R += y
            if tally is not None:
                wrong = "iranian" if a["side"] == "afghan" else "afghan"
                if (wrong == "iranian" and y) or (wrong == "afghan" and x):
                    for k, n in p["forms"].items():
                        if k in sf[wrong]:
                            tally[a["side"]][" ".join(k)] += n
                    for (cal, side, num, form), n in p["months"].items():
                        if side == wrong and (cal, side) in sm:
                            tally[a["side"]]["month: " + form] += n
        lab = "mixed" if (A and R) else ("iranian-marked" if R else ("afghan-marked" if A else "unmarked"))
        # article-level rule: the side with at least 3 times the other's strong forms
        if A and R:
            lab = "afghan-marked" if A >= 3 * R else ("iranian-marked" if R >= 3 * A else "mixed")
        art[a["side"]][lab] += 1
    return par, art, by_outlet


def summarize(tab):
    """Agreement of labels with audience."""
    out = {}
    for side in SIDES:
        c = tab[side]
        n = sum(c.values())
        det = n - c["unmarked"]
        own = c["afghan-marked"] if side == "afghan" else c["iranian-marked"]
        other = c["iranian-marked"] if side == "afghan" else c["afghan-marked"]
        p, lo, hi = wilson(own, det)
        q, qlo, qhi = wilson(other, n)
        o2, o2lo, o2hi = wilson(own, n)
        out[side] = {"units": n, "determinable": det, "coverage": round(det / n, 4) if n else None,
                     "own_label": own, "other_label": other, "mixed": c["mixed"],
                     "own_share_of_determinable": round(p, 4) if det else None, "own_ci95": [round(lo, 4), round(hi, 4)] if det else None,
                     "own_rate": round(o2, 5) if n else None, "own_rate_ci95": [round(o2lo, 5), round(o2hi, 5)] if n else None,
                     "other_rate": round(q, 5) if n else None, "other_rate_ci95": [round(qlo, 5), round(qhi, 5)] if n else None}
    af, ir = tab["afghan"], tab["iranian"]
    for lab, own_side, other_side in (("afghan-marked", af, ir), ("iranian-marked", ir, af)):
        k, n = own_side[lab], own_side[lab] + other_side[lab]
        p, lo, hi = wilson(k, n)
        out["precision_" + lab] = {"correct": k, "labeled": n, "precision": round(p, 4) if n else None, "ci95": [round(lo, 4), round(hi, 4)] if n else None}
    # precision of the Iranian-marked label if only a small share of the text were Iranian
    n_ir, n_af = sum(ir.values()), sum(af.values())
    if n_ir and n_af:
        tpr = ir["iranian-marked"] / n_ir
        fpr = af["iranian-marked"] / n_af
        out["iranian_marked_precision_at_prevalence"] = {
            str(pi): (round(pi * tpr / (pi * tpr + (1 - pi) * fpr), 4) if (pi * tpr + (1 - pi) * fpr) else None) for pi in (0.02, 0.05, 0.10, 0.50)}
    return out


def pair_stats(lex, fev, max_share=MAX_SHARE):
    """Counts of each pair on each side, the descriptive group and the pair rule."""
    out = {}
    for e in lex.entries:
        if e.id.startswith("month."):
            continue
        c = {"afghan": {"A": 0, "B": 0}, "iranian": {"A": 0, "B": 0}}
        per_outlet = defaultdict(lambda: {"A": 0, "B": 0})
        nA = nB = 0
        for side, forms, slot in (("afghan", e.afghan, "A"), ("iranian", e.iranian, "B")):
            for form in forms:
                key = tuple(norm_form(form))
                d = fev.get(key)
                if d is None or d["side"] == "shared" or d["locked"]:
                    continue
                if slot == "A":
                    nA += 1
                else:
                    nB += 1
                own, other = d["own"], d["other"]
                c[side][slot] += own                 # own-audience news
                c[OTHER[side]][slot] += other        # the other audience's news
                for ok, n in d["by_outlet"].items():
                    per_outlet[ok][slot] += n
        out[e.id] = classify(e.id, c, nA, nB, max_share)
        out[e.id]["by_outlet"] = {k: v for k, v in per_outlet.items()}
    return out


def classify(eid, c, nA, nB, max_share=MAX_SHARE):
    a_af, b_af = c["afghan"]["A"], c["afghan"]["B"]
    a_ir, b_ir = c["iranian"]["A"], c["iranian"]["B"]
    n_af, n_ir = a_af + b_af, a_ir + b_ir
    d = {"counts": {"afghan_audience_news": {"afghan_form": a_af, "iranian_form": b_af},
                    "iranian_audience_news": {"afghan_form": a_ir, "iranian_form": b_ir}},
         "countable_forms": {"afghan": nA, "iranian": nB}}
    ub_af = cp_upper(b_af, n_af) if n_af else 1.0
    ub_ir = cp_upper(a_ir, n_ir) if n_ir else 1.0
    d["upper_share_of_B_in_afghan_news"] = round(ub_af, 4)
    d["upper_share_of_A_in_iranian_news"] = round(ub_ir, 4)
    # kept apart in one audience's news: the other side's forms are at most PAIR_CUT of the uses seen,
    # and the upper bound of that share is at most max_share
    d["apart_in_afghan_news"] = bool(nA and nB and n_af and b_af / n_af <= PAIR_CUT and ub_af <= max_share)
    d["apart_in_iranian_news"] = bool(nA and nB and n_ir and a_ir / n_ir <= PAIR_CUT and ub_ir <= max_share)
    d["scored"] = d["apart_in_afghan_news"] and d["apart_in_iranian_news"]
    if not nA or not nB:
        cls = "no countable pair"
    elif n_af < PAIR_MIN:
        cls = "too few uses in Afghan-audience news"
    else:
        b = b_af / n_af
        if b > 0.5:
            cls = "form B is the majority in Afghan-audience news"
        elif b > PAIR_CUT:
            cls = "divided in Afghan-audience news"
        elif n_ir < PAIR_MIN:
            cls = "kept apart in Afghan-audience news; too few uses in Iranian-audience news"
        elif a_ir / n_ir > PAIR_CUT:
            cls = "form A is also in Iranian use"
        else:
            cls = "kept apart on both sides"
    d["pair_class"] = cls
    d["basis"] = "Afghan-audience news: form A %d, form B %d. Iranian-audience news: form A %d, form B %d." % (a_af, b_af, a_ir, b_ir)
    return d


def month_pairs(lex, outlets, month_by_outlet, mev):
    """Pair statistics for month entries. Because one name is rarely frequent
    enough in a corpus of a few months, the pair rule is applied to the pooled
    names of each calendar; every month of that calendar takes the result."""
    side_of = {k: o["side"] for k, o in outlets.items()}
    per = defaultdict(lambda: {"afghan": {"A": 0, "B": 0}, "iranian": {"A": 0, "B": 0}})
    pooled = {cal: {"afghan": {"A": 0, "B": 0}, "iranian": {"A": 0, "B": 0}} for cal in ("solar", "gregorian")}
    for ok, c in month_by_outlet.items():
        aud = side_of[ok]
        for (cal, side, num, form), n in c.items():
            slot = "A" if side == "afghan" else "B"
            per["month.%s.%02d" % (cal, num)][aud][slot] += n
            pooled[cal][aud][slot] += n
    out = {}
    for e in lex.entries:
        if not e.id.startswith("month."):
            continue
        cal = e.id.split(".")[1]
        own = classify(e.id, per[e.id], 1, 1)
        pool = classify(e.id, pooled[cal], 1, 1)
        own["pooled_counts"] = pool["counts"]
        own["scored"] = pool["scored"]
        own["pair_class"] = pool["pair_class"] + " (the twelve %s month names pooled)" % ("Solar Hijri" if cal == "solar" else "Gregorian")
        own["afghan_strength"] = mev[(cal, "afghan")]["strength"]
        own["iranian_strength"] = mev[(cal, "iranian")]["strength"]
        own["basis"] = "Month names are judged as a set. Afghan set: %d uses in %d Afghan-audience outlets, %d in Iranian-audience news. Iranian set: %d uses in %d Iranian-audience outlets, %d in Afghan-audience news." % (
            mev[(cal, "afghan")]["own"], mev[(cal, "afghan")]["own_outlets"], mev[(cal, "afghan")]["other"],
            mev[(cal, "iranian")]["own"], mev[(cal, "iranian")]["own_outlets"], mev[(cal, "iranian")]["other"])
        out[e.id] = own
    return out, pooled


def main():
    lex = Lexicon.load()
    outlets, arts, dropped = load(lex)
    stats = defaultdict(Counter)
    dates = defaultdict(list)
    for a in arts:
        s = stats[a["outlet"]]
        s["articles"] += 1
        s["paragraphs"] += len(a["pars"])
        s["tokens"] += sum(p["n"] for p in a["pars"])
        s["zwnj"] += a["zwnj"]
        if a["date"]:
            dates[a["outlet"]].append(a["date"])
            s["dated"] += 1
    print("articles kept:", len(arts), "| dropped:", dict(dropped))

    # split by article parity inside each outlet
    idx = defaultdict(int)
    for a in arts:
        a["half"] = "calibration" if idx[a["outlet"]] % 2 == 0 else "validation"
        idx[a["outlet"]] += 1
    with open(OUT / "article-urls.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["outlet", "audience", "address", "date", "half"])
        for a in arts:
            w.writerow([a["outlet"], a["side"], a["url"], a["date"] or "", a["half"]])

    # ---- Parts 1 and 2 on ALL articles (this is what the released lexicon records)
    fbo, mbo, tok = totals(arts)
    fev, pairs = form_evidence(lex, outlets, fbo, tok)
    mev = month_evidence(outlets, mbo, tok)
    mpairs, pooled_months = month_pairs(lex, outlets, mbo, mev)
    all_pairs = dict(pairs)
    all_pairs.update(mpairs)

    (OUT / "form-evidence.json").write_text(json.dumps({
        "rule": {"min_uses": MIN_USES, "min_outlets": MIN_OUTLETS, "max_rate_per_million": MAX_RATE * 1e6, "displaced_max_share_upper_bound": MAX_SHARE},
        "tokens": dict(tok), "lexicon_hash": lex.meta.get("lexicon_hash"),
        "forms": {" ".join(k): {x: y for x, y in d.items()} for k, d in fev.items()},
        "month_sets": {"%s.%s" % k: v for k, v in mev.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "pair-evidence.json").write_text(json.dumps({
        "rule": {"max_share_upper_bound": MAX_SHARE, "describe_min_uses": PAIR_MIN, "describe_cut": PAIR_CUT},
        "lexicon_hash": lex.meta.get("lexicon_hash"),
        "entries": {k: {x: y for x, y in v.items() if x != "by_outlet"} for k, v in all_pairs.items()}}, ensure_ascii=False, indent=1), encoding="utf-8")

    af_outlets = sorted(k for k in stats if outlets[k]["side"] == "afghan")
    rows = []
    for e in lex.entries:
        v = all_pairs[e.id]
        c = v["counts"]
        a_af, b_af = c["afghan_audience_news"]["afghan_form"], c["afghan_audience_news"]["iranian_form"]
        a_ir, b_ir = c["iranian_audience_news"]["afghan_form"], c["iranian_audience_news"]["iranian_form"]

        def shown(side):
            forms = e.afghan if side == "afghan" else e.iranian
            keep = [f for f in forms if f not in e.locked.get(side, ())]
            return " | ".join(keep)
        row = {"id": e.id, "concept": e.concept, "subtype": e.subtype, "status": e.status,
               "afghan_form": shown("afghan"), "iranian_form": shown("iranian"),
               "afghan_news_afghan_form": a_af, "afghan_news_iranian_form": b_af,
               "afghan_news_iranian_share": round(b_af / (a_af + b_af), 4) if a_af + b_af else "",
               "iranian_news_afghan_form": a_ir, "iranian_news_iranian_form": b_ir,
               "iranian_news_afghan_share": round(a_ir / (a_ir + b_ir), 4) if a_ir + b_ir else "",
               "pair_class": v["pair_class"], "scored": "yes" if v["scored"] else "no",
               "upper_share_of_B_in_afghan_news": v["upper_share_of_B_in_afghan_news"],
               "upper_share_of_A_in_iranian_news": v["upper_share_of_A_in_iranian_news"]}
        bo = v.get("by_outlet", {})
        for k in af_outlets:
            row["%s_af" % k] = bo.get(k, {}).get("A", 0)
            row["%s_ir" % k] = bo.get(k, {}).get("B", 0)
        rows.append(row)
    rows.sort(key=lambda r: -(r["afghan_news_afghan_form"] + r["afghan_news_iranian_form"]))
    with open(OUT / "media-attestation.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(OUT / "form-attestation.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["form", "listed_for", "entries", "own_audience_uses", "own_audience_outlets", "other_audience_uses",
                    "other_rate_upper_per_million", "strength", "basis"])
        for k, d in sorted(fev.items(), key=lambda x: -(x[1]["own"] + x[1]["other"])):
            rec = lex.forms[k]
            w.writerow([d["form"], d["side"], "; ".join(e.id for e, _ in rec.listings), d["own"], d["own_outlets"], d["other"],
                        d.get("other_rate_upper_per_million", ""), d["strength"], d["basis"]])

    # ---- Part 3a: split-half validation
    cal = [a for a in arts if a["half"] == "calibration"]
    val = [a for a in arts if a["half"] == "validation"]
    fbo_c, mbo_c, tok_c = totals(cal)
    fev_c, _ = form_evidence(lex, outlets, fbo_c, tok_c)
    mev_c = month_evidence(outlets, mbo_c, tok_c)
    sf_c, sm_c = strong_sets(fev_c, mev_c)
    tally = {"afghan": Counter(), "iranian": Counter()}
    par, art, by_outlet = evaluate(val, sf_c, sm_c, tally)
    split = {"paragraph": summarize(par), "article": summarize(art),
             "paragraph_table": {k: dict(v) for k, v in par.items()}, "article_table": {k: dict(v) for k, v in art.items()},
             "by_outlet_paragraph": {k: dict(v) for k, v in by_outlet.items()},
             "strong_forms_used": {"afghan": len(sf_c["afghan"]), "iranian": len(sf_c["iranian"]), "month_sets": sorted("%s.%s" % k for k in sm_c)},
             "wrong_side_flags": {side: [{"form": f, "uses": n} for f, n in tally[side].most_common(12)] for side in SIDES}}

    # ---- Part 3b: the strengths assumed when the entries were drafted, same validation half
    raw = json.loads((ROOT / "lexicon" / "afghan-dari-contrast-lexicon.json").read_text(encoding="utf-8"))
    sf_p = {"afghan": set(), "iranian": set()}
    for d in raw["entries"]:
        if d["id"].startswith("month."):
            continue
        for side in SIDES:
            if d.get("prior_%s_strength" % side) != "strong":
                continue
            for f in d[side]:
                key = tuple(norm_form(f))
                rec = lex.forms.get(key)
                if rec is not None and rec.side == side and not rec.locked:
                    sf_p[side].add(key)
    par0, art0, _ = evaluate(val, sf_p, set(MONTH_SETS))
    prior = {"paragraph": summarize(par0), "article": summarize(art0), "strong_forms_used": {s: len(sf_p[s]) for s in SIDES}}

    # ---- Part 3c: leave one outlet out
    loo = {}
    for held in sorted(stats):
        train = [a for a in arts if a["outlet"] != held]
        test = [a for a in arts if a["outlet"] == held]
        f_t, m_t, t_t = totals(train)
        sf_t, sm_t = strong_sets(form_evidence(lex, outlets, f_t, t_t)[0], month_evidence(outlets, m_t, t_t))
        p_, a_, _ = evaluate(test, sf_t, sm_t)
        side = outlets[held]["side"]
        cp_ = p_[side]
        n = sum(cp_.values())
        det = n - cp_["unmarked"]
        own = cp_["afghan-marked"] if side == "afghan" else cp_["iranian-marked"]
        other = cp_["iranian-marked"] if side == "afghan" else cp_["afghan-marked"]
        ca = a_[side]
        na = sum(ca.values())
        deta = na - ca["unmarked"]
        owna = ca["afghan-marked"] if side == "afghan" else ca["iranian-marked"]
        loo[held] = {"side": side, "paragraphs": n, "determinable": det, "own": own, "other": other, "mixed": cp_["mixed"],
                     "own_share": round(own / det, 4) if det else None, "other_rate": round(other / n, 5) if n else None,
                     "articles": na, "articles_determinable": deta, "articles_own": owna,
                     "articles_own_share": round(owna / deta, 4) if deta else None,
                     "articles_other": ca["iranian-marked"] if side == "afghan" else ca["afghan-marked"], "articles_mixed": ca["mixed"]}

    # ---- sensitivity of the split-half result to the form rule
    sens = []
    for max_rate, min_outlets, max_share in ((10e-6, 3, 0.10), (10e-6, 2, 0.10), (20e-6, 3, 0.10), (50e-6, 3, 0.10), (10e-6, 3, 0.20), (10e-6, 3, 1.0)):
        sf_s, sm_s = strong_sets(form_evidence(lex, outlets, fbo_c, tok_c, max_rate=max_rate, min_outlets=min_outlets, max_share=max_share)[0],
                                 month_evidence(outlets, mbo_c, tok_c, max_rate=max_rate, min_outlets=min_outlets, max_share=max_share))
        p_, _, _ = evaluate(val, sf_s, sm_s)
        sm = summarize(p_)
        sens.append({"max_rate_per_million": max_rate * 1e6, "min_outlets": min_outlets, "max_share": max_share,
                     "strong_afghan": len(sf_s["afghan"]), "strong_iranian": len(sf_s["iranian"]),
                     "other_rate_afghan_side": sm["afghan"]["other_rate"], "other_rate_iranian_side": sm["iranian"]["other_rate"],
                     "own_rate_afghan_side": sm["afghan"]["own_rate"], "own_rate_iranian_side": sm["iranian"]["own_rate"],
                     "precision_afghan": sm["precision_afghan-marked"]["precision"], "precision_iranian": sm["precision_iranian-marked"]["precision"]})

    sf_all, sm_all = strong_sets(fev, mev)
    groups = Counter(v["pair_class"] for k, v in pairs.items())
    by_sub = {side: Counter() for side in SIDES}
    for k in sf_all["afghan"] | sf_all["iranian"]:
        rec = lex.forms[k]
        by_sub[rec.side][rec.listings[0][0].subtype] += 1
    report = {
        "collected": "2026-12-29", "lexicon_hash": lex.meta.get("lexicon_hash"), "lexicon_entries": len(lex.entries),
        "rules": {"form_min_uses": MIN_USES, "form_min_outlets": MIN_OUTLETS, "form_max_rate_per_million": MAX_RATE * 1e6,
                  "pair_max_share_upper_bound": MAX_SHARE, "describe_min_uses": PAIR_MIN, "describe_cut": PAIR_CUT,
                  "min_paragraph_tokens": MIN_PAR_TOKENS, "pashto_letter_share_excluded_above": PASHTO_SHARE},
        "outlets": {k: {"name": outlets[k]["name"], "audience": outlets[k]["side"], "articles": v["articles"], "paragraphs": v["paragraphs"],
                        "tokens": v["tokens"], "zwnj_per_1000_tokens": round(1000 * v["zwnj"] / v["tokens"], 1) if v["tokens"] else None,
                        "dated_articles": v["dated"], "first_date": min(dates[k]) if dates[k] else None, "last_date": max(dates[k]) if dates[k] else None}
                    for k, v in stats.items()},
        "dropped": dict(dropped),
        "totals": {side: {"articles": sum(1 for a in arts if a["side"] == side),
                          "paragraphs": sum(len(a["pars"]) for a in arts if a["side"] == side),
                          "tokens": tok[side],
                          "zwnj_per_1000_tokens": round(1000 * sum(a["zwnj"] for a in arts if a["side"] == side) / tok[side], 1)} for side in SIDES},
        "released_set": {"strong_forms": {s: len(sf_all[s]) for s in SIDES}, "strong_month_sets": sorted("%s.%s" % k for k in sm_all),
                         "strong_forms_by_subtype": {s: dict(by_sub[s]) for s in SIDES},
                         "weak_forms": {s: sum(1 for d in fev.values() if d["side"] == s and d["strength"] == "weak") for s in SIDES},
                         "unattested_forms": {s: sum(1 for d in fev.values() if d["side"] == s and d["strength"] == "unattested") for s in SIDES},
                         "untested_forms": {s: sum(1 for d in fev.values() if d["side"] == s and d["strength"] == "untested") for s in SIDES},
                         "shared_forms": sum(1 for d in fev.values() if d["side"] == "shared"),
                         "scored_pairs": sum(1 for v in all_pairs.values() if v["scored"])},
        "month_sets": {"%s.%s" % k: v for k, v in mev.items()},
        "month_pairs_pooled": pooled_months,
        "pair_groups": dict(groups),
        "validation_split_half": split, "validation_prior_strengths": prior, "leave_one_outlet_out": loo, "rule_sensitivity": sens,
    }
    (OUT / "news-study.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print("TOTALS", {s: {k: v for k, v in report["totals"][s].items()} for s in SIDES})
    print("released set:", json.dumps(report["released_set"], ensure_ascii=False))
    print("month sets:", json.dumps(report["month_sets"], ensure_ascii=False))
    print("pair groups:", json.dumps(report["pair_groups"], ensure_ascii=False))
    for lvl in ("paragraph", "article"):
        s = split[lvl]
        print("SPLIT-HALF %s: " % lvl + " | ".join("%s-audience: n %d, own label %.1f%%, other label %.2f%%, mixed %d" % (
            side, s[side]["units"], 100 * s[side]["own_rate"], 100 * s[side]["other_rate"], s[side]["mixed"]) for side in SIDES))
        print("   precision afghan-marked:", s["precision_afghan-marked"], "| iranian-marked:", s["precision_iranian-marked"],
              "| at prevalence:", s.get("iranian_marked_precision_at_prevalence"))
    print("wrong-side flags:", json.dumps(split["wrong_side_flags"], ensure_ascii=False)[:900])
    print("PRIOR strengths, paragraph:", prior["paragraph"]["precision_afghan-marked"], prior["paragraph"]["precision_iranian-marked"])
    print("LEAVE-ONE-OUTLET-OUT:")
    for k, v in loo.items():
        print("  %-14s %-8s par %5d det %5d own %5d other %4d mixed %4d own-share %s other-rate %s" % (
            k, v["side"], v["paragraphs"], v["determinable"], v["own"], v["other"], v["mixed"], v["own_share"], v["other_rate"]))
    print("SENSITIVITY:", json.dumps(sens))


if __name__ == "__main__":
    main()
