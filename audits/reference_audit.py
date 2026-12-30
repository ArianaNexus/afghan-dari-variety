#!/usr/bin/env python3
"""Machine audit of the references labeled Dari in three public resources.

Rules fixed before this run: an opportunity realized with both forms counts as
half an Iranian-form outcome everywhere; intervals come from resampling
documents, because one translator's choice repeats inside a document; and
every share is printed with and without the single largest entry.

What it measures, for each resource and for the reference labeled Dari (D)
beside the reference labeled Persian (P):

1. Code-point profile (raw text; nothing normalized).
2. Surface similarity of D and P for the same source sentence.
3. Segment labels from the Dari Variety Checker (strong markers only).
4. Marker opportunities: where the English source names a concept that the
   contrast lexicon lists, which form the reference realizes.

What it does not do: it does not judge translation quality, and a flag is not
an error. Flags go to native Afghan Dari linguists for review.
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "checker" / "src"))
sys.path.insert(0, str(HERE))

from dari_variety_checker import Lexicon, check_text, score_opportunities, codepoints, tokenize, normalize_chars, spec_hash, __version__  # noqa: E402
from corpora import CORPORA  # noqa: E402
from stats import wilson, bootstrap_mean_ci, cluster_bootstrap_ratio  # noqa: E402

import sacrebleu  # noqa: E402
from sacrebleu.metrics import CHRF  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)


def codepoint_profile(texts):
    tot = Counter()
    seg = Counter()
    for t in texts:
        a = codepoints.audit(t)
        for k, v in a.items():
            tot[k] += v
            if v:
                seg[k] += 1
    n = len(texts)
    ntok = sum(len(tokenize(t)) for t in texts)
    keys = ["arabic_yeh_064A", "alef_maksura_0649", "arabic_kaf_0643", "zwnj_200C", "heh_yeh_above_06C0", "hamza_above_0654",
            "waw_hamza_0624", "pashto_letters", "digits_ascii", "digits_arabic_indic_0660", "digits_ext_arabic_indic_06F0",
            "teh_marbuta_0629", "tatweel_0640"]
    return {
        "segments": n, "tokens": ntok, "chars": tot["chars"],
        "totals": {k: tot[k] for k in keys},
        "segments_with": {k: seg[k] for k in keys},
        "zwnj_per_1000_tokens": round(1000 * tot["zwnj_200C"] / ntok, 2) if ntok else None,
    }


def similarity(rows):
    chrf = CHRF()            # chrF2, character n-gram order 6, no word n-grams
    d = [normalize_chars(r["prs"]) for r in rows]
    p = [normalize_chars(r["pes"]) for r in rows]
    corpus = chrf.corpus_score(d, [p])
    seg_scores = [chrf.sentence_score(a, [b]).score for a, b in zip(d, p)]
    identical = sum(1 for a, b in zip(d, p) if " ".join(a.split()) == " ".join(b.split()))
    tok_ident = sum(1 for r in rows if [t for t, _, _ in tokenize(r["prs"])] == [t for t, _, _ in tokenize(r["pes"])])
    jac = []
    for r in rows:
        a = set(t for t, _, _ in tokenize(r["prs"]))
        b = set(t for t, _, _ in tokenize(r["pes"]))
        jac.append(len(a & b) / len(a | b) if (a | b) else 1.0)
    seg_scores_sorted = sorted(seg_scores)
    n = len(rows)
    mean, lo, hi = bootstrap_mean_ci(seg_scores, n_boot=2000)
    return {
        "chrf_corpus": round(corpus.score, 2), "chrf_signature": str(chrf.get_signature()),
        "chrf_segment_mean": round(mean, 2), "chrf_segment_mean_ci95": [round(lo, 2), round(hi, 2)],
        "chrf_segment_median": round(seg_scores_sorted[n // 2], 2),
        "share_chrf_ge_90": round(sum(1 for s in seg_scores if s >= 90) / n, 4),
        "share_chrf_ge_70": round(sum(1 for s in seg_scores if s >= 70) / n, 4),
        "share_chrf_lt_40": round(sum(1 for s in seg_scores if s < 40) / n, 4),
        "identical_after_normalization": identical, "identical_token_sequence": tok_ident,
        "token_jaccard_mean": round(sum(jac) / n, 4),
    }, seg_scores


def labels(rows, side, lex):
    """Segment labels for one reference side, with document-level intervals."""
    c = Counter()
    per = []
    docs = defaultdict(lambda: [0, 0, 0])     # doc -> [iranian-or-mixed, afghan-or-mixed, determinable]
    for r in rows:
        res = check_text(r[side], lex, orthography=False)
        c[res.label] += 1
        per.append(res)
        if res.label != "unmarked":
            d = docs[r["doc"]]
            d[2] += 1
            if res.label in ("iranian-marked", "mixed"):
                d[0] += 1
            if res.label in ("afghan-marked", "mixed"):
                d[1] += 1
    n = len(rows)
    out = {}
    for k in ("afghan-marked", "iranian-marked", "mixed", "unmarked"):
        p, lo, hi = wilson(c[k], n)
        out[k] = {"n": c[k], "share": round(p, 4), "ci95": [round(lo, 4), round(hi, 4)]}
    determinable = n - c["unmarked"]
    out["determinable"] = determinable
    for name, idx, k in (("iranian_or_mixed_of_determinable", 0, c["iranian-marked"] + c["mixed"]),
                         ("afghan_or_mixed_of_determinable", 1, c["afghan-marked"] + c["mixed"])):
        p, lo, hi = cluster_bootstrap_ratio([(d[idx], d[2]) for d in docs.values()])
        out[name] = {"n": k, "share": round(k / determinable, 4) if determinable else None,
                     "ci95_documents": [round(lo, 4), round(hi, 4)] if determinable and lo == lo else None}
    return out, per


def opportunities(rows, lex, side):
    """Outcome of every marker opportunity for one reference side."""
    per_seg = []
    for r in rows:
        per_seg.append((r["doc"], score_opportunities(r["en"], r[side], lex)))
    return per_seg


def summarize_opps(per_seg, keep):
    """Aggregate the opportunities that ``keep`` accepts. An opportunity realized
    with both forms counts as half an Iranian-form outcome."""
    tot = Counter()
    docs = defaultdict(lambda: [0.0, 0])
    for doc, res in per_seg:
        for o in res:
            if not keep(o):
                continue
            tot[o["outcome"]] += 1
            if o["outcome"] != "neither":
                docs[doc][1] += 1
                docs[doc][0] += 1.0 if o["outcome"] == "iranian" else (0.5 if o["outcome"] == "both" else 0.0)
    decided = tot["afghan"] + tot["iranian"] + tot["both"]
    k = tot["iranian"] + 0.5 * tot["both"]
    out = {"opportunities": sum(tot.values()), "decided": decided, "afghan": tot["afghan"], "iranian": tot["iranian"],
           "both": tot["both"], "neither": tot["neither"], "documents_with_decided": len(docs)}
    if decided:
        p, lo, hi = cluster_bootstrap_ratio(list(docs.values()))
        _, wlo, whi = wilson(k, decided)
        out["iranian_share_of_decided"] = round(k / decided, 4)
        out["ci95_documents"] = [round(lo, 4), round(hi, 4)]
        out["ci95_wilson_if_independent"] = [round(wlo, 4), round(whi, 4)]
    else:
        out["iranian_share_of_decided"] = None
        out["ci95_documents"] = None
        out["ci95_wilson_if_independent"] = None
    return out


def largest_entry(per_seg):
    """The scored entry that supplies most Iranian-form outcomes."""
    c = Counter()
    for doc, res in per_seg:
        for o in res:
            if o["scored"] and o["outcome"] in ("iranian", "both"):
                c[o["entry"]] += 1.0 if o["outcome"] == "iranian" else 0.5
    return c.most_common(1)[0] if c else (None, 0)


def main():
    lex = Lexicon.load()
    report = {
        "tool": "dari-variety-checker %s" % __version__, "normalization_spec_hash": spec_hash(),
        "lexicon": {k: lex.meta.get(k) for k in ("name", "version", "built", "cldr_release", "counts", "lexicon_hash")},
        "lexicon_hash": lex.meta.get("lexicon_hash"), "lexicon_entries": len(lex.entries),
        "rules": {"both_counts_as": 0.5, "intervals": "percentile bootstrap over documents, 5,000 resamples"},
        "sacrebleu": sacrebleu.__version__, "resources": {},
    }
    review_rows = []
    entry_rows = []
    america = "geo.america"
    for name, spec in CORPORA.items():
        rows = spec["load"]()
        D = [r["prs"] for r in rows]
        P = [r["pes"] for r in rows]
        res = {"prs_label": spec["prs_label"], "pes_label": spec["pes_label"], "license": spec["license"], "domain": spec["domain"],
               "segments": len(rows), "documents": len(set(r["doc"] for r in rows)), "document_unit": spec["doc_unit"],
               "dari_translator_ids": sorted(set(r.get("translator", "") for r in rows) - {""})}
        res["codepoints"] = {"prs": codepoint_profile(D), "pes": codepoint_profile(P)}
        res["similarity"], seg_chrf = similarity(rows)
        res["labels"] = {}
        res["labels"]["prs"], perD = labels(rows, "prs", lex)
        res["labels"]["pes"], perP = labels(rows, "pes", lex)
        segD = opportunities(rows, lex, "prs")
        segP = opportunities(rows, lex, "pes")
        top, top_n = largest_entry(segD)
        res["largest_entry_prs"] = {"entry": top, "iranian_form_outcomes": top_n}
        res["opportunities"] = {}
        for side, seg in (("prs", segD), ("pes", segP)):
            res["opportunities"][side] = {
                "scored": summarize_opps(seg, lambda o: o["scored"]),
                "scored_without_america": summarize_opps(seg, lambda o: o["scored"] and o["entry"] != america),
                "america_only": summarize_opps(seg, lambda o: o["entry"] == america),
                "scored_written_or_cldr_trigger": summarize_opps(seg, lambda o: o["scored"] and o["trigger_source"] in ("written", "cldr")),
                "scored_generated_trigger": summarize_opps(seg, lambda o: o["scored"] and o["trigger_source"] == "generated"),
                "all_pairs_with_trigger": summarize_opps(seg, lambda o: True),
            }
        # per-entry table
        byD, byP = defaultdict(Counter), defaultdict(Counter)
        for by, seg in ((byD, segD), (byP, segP)):
            for doc, r_ in seg:
                for o in r_:
                    by[o["entry"]][o["outcome"]] += 1
        ents = []
        for eid in sorted(set(byD) | set(byP), key=lambda x: -(sum(byD[x].values()))):
            e = lex.by_id[eid]
            cd, cp_ = byD[eid], byP[eid]
            row = {"resource": name, "entry": eid, "concept": e.concept, "subtype": e.subtype,
                   "afghan_form": " | ".join(f for f in e.afghan if f not in e.locked.get("afghan", ())),
                   "iranian_form": " | ".join(f for f in e.iranian if f not in e.locked.get("iranian", ())),
                   "scored": "yes" if e.scored else "no", "pair_class": e.pair_class, "trigger_source": e.trigger_source, "status": e.status,
                   "opportunities": sum(cd.values()),
                   "prs_afghan": cd["afghan"], "prs_iranian": cd["iranian"], "prs_both": cd["both"], "prs_neither": cd["neither"],
                   "pes_afghan": cp_["afghan"], "pes_iranian": cp_["iranian"], "pes_both": cp_["both"], "pes_neither": cp_["neither"]}
            ents.append(row)
            entry_rows.append(row)
        res["entries_with_opportunities"] = len(ents)
        res["scored_entries_with_decided_opportunities"] = sum(1 for r in ents if r["scored"] == "yes" and r["prs_afghan"] + r["prs_iranian"] + r["prs_both"] > 0)
        # which strong forms put a label on the "wrong" reference (the tool's false-flag floor)
        wrong = {"prs": Counter(), "pes": Counter()}
        for side, per, bad in (("prs", perD, "iranian"), ("pes", perP, "afghan")):
            for r in per:
                for f in r.flags:
                    if f.side == bad and f.strength == "strong":
                        wrong[side][f.form] += 1
        res["strong_flags_of_the_other_standard"] = {k: [{"form": f, "uses": n} for f, n in v.most_common(12)] for k, v in wrong.items()}
        report["resources"][name] = res
        # review sheet: every Dari-labeled segment with a strong Iranian form
        for r, cr, sc in zip(rows, perD, seg_chrf):
            if cr.label in ("iranian-marked", "mixed"):
                marks = "; ".join("%s=%s [%s]" % (f.code, f.form, f.side) for f in cr.flags if f.strength == "strong")
                review_rows.append({"resource": name, "segment_id": r["id"], "checker_label": cr.label, "strong_markers": marks,
                                    "chrf_vs_persian_ref": round(sc, 1), "english_source": r["en"], "dari_reference": r["prs"],
                                    "persian_reference": r["pes"], "linguist_decision": "", "linguist_note": ""})
    (OUT / "reference-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(OUT / "reference-audit-entries.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(entry_rows[0].keys()))
        w.writeheader()
        w.writerows(entry_rows)
    with open(OUT / "reference-audit-review-sheet.INTERNAL.csv", "w", encoding="utf-8-sig", newline="") as fh:
        cols = ["resource", "segment_id", "checker_label", "strong_markers", "chrf_vs_persian_ref", "english_source", "dari_reference",
                "persian_reference", "linguist_decision", "linguist_note"]
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(review_rows)
    for name, res in report["resources"].items():
        print("==", name, res["segments"], "segments,", res["documents"], "documents |", res["prs_label"], "vs", res["pes_label"])
        for side in ("prs", "pes"):
            L = res["labels"][side]
            print("   labels %s: afghan %d | iranian %d | mixed %d | unmarked %d | iranian-or-mixed of determinable %s | afghan-or-mixed %s" % (
                side, L["afghan-marked"]["n"], L["iranian-marked"]["n"], L["mixed"]["n"], L["unmarked"]["n"],
                L["iranian_or_mixed_of_determinable"], L["afghan_or_mixed_of_determinable"]))
            for cls in ("scored", "scored_without_america", "america_only", "scored_generated_trigger"):
                o = res["opportunities"][side][cls]
                print("   opp %s/%s: n=%d decided=%d afghan=%d iranian=%d both=%d neither=%d | iranian share %s docs-CI %s" % (
                    side, cls, o["opportunities"], o["decided"], o["afghan"], o["iranian"], o["both"], o["neither"],
                    o["iranian_share_of_decided"], o["ci95_documents"]))
        print("   strong flags of the other standard:", json.dumps(res["strong_flags_of_the_other_standard"], ensure_ascii=False)[:500])
    print("review sheet rows:", len(review_rows))


if __name__ == "__main__":
    main()
