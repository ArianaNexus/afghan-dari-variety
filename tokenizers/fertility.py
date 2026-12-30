#!/usr/bin/env python3
"""Tokenizer fertility pilot: how many tokens does the same content cost in
Afghan Dari, Iranian Persian, Pashto and English?

Data: the multi-parallel references of FLORES-200, NTREX-128 and TICO-19 (the
same English sentences translated into each language), and the contrast
lexicon's paired forms. Tokenizers: every publicly downloadable tokenizer in
the list below that loads without accepting a gate. Tokenizers of models
whose vocabularies are not public (for example Claude and Gemini) are not
measured here; their token counts need each provider's counting endpoint.

A ratio above 1.00 means Dari costs more tokens than Iranian Persian for the
same sentences. Results are descriptive and are reported whatever their sign.
"""
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "audits"))
sys.path.insert(0, str(ROOT / "checker" / "src"))
from corpora import CORPORA  # noqa: E402
from dari_variety_checker import Lexicon  # noqa: E402

SPECS = [
    ("openai-cl100k_base", "tiktoken", "cl100k_base", "OpenAI GPT-4 and GPT-3.5 family"),
    ("openai-o200k_base", "tiktoken", "o200k_base", "OpenAI GPT-4o family and later"),
    ("xlm-roberta", "hf", "FacebookAI/xlm-roberta-base", "XLM-RoBERTa; also the encoder under COMET-22"),
    ("mbert", "hf", "google-bert/bert-base-multilingual-cased", "Multilingual BERT"),
    ("nllb-200", "hf", "facebook/nllb-200-distilled-600M", "NLLB-200"),
    ("mt5", "spm", "google/mt5-base", "mT5; also the base of MetricX"),
    ("bloom", "hf", "bigscience/bloom", "BLOOM"),
    ("qwen3", "hf", "Qwen/Qwen3-0.6B", "Alibaba Qwen3 family"),
    ("deepseek-v3", "hf", "deepseek-ai/DeepSeek-V3", "DeepSeek V3"),
    ("phi-4", "hf", "microsoft/phi-4", "Microsoft Phi-4"),
    ("gpt-oss", "hf", "openai/gpt-oss-20b", "OpenAI gpt-oss (o200k_harmony)"),
    ("gemma-3", "hf", "google/gemma-3-1b-it", "Google Gemma 3 (gated; skipped if not accessible)"),
    ("llama-3", "hf", "meta-llama/Llama-3.2-1B-Instruct", "Meta Llama 3 (gated; skipped if not accessible)"),
    ("mistral-nemo", "hf", "mistralai/Mistral-Nemo-Instruct-2407", "Mistral Nemo, Tekken tokenizer (gated; skipped if not accessible)"),
    ("aya-expanse", "hf", "CohereLabs/aya-expanse-8b", "Cohere Aya Expanse (gated; skipped if not accessible)"),
]


def load(kind, ref):
    if kind == "tiktoken":
        import tiktoken
        enc = tiktoken.get_encoding(ref)
        return lambda s: len(enc.encode(s, disallowed_special=()))
    if kind == "hf":
        from tokenizers import Tokenizer
        tok = Tokenizer.from_pretrained(ref)
        return lambda s: len(tok.encode(s, add_special_tokens=False).ids)
    if kind == "spm":
        import sentencepiece as spm
        from huggingface_hub import hf_hub_download
        p = hf_hub_download(ref, "spiece.model")
        sp = spm.SentencePieceProcessor(model_file=p)
        return lambda s: len(sp.encode(s))
    raise ValueError(kind)


def ratio_ci(a, b, n_boot=2000, seed=20261229):
    """sum(a)/sum(b) with a paired percentile bootstrap over sentences."""
    rng = random.Random(seed)
    n = len(a)
    vals = []
    for _ in range(n_boot):
        sa = sb = 0
        for _ in range(n):
            j = rng.randrange(n)
            sa += a[j]
            sb += b[j]
        vals.append(sa / sb)
    vals.sort()
    return sum(a) / sum(b), vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]


def paired_ci(a, b, n_boot=2000, seed=20261229):
    """Mean of a[i] - b[i] with a paired percentile bootstrap."""
    rng = random.Random(seed)
    n = len(a)
    d = [x - y for x, y in zip(a, b)]
    vals = []
    for _ in range(n_boot):
        vals.append(sum(d[rng.randrange(n)] for _ in range(n)) / n)
    vals.sort()
    return sum(d) / n, vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]


def main():
    lex = Lexicon.load()
    raw = json.loads((ROOT / "lexicon" / "afghan-dari-contrast-lexicon.json").read_text(encoding="utf-8"))
    # Word-level comparison: pairs whose two sides are both attested in their own audience's news
    # (at least 10 uses each). The form compared on each side is the one that news uses most.
    pairs = []
    for d in raw["entries"]:
        fc = d.get("form_counts") or {}
        best = {}
        for side in ("afghan", "iranian"):
            cand = [(v["own_uses"], f) for f, v in (fc.get(side) or {}).items() if f not in d["locked"][side]]
            if cand:
                best[side] = max(cand)
        if len(best) == 2 and best["afghan"][0] >= 10 and best["iranian"][0] >= 10:
            pairs.append((d["id"], best["afghan"][1], best["iranian"][1]))
    data = {name: spec["load"]() for name, spec in CORPORA.items()}
    out = {"tokenizers": {}, "skipped": [], "resources": {k: len(v) for k, v in data.items()}, "lexicon_pairs": len(pairs),
           "lexicon_hash": lex.meta.get("lexicon_hash"), "lexicon_entries": len(lex.entries),
           "pair_rule": "pairs with at least 10 uses of each side's form in its own audience's news; the most used form on each side"}
    for key, kind, ref, note in SPECS:
        try:
            count = load(kind, ref)
            count("آزمایش")
        except Exception as e:
            out["skipped"].append({"tokenizer": key, "source": ref, "reason": type(e).__name__ + ": " + str(e)[:140]})
            print("SKIP", key, type(e).__name__, str(e)[:100], flush=True)
            continue
        res = {"source": ref, "note": note, "resources": {}}
        for name, rows in data.items():
            cols = {}
            for lang in ("en", "prs", "pes", "pus"):
                cols[lang] = [count(r[lang]) if r[lang] else 0 for r in rows]
            keep = [i for i in range(len(rows)) if all(cols[l][i] > 0 for l in ("en", "prs", "pes"))]
            d = {"sentences": len(keep)}
            for lang in ("en", "prs", "pes", "pus"):
                toks = sum(cols[lang][i] for i in keep)
                chars = sum(len(rows[i][lang]) for i in keep)
                words = sum(len(rows[i][lang].split()) for i in keep)
                d[lang] = {"tokens": toks, "tokens_per_sentence": round(toks / len(keep), 2),
                           "chars_per_token": round(chars / toks, 3) if toks else None,
                           "tokens_per_word": round(toks / words, 3) if words else None}
            a = [cols["prs"][i] for i in keep]
            b = [cols["pes"][i] for i in keep]
            e = [cols["en"][i] for i in keep]
            r, lo, hi = ratio_ci(a, b)
            d["prs_over_pes"] = {"ratio": round(r, 4), "ci95": [round(lo, 4), round(hi, 4)]}
            r, lo, hi = ratio_ci(a, e)
            d["prs_over_en"] = {"ratio": round(r, 4), "ci95": [round(lo, 4), round(hi, 4)]}
            r, lo, hi = ratio_ci(b, e)
            d["pes_over_en"] = {"ratio": round(r, 4), "ci95": [round(lo, 4), round(hi, 4)]}
            keep_p = [i for i in keep if cols["pus"][i] > 0]
            if keep_p:
                r, lo, hi = ratio_ci([cols["pus"][i] for i in keep_p], [cols["en"][i] for i in keep_p])
                d["pus_over_en"] = {"ratio": round(r, 4), "ci95": [round(lo, 4), round(hi, 4)], "sentences": len(keep_p)}
            # the same comparison with the zero-width non-joiner removed from both sides
            a2 = [count(rows[i]["prs"].replace("‌", "")) for i in keep]
            b2 = [count(rows[i]["pes"].replace("‌", "")) for i in keep]
            r, lo, hi = ratio_ci(a2, b2)
            d["prs_over_pes_without_zwnj"] = {"ratio": round(r, 4), "ci95": [round(lo, 4), round(hi, 4)]}
            res["resources"][name] = d
        af = [count(a) for _, a, _ in pairs]
        ir = [count(i) for _, _, i in pairs]
        md, mlo, mhi = paired_ci(af, ir)
        res["lexicon_pairs"] = {
            "pairs": len(pairs), "mean_tokens_afghan_form": round(sum(af) / len(af), 3), "mean_tokens_iranian_form": round(sum(ir) / len(ir), 3),
            "mean_difference": round(md, 3), "mean_difference_ci95": [round(mlo, 3), round(mhi, 3)],
            "afghan_form_costs_more": sum(1 for x, y in zip(af, ir) if x > y), "equal": sum(1 for x, y in zip(af, ir) if x == y),
            "iranian_form_costs_more": sum(1 for x, y in zip(af, ir) if x < y),
        }
        out["tokenizers"][key] = res
        f = res["resources"]["FLORES-200"]
        print("%-20s FLORES prs/pes %.3f %s | no-ZWNJ %.3f | prs/en %.2f pes/en %.2f pus/en %.2f | lexicon AF %.2f IR %.2f (AF>IR %d, = %d, AF<IR %d)" % (
            key, f["prs_over_pes"]["ratio"], f["prs_over_pes"]["ci95"], f["prs_over_pes_without_zwnj"]["ratio"], f["prs_over_en"]["ratio"],
            f["pes_over_en"]["ratio"], f.get("pus_over_en", {}).get("ratio", float("nan")), res["lexicon_pairs"]["mean_tokens_afghan_form"],
            res["lexicon_pairs"]["mean_tokens_iranian_form"], res["lexicon_pairs"]["afghan_form_costs_more"], res["lexicon_pairs"]["equal"],
            res["lexicon_pairs"]["iranian_form_costs_more"]), flush=True)
    (HERE / "out" / "tokenizer-fertility.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("skipped:", [s["tokenizer"] for s in out["skipped"]])


if __name__ == "__main__":
    main()
