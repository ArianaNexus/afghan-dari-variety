"""Command line: ``dari-variety-checker check FILE`` and ``... spec``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .check import check_text
from .lexicon import Lexicon
from .normalize import SPEC, spec_hash


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="dari-variety-checker",
        description="Rule-based variety risk flags for Afghan Dari text. Flags are for human review; they are not a verdict.",
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check", help="scan a UTF-8 text file, one segment per line")
    c.add_argument("file", help="path, or - for standard input")
    c.add_argument("--lexicon", help="path to a lexicon JSON file")
    c.add_argument("--status", action="append",
                   help="use only entries with this review status (repeatable); default: all")
    c.add_argument("--json", action="store_true", help="one JSON object per line")
    sub.add_parser("spec", help="print the normalization specification and its hash")
    args = ap.parse_args(argv)

    if args.cmd == "spec":
        print(json.dumps({"hash": spec_hash(), "spec": SPEC}, ensure_ascii=False, indent=2))
        return 0
    if args.cmd != "check":
        ap.print_help()
        return 2

    lex = Lexicon.load(Path(args.lexicon) if args.lexicon else None, statuses=args.status)
    fh = sys.stdin if args.file == "-" else open(args.file, encoding="utf-8")
    totals = {}
    n = 0
    for line in fh:
        line = line.rstrip("\n")
        if not line.strip():
            continue
        n += 1
        r = check_text(line, lex)
        totals[r.label] = totals.get(r.label, 0) + 1
        if args.json:
            print(json.dumps({"segment": n, **r.to_dict()}, ensure_ascii=False))
        else:
            marks = "; ".join("%s:%s(%s,%s)" % (f.subtype, f.form, f.side or "-", f.strength)
                              for f in r.flags if f.kind != "orthography" or f.strength != "info")
            print("%d\t%s\t%s" % (n, r.label, marks))
    if not args.json:
        print("# segments: %d | %s" % (n, " | ".join("%s: %d" % (k, v) for k, v in sorted(totals.items()))),
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
