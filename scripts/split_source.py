#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按小节把抽取好的英文源文切成译文分片。

用法：
    .venv/bin/python scripts/split_source.py --chapter 7
输出 work/src/chNN.partK.en.txt。
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PARTS = {
    7: [("A", "7.1", "7.5"), ("B", "7.6", "7.9"), ("C", "7.10", "7.12")],
    8: [("A", "8.1", "8.5"), ("B", "8.6", "8.9"), ("C", "8.10", "8.12"),
        ("D", "8.13", "8.14"), ("E", "8.15", "8.18")],
    9: [("A", "9.1", "9.6"), ("B", "9.7", "9.12")],
    10: [("A", "10.1", "10.3"), ("B", "10.4", "10.7"), ("C", "10.8", "10.13"),
         ("D", "10.14", "10.17"), ("E", "10.18", "10.20"), ("F", "10.21", "10.23")],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    args = ap.parse_args()
    ch = args.chapter
    text = (ROOT / "work" / "src" / ("ch%02d.en.txt" % ch)).read_text(encoding="utf-8")
    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^## (\d+\.\d+)\s", text, re.M)]
    starts = {no: pos for pos, no in heads}
    order = [no for _, no in heads]

    parts = PARTS[ch]
    for i, (key, first, last) in enumerate(parts):
        if first not in starts:
            raise SystemExit("缺少小节 " + first)
        start = starts[first]
        if i + 1 < len(parts):
            nxt = parts[i + 1][1]
            end = starts[nxt]
        else:
            end = len(text)
        body = text[start:end].strip()
        header = "# Chapter %d — Part %s (%s–%s)\n\n" % (ch, key, first, last)
        out = ROOT / "work" / "src" / ("ch%02d.part%s.en.txt" % (ch, key))
        out.write_text(header + body + "\n", encoding="utf-8")
        print("part %s  %s–%s  %d 字符  -> %s" % (key, first, last, len(body), out.name))


if __name__ == "__main__":
    main()