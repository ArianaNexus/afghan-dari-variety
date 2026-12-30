# Afghan Dari variety: checker, contrast lexicon and analysis code

Code and data released with the design note "Evaluating Afghan Dari Beyond Iranian Persian Defaults: Design note, preregistration and initial measurements for testing machine translation and LLM output" (Ariana Nexus, research report ANR-2026-003, version 0.1). DOI: https://doi.org/10.5281/zenodo.25772003. Full text on the web: https://ariananexus.com/research/afghan-dari-iranian-persian-evaluation-design-note

Afghan Dari (ISO 639-3 `prs`) and Iranian Persian (`pes`) are standard varieties within the Persian macrolanguage. A system asked for Dari can answer with Iranian vocabulary, month names, institutions and spelling. This repository holds the tools the note uses to measure that.

## Contents

| Folder | What it holds | License |
|---|---|---|
| `checker/` | Dari Variety Checker 0.1.0: a rule-based Python package with tests, no dependencies beyond the standard library | Apache-2.0 |
| `lexicon/` | Afghan Dari Contrast Lexicon 0.1 (830 entries, hash `e5c803216b8f3675`), with the source, the review status and the news counts for every form | CC BY 4.0 (data), Apache-2.0 (script) |
| `audits/` | The known-audience news study and the audit of three public references, with their result files | Apache-2.0 (code), CC BY 4.0 (results) |
| `tokenizers/` | The tokenizer pilot and its result file | Apache-2.0 (code), CC BY 4.0 (results) |
| `docs/` | Normalization specification, data sources, and how to rerun the measurements | CC BY 4.0 |

## What is not here

- News article text. `audits/news/out/article-urls.csv` lists the addresses that were read.
- FLORES-200, NTREX-128 and TICO-19. `docs/data-sources.md` says where to get them.
- Candidate entries the authors have not accepted, and the working files behind them.

## Use

```
pip install ./checker
dari-variety-checker check file.txt
```

The checker flags; people decide. It finds listed forms, it cannot see meaning or context, and it is silent on most text. Do not use it to judge a person's origin, and do not use its label as a quality score.

## The lexicon in one paragraph

Each form carries a strength set from counts in news of known audience. A form is `strong` only if it is attested in its own audience's news, near-absent from the other audience's news, and the other audience demonstrably uses its own form for the concept. `weak` forms are also used by the other audience or are ambiguous; `untested` and `unattested` forms could not be tested with this corpus. Only strong forms decide a label. A pair is `scored` at a marker opportunity only when the news of both audiences keeps it apart. Entries have a status: `cldr` (taken from Unicode CLDR), `approved` (compiled by desk research and approved by the authors as part of the full list) or `verified` (entry-level ruling by the authors). Corrections are welcome, especially from Afghan Dari linguists and from Iranian Persian linguists who can confirm the forms listed for Iran: ariananexus.com/contact.

## Cite

Ukasha, H., Haqbani, Z., & Ghaznawi, T. (2026). Evaluating Afghan Dari Beyond Iranian Persian Defaults: Design note, preregistration and initial measurements for testing machine translation and LLM output (Version 0.1; Research Report ANR-2026-003). Ariana Nexus. https://doi.org/10.5281/zenodo.25772003

## Disclosure

Claude (Anthropic) was used under the authors' direction to write this code, to compile the candidate entries of the lexicon from the sources named in the note, and to run the measurements. The authors reviewed and approved the lexicon released here; the status of each entry says how. No Anthropic model rated or labeled any system output. The checker is rule-based and has no learned component.

Ariana Nexus is a Washington, D.C.-headquartered Afghan Language Services and AI Data Firm specializing in Pashto, Dari and 22 additional Afghan languages.
