# Dari Variety Checker

A small rule-based tool that reads Persian-script text and returns variety risk flags for a person to review: forms that mark a text as Afghan Dari (`prs`) or as Iranian Persian (`pes`).

It flags; people decide. It does not judge translation quality, it has no machine-learned component, and its label is not a verdict. Method, validation and limits are in the design note "Evaluating Afghan Dari Beyond Iranian Persian Defaults" (Ariana Nexus, research report ANR-2026-003).

## Install

```
pip install dari-variety-checker
```

Python 3.9 or later. No dependencies beyond the standard library.

## Use

```
dari-variety-checker check file.txt          # one segment per line
dari-variety-checker check file.txt --json   # one JSON object per segment
dari-variety-checker spec                    # the normalization specification and its hash
```

```python
from dari_variety_checker import Lexicon, check_text, score_opportunities

lex = Lexicon.load()
result = check_text("او به شفاخانه رفت.", lex)
print(result.label)        # afghan-marked
for flag in result.flags:
    print(flag.subtype, flag.form, flag.side, flag.strength)
```

## What it checks

- Lexicon module: the forms of the Afghan Dari Contrast Lexicon, longest match first, after normalization. Only strong markers decide a label; weak markers are reported.
- Calendar module: Solar Hijri and Gregorian month names in the Afghan and Iranian forms, counted in a date context when the name is also an everyday word. Includes a Gregorian and Solar Hijri date converter.
- Code-point module: Arabic yeh and kaf, zero-width non-joiners, digit sets and Pashto letters, counted in the raw text. It reports and never corrects.

Labels: `afghan-marked`, `iranian-marked`, `mixed`, `unmarked`. An unmarked segment holds no strong marker; it may be perfectly good Dari.

## Limits

The checker finds listed forms. It cannot see meaning, context or syntax, and it is silent on most segments. Strong markers are set from counts in news written for Afghanistan and for Iran, and entries carry a review status. Do not use it to judge a person's origin, and do not use its label as a quality score.

## License

Code: Apache-2.0. Lexicon data: CC BY 4.0.

## Tests

```
python -m pytest tests
```
