#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按小节把抽取好的英文源文切成译文分片。

用法：
    .venv/bin/python scripts/split_source.py --chapter 7          # 用手工 PARTS 表
    .venv/bin/python scripts/split_source.py --chapter 1 --auto   # 按字符预算自动切
输出 work/src/chNN.partK.en.txt（另有 chNN.parts.json 记录分片范围）。
"""
from __future__ import annotations

import argparse
import json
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


def auto_parts(text, sections, budget):
    """按 ## N.x 边界分组；单节超长时再按空行块切分（不切断代码围栏）。"""
    bounds = [pos for pos, _ in sections] + [len(text)]
    chunks = []
    for i, (pos, no) in enumerate(sections):
        body = text[pos:bounds[i + 1]]
        if len(body) <= budget:
            chunks.append((no, body))
            continue
        blocks = body.split("\n\n")
        cur, size = [], 0
        for b in blocks:
            if cur and size + len(b) + 2 > budget:
                chunks.append((no, "\n\n".join(cur)))
                cur, size = [], 0
            cur.append(b)
            size += len(b) + 2
        if cur:
            chunks.append((no, "\n\n".join(cur)))

    groups, cur, size = [], [], 0
    for no, body in chunks:
        if cur and size + len(body) > budget:
            groups.append(cur)
            cur, size = [], 0
        cur.append((no, body))
        size += len(body)
    if cur:
        groups.append(cur)
    # 末片过小时并入前一组合
    if len(groups) > 1 and sum(len(b) for _, b in groups[-1]) < 4000:
        groups[-2].extend(groups[-1])
        groups.pop()
    # 首片过小时并入后一组合
    if len(groups) > 1 and sum(len(b) for _, b in groups[0]) < 4000:
        groups[1][:0] = groups[0]
        groups.pop(0)

    out = []
    for gi, g in enumerate(groups):
        key = chr(ord("A") + gi) if gi < 26 else "P%d" % gi
        first, last = g[0][0], g[-1][0]
        label_first = first if first == last else "%s(%d)" % (first, len(g))
        out.append((key, label_first, last, "".join(b for _, b in g)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--budget", type=int, default=20000)
    args = ap.parse_args()
    ch = args.chapter
    text = (ROOT / "work" / "src" / ("ch%02d.en.txt" % ch)).read_text(encoding="utf-8")
    heads = [(m.start(), m.group(1)) for m in re.finditer(r"^## (\d+\.\d+)\s", text, re.M)]
    starts = {no: pos for pos, no in heads}
    order = [no for _, no in heads]

    if args.auto:
        parts = auto_parts(text, heads, args.budget)
        spec = []
        for key, first, last, body in parts:
            header = "# Chapter %d — Part %s (%s–%s)\n\n" % (ch, key, first, last)
            out = ROOT / "work" / "src" / ("ch%02d.part%s.en.txt" % (ch, key))
            out.write_text(header + body.strip() + "\n", encoding="utf-8")
            spec.append({"key": key, "first": first, "last": last, "chars": len(body)})
            print("part %s  %s–%s  %d 字符  -> %s" % (key, first, last, len(body), out.name))
        (ROOT / "work" / "src" / ("ch%02d.parts.json" % ch)).write_text(
            json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return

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