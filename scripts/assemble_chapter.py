#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合并某章的译文分片：脚注全局编号、译者注重排、分片断句拼接。

约定（均可按需调整）：
    work/drafts/chNN.partA.md …        译文分片（从 ## N.x 起笔）
    work/chNN_abstract.md              本章导读正文（不含 !!! abstract 行）
    work/chNN_intro.md                 章首总述段
输出：cN.md（不含术语表，术语统一放 data/glossary.tsv）

用法：
    python scripts/assemble_chapter.py --chapter 5 --parts A,B,C
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
SENT_END = "。！？；：…）】”」』\"'"
BLOCK_START = ("#", "-", "*", ">", "|", "!", chr(96), "~",
               "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.")


def renumber_footnotes(text, start):
    defs = re.findall(r"^\[\^([^\]]+)\]:", text, flags=re.M)
    mapping, n = {}, start
    for label in defs:
        if label not in mapping:
            mapping[label] = n
            n += 1
    return re.sub(r"\[\^([^\]]+)\]", lambda m: "[^%s]" % mapping.get(m.group(1), m.group(1)), text), n


def extract_footnotes(text):
    lines = text.splitlines()
    out, defs, i = [], [], 0
    while i < len(lines):
        if re.match(r"^\[\^[^\]]+\]:", lines[i]):
            block = [lines[i]]
            i += 1
            while i < len(lines) and lines[i].strip() and re.match(r"^(\s{2,}|\t)", lines[i]):
                block.append(lines[i])
                i += 1
            defs.append("\n".join(block))
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out).strip(), defs


def join_pieces(pieces):
    text = pieces[0].rstrip()
    for nxt in pieces[1:]:
        nxt = nxt.lstrip()
        last = text.splitlines()[-1].strip() if text.strip() else ""
        if last and last[-1] not in SENT_END and not nxt.startswith(BLOCK_START):
            sep = " " if re.match(r"[A-Za-z0-9\)\]\x60]", last[-1]) else ""
            text = text + sep + nxt
        else:
            text = text + "\n\n" + nxt
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--parts", default="A,B,C")
    ap.add_argument("--title", default="")
    ap.add_argument("--en-title", default="")
    args = ap.parse_args()

    book = yaml.safe_load((ROOT / "book.yml").read_text(encoding="utf-8"))
    meta = next(c for c in book["chapters"] if c["num"] == args.chapter)
    title = args.title or meta["zh"]
    en_title = args.en_title or meta["en"]
    edition = book["book"].get("edition") or ""

    pieces, footnotes, foot = [], [], 1
    for key in [p.strip() for p in args.parts.split(",") if p.strip()]:
        p = WORK / "drafts" / ("ch%02d.part%s.md" % (args.chapter, key))
        if not p.exists():
            raise SystemExit("缺少分片：" + str(p))
        text = p.read_text(encoding="utf-8").strip()
        text, foot = renumber_footnotes(text, foot)
        text, defs = extract_footnotes(text)
        footnotes.extend(defs)
        pieces.append(text)

    body = join_pieces(pieces)
    body = re.sub(r"^#\s+第\s*\d+\s*章.*\n", "", body, flags=re.M)
    body = re.sub(r"^!!! abstract.*(?:\n(?:[ \t]{4,}.*|[ \t]*)\n)+", "", body, flags=re.M)
    body = re.sub(r"^## 术语表[\s\S]*$", "", body, flags=re.M)
    body = re.sub(r"^[ \t]*•[ \t]+", "- ", body, flags=re.M)
    body = re.sub(r"^[ \t]*•[ \t]+", "- ", body, flags=re.M)
    body = re.sub(r"<!--\s*p\d+\s*-->\s*", "", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()

    seen_terms = set()

    def dedupe_terms(m):
        key = m.group(2).strip().lower()
        if key in seen_terms:
            return m.group(1)
        seen_terms.add(key)
        return m.group(0)

    body = re.sub(r"\*\*([^*\n]+?)\*\*（([^）]+)）", dedupe_terms, body)

    counter = [0]

    def renum(m):
        counter[0] += 1
        return '!!! note "注 %d.%d　' % (args.chapter, counter[0])

    body = re.sub(r'!!! note "注 \d+\.\d+　', renum, body)

    abstract_path = WORK / ("ch%d_abstract.md" % args.chapter)
    intro_path = WORK / ("ch%d_intro.md" % args.chapter)
    abstract = abstract_path.read_text(encoding="utf-8").strip() if abstract_path.exists() else ""
    intro = intro_path.read_text(encoding="utf-8").strip() if intro_path.exists() else ""

    abstract_block = ""
    if abstract:
        abstract_block = "!!! abstract \"本章导读\"\n" + "\n".join(
            ("    " + line) if line.strip() else "" for line in abstract.splitlines()
        ) + "\n\n"

    text = (
        "# 第%d章 %s\n\n" % (args.chapter, title)
        + "> 原书章节：第 %d 章 %s（原书%s）\n" % (args.chapter, en_title, edition)
        + "> 术语约定：专业术语首次出现时以「中文（English）」标注，其后按附录术语表统一；C 代码、命令、变量名、系统名保留原文。\n\n"
        + abstract_block
        + (intro + "\n\n" if intro else "")
        + body
        + "\n\n"
        + "\n\n".join(footnotes)
        + "\n"
    )

    out = ROOT / ("c%d.md" % args.chapter)
    out.write_text(text, encoding="utf-8")
    figs = re.findall(r"!\[[^\]]*\]\((images/ch%02d/[^)\s]+)\)" % args.chapter, text)
    missing = [f for f in figs if not (ROOT / f).exists()]
    print("写入", out, len(text), "字符；脚注", len(footnotes), "图", len(figs), "缺失", missing)


if __name__ == "__main__":
    main()