"""Loaders for the public multi-parallel resources that label Dari separately.

Each loader returns a list of dicts: {"id", "en", "prs", "pes", "pus"} where
"prs" is the reference labeled Dari, "pes" the reference labeled Persian or
Farsi, and "pus" the Pashto reference (used only by the tokenizer analysis).
The data are read from local copies fetched from the official sources; see
DATA-SOURCES.md for URLs, licenses and checksums. Nothing here is redistributed.
"""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def flores200():
    base = DATA / "flores" / "flores200_dataset"
    out = []
    for split, ext in (("dev", "dev"), ("devtest", "devtest")):
        cols = {}
        for lang in ("eng_Latn", "prs_Arab", "pes_Arab", "pbt_Arab"):
            cols[lang] = (base / split / ("%s.%s" % (lang, ext))).read_text(encoding="utf-8").split("\n")
            if cols[lang] and cols[lang][-1] == "":
                cols[lang].pop()
        n = len(cols["eng_Latn"])
        assert all(len(v) == n for v in cols.values()), split
        meta = (base / ("metadata_%s.tsv" % split)).read_text(encoding="utf-8").split("\n")[1:]
        urls = [m.split("\t")[0] for m in meta if m.strip()]
        assert len(urls) == n, (split, len(urls), n)
        for i in range(n):
            out.append({"id": "%s:%d" % (split, i + 1), "split": split, "doc": urls[i], "en": cols["eng_Latn"][i], "prs": cols["prs_Arab"][i],
                        "pes": cols["pes_Arab"][i], "pus": cols["pbt_Arab"][i]})
    return out


NTREX_BLOCK = 16


def ntrex128():
    base = DATA / "ntrex"
    cols = {}
    for key, name in (("en", "newstest2019-src.eng.txt"), ("prs", "newstest2019-ref.prs.txt"),
                      ("pes", "newstest2019-ref.fas.txt"), ("pus", "newstest2019-ref.pus.txt")):
        lines = (base / name).read_text(encoding="utf-8").split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        cols[key] = lines
    n = len(cols["en"])
    assert all(len(v) == n for v in cols.values())
    # The files used here carry no document identifiers. The source is the WMT19 news test set, in which the
    # sentences of one article are consecutive, so blocks of NTREX_BLOCK consecutive sentences stand in for documents.
    return [{"id": "ntrex:%d" % (i + 1), "split": "test", "doc": "block:%d" % (i // NTREX_BLOCK), "en": cols["en"][i], "prs": cols["prs"][i],
             "pes": cols["pes"][i], "pus": cols["pus"][i]} for i in range(n)]


def tico19():
    base = DATA / "tico19" / "tico19-testset"
    out = []
    for split in ("dev", "test"):
        tabs = {}
        for key, code in (("prs", "prs"), ("pes", "fa"), ("pus", "ps")):
            rows = list(csv.reader(open(base / split / ("%s.en-%s.tsv" % (split, code)), encoding="utf-8"),
                                   delimiter="\t", quoting=csv.QUOTE_NONE))[1:]
            tabs[key] = {r[4]: r for r in rows}
        ids = [r for r in tabs["prs"]]
        for sid in ids:
            if sid not in tabs["pes"]:
                continue
            a, b = tabs["prs"][sid], tabs["pes"][sid]
            c = tabs["pus"].get(sid)
            out.append({"id": "%s:%s" % (split, sid), "split": split, "doc": a[5] if len(a) > 5 else sid.split(":")[0],
                        "translator": a[7] if len(a) > 7 else "", "en": a[2].strip(), "prs": a[3].strip(), "pes": b[3].strip(),
                        "pus": c[3].strip() if c else ""})
    return out


CORPORA = {
    "FLORES-200": {"load": flores200, "doc_unit": "source article (address in the metadata file)", "prs_label": "prs_Arab (Dari)", "pes_label": "pes_Arab (Western Persian)",
                   "license": "CC BY-SA 4.0", "domain": "Wikinews, Wikijunior, Wikivoyage"},
    "NTREX-128": {"load": ntrex128, "doc_unit": "block of %d consecutive sentences (the files carry no document identifiers)" % NTREX_BLOCK, "prs_label": "prs (Dari)", "pes_label": "fas (Persian)",
                  "license": "CC BY-SA 4.0", "domain": "news (WMT19 test set)"},
    "TICO-19": {"load": tico19, "doc_unit": "source document (address in the data file)", "prs_label": "prs (Dari)", "pes_label": "fa (Farsi)",
                "license": "CC0", "domain": "COVID-19 health and science"},
}
