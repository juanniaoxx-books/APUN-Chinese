#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从原书 PDF 抽取某一章的英文正文（含页码标记）与插图清单。

用法：
    python scripts/extract_pdf.py --chapter 5 --pdf "/path/to/book.pdf"
    python scripts/extract_pdf.py --list

输出（默认写到 work/src/chNN/）：
    chNN.en.txt        正文（按页标记）
    chNN.figures.json  插图/表格题注清单：编号、题注、页码
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PDF = os.environ.get("BOOK_PDF", "")

LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
    "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st", "\u2019": "'",
    "\u201c": '"', "\u201d": '"', "\u2018": "'",
}

HEADER_RE = re.compile(
    r"^(\d+\s+)?(Chapter\s+\d+\s+.+|PART\s+[A-Z]+\s+.*|Preface|[A-Z][A-Za-z ]{2,40})\s*$"
)


def load_reader(pdf: Path):
    sys.path.insert(0, os.environ.get("PDF_LIBS", "/tmp/pdflibs"))
    from pypdf import PdfReader

    return PdfReader(str(pdf))


def outline_entries(reader):
    def walk(items, depth=0, out=None):
        if out is None:
            out = []
        for it in items:
            if isinstance(it, list):
                walk(it, depth + 1, out)
            else:
                try:
                    page = reader.get_destination_page_number(it)
                except Exception:
                    page = None
                out.append({"title": it.title, "page": page, "depth": depth})
        return out

    return walk(reader.outline)


def chapter_map(reader):
    entries = outline_entries(reader)
    chapters = []
    current = None
    for e in entries:
        if e["depth"] == 1 and re.match(r"^Chapter\s+\d+\s", e["title"] or ""):
            current = {"title": e["title"], "start": e["page"], "sections": [], "end": None}
            chapters.append(current)
        elif e["depth"] == 2 and current is not None:
            current["sections"].append({"title": e["title"], "page": e["page"]})
    for i, c in enumerate(chapters):
        nxt = chapters[i + 1]["start"] if i + 1 < len(chapters) else len(reader.pages)
        body_end = nxt
        for s in c["sections"]:
            if s["title"] in ("Exercises", "Further Reading", "Bibliographical Notes"):
                body_end = s["page"]
                break
        c["end"] = body_end
    return chapters


def clean_page(text, page_no):
    lines = text.splitlines()
    lines = [l.rstrip() for l in lines]

    # 去掉页眉：左页 "184 Chapter 5 Advanced SQL"，右页 "5.1 Accessing SQL ... 185"
    while lines and not lines[0].strip():
        lines.pop(0)
    dropped = 0
    while lines and dropped < 3:
        head = lines[0].strip()
        is_left = re.match(r"^\d+\s+Chapter\s+\d+", head) or re.match(r"^Chapter\s+\d+\s", head)
        is_right = re.match(r"^\d+\.\d+(\.\d+)*\s+[A-Za-z].*\s+\d{1,4}$", head) and len(head) < 90
        is_part = re.match(r"^PART\s+[A-Z]+\s+[A-Z ]+$", head)
        if is_left or is_right or is_part:
            lines.pop(0)
            dropped += 1
            continue
        break

    # 去掉页脚页码
    while lines and (not lines[-1].strip() or re.match(r"^\d{1,4}$", lines[-1].strip())):
        lines.pop()

    text = "\n".join(lines)
    for k, v in LIGATURES.items():
        text = text.replace(k, v)

    # 连字符断行合并
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return text.strip()


def extract(pdf: Path, chapter_no: int, out_dir: Path):
    reader = load_reader(pdf)
    chapters = chapter_map(reader)
    matches = [c for c in chapters if re.match(r"^Chapter\s+%d\s" % chapter_no, c["title"] or "")]
    if not matches:
        print("未找到第 %d 章；可用章节：" % chapter_no)
        for c in chapters:
            print("  ", c["title"], "p%s-%s" % (c["start"] + 1, c["end"]))
        return 1
    ch = matches[0]

    out_dir.mkdir(parents=True, exist_ok=True)
    chunks = []
    figures = []
    for page_no in range(ch["start"], ch["end"]):
        raw = reader.pages[page_no].extract_text() or ""
        cleaned = clean_page(raw, page_no + 1)
        chunks.append("\n<!-- p%d -->\n\n%s\n" % (page_no + 1, cleaned))
        for m in re.finditer(r"^Figure\s+%d\.(\d+)\s*(?::|\.)?\s*(.+?)$" % chapter_no, cleaned, re.M):
            figures.append({"no": "%d.%s" % (chapter_no, m.group(1)), "caption": m.group(2).strip(), "page": page_no + 1})

    title = ch["title"].replace("Chapter %d " % chapter_no, "")
    body = (
        "# %s (Chapter %d)\n\n"
        "Source: p%d-p%d\n\n%s"
        % (title, chapter_no, ch["start"] + 1, ch["end"], "\n".join(chunks))
    )
    (out_dir / ("ch%02d.en.txt" % chapter_no)).write_text(body, encoding="utf-8")
    (out_dir / ("ch%02d.figures.json" % chapter_no)).write_text(
        json.dumps(figures, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print("章节：%s  p%d-p%d" % (ch["title"], ch["start"] + 1, ch["end"]))
    print("正文：%s（%d 页，%d 字符）" % (out_dir / ("ch%02d.en.txt" % chapter_no), ch["end"] - ch["start"], len(body)))
    print("图题：%d 条" % len(figures))
    for f in figures:
        print("   图 %-5s p%-4s %s" % (f["no"], f["page"], f["caption"][:60]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=DEFAULT_PDF, help="原书 PDF 路径")
    ap.add_argument("--chapter", type=int, help="章号")
    ap.add_argument("--out", default=str(ROOT / "work" / "src"), help="输出目录")
    ap.add_argument("--list", action="store_true", help="列出章节")
    args = ap.parse_args()

    if not args.pdf:
        print("请用 --pdf 指定 PDF，或设置环境变量 BOOK_PDF")
        return 2
    pdf = Path(args.pdf)
    if not pdf.exists():
        print("找不到 PDF：", pdf)
        return 2
    reader = load_reader(pdf)
    if args.list:
        for c in chapter_map(reader):
            print("%-50s p%s-p%s" % (c["title"], c["start"] + 1, c["end"]))
        return 0
    if not args.chapter:
        print("请用 --chapter 指定章号")
        return 2
    return extract(pdf, args.chapter, Path(args.out))


if __name__ == "__main__":
    raise SystemExit(main())
