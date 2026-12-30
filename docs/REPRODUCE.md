# Rerunning the measurements

The result files in `audits/` and `tokenizers/` were computed with the lexicon in `lexicon/` (hash `e5c803216b8f3675`). Each result file records that hash.

1. Install the checker and the analysis requirements: `pip install ./checker -r requirements.txt`.
2. Reference audit. Put the three resources under `data/` as `audits/corpora.py` expects (`data/flores/flores200_dataset`, `data/ntrex`, `data/tico19/tico19-testset`), then run `python audits/reference_audit.py`.
3. Tokenizer pilot. Run `python tokenizers/fertility.py`. It downloads the public tokenizers it can load and skips gated ones.
4. News study. The article text is not released. `audits/news/crawl.py` collects from the same outlets, and `audits/news/out/article-urls.csv` lists the addresses read on December 29, 2026; some will have changed or gone. With a corpus in `data/news`, run `python audits/news/analyze.py`.
5. Tests: `cd checker && python -m pytest -q tests`.

`lexicon/build_lexicon.py` is included for transparency. It needs the CLDR locale files and the working candidate files, which are not part of this release, so the lexicon itself is rebuilt only by its maintainers.
