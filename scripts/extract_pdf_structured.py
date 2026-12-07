#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按版面结构抽取一章英文正文：段落、标题、代码块、图题、注记。

相对 extract_pdf.py 的改进：
- 用 PyMuPDF 的字体/坐标信息还原代码缩进（Courier 等宽，按 0.6em 列宽折算）；
- 按文本块还原段落（一个块即一段），合并断行与连字符；
- 把 8pt 缩进注记单独标出，图题单独成行；
- 图分两类：代码图（正文含 Courier 代码）与图片图（示意图/表格，需要裁图）。
输出 work/src/chNN.en.txt 与 work/src/chNN.figures.json。

用法：
    .venv/bin/python scripts/extract_pdf_structured.py --pdf APUN.pdf --chapter 7
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent

LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
    "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st",
}
WS_RE = re.compile(r"[ \t]+")

HEADER_Y = 70
FOOTER_Y = 640


def clean_text(s: str) -> str:
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    return s


def chapter_pages(doc, chapter_no: int):
    toc = doc.get_toc()
    starts = [(t, p) for lvl, t, p in toc if lvl == 1 and re.match(r"^Chapter\s+\d+\.?\s", t)]
    for i, (title, page) in enumerate(starts):
        m = re.match(r"^Chapter\s+(\d+)\.?\s+(.*)$", title)
        if m and int(m.group(1)) == chapter_no:
            end = starts[i + 1][1] - 1 if i + 1 < len(starts) else doc.page_count
            return page - 1, end, m.group(2).strip()
    raise SystemExit("未找到第 %d 章" % chapter_no)


def find_exercises(doc, start, end):
    """返回 Exercises 标题所在页（0 基）；没有则返回 end。"""
    for pno in range(start, end):
        for b in doc[pno].get_text("blocks"):
            t = clean_text(b[4]).strip()
            if t == "Exercises":
                return pno
    return end


def block_lines(block):
    out = []
    for ln in block.get("lines", []):
        spans = ln.get("spans", [])
        if spans:
            out.append(spans)
    return out


def _span_join(spans) -> str:
    """拼接同一行的 span：相邻 span 之间有明显水平间隙时补一个空格。"""
    out = []
    prev = None
    for s in spans:
        t = s["text"]
        if not t:
            continue
        if prev is not None:
            gap = s["bbox"][0] - prev["bbox"][2]
            if gap > 1.0 and not prev["text"].endswith((" ", "\u00a0")) and not t.startswith((" ", "\u00a0")):
                out.append(" ")
        out.append(t)
        prev = s
    return clean_text("".join(out))


def block_text(block) -> str:
    return "".join(_span_join(ln.get("spans", [])) for ln in block.get("lines", []))


def is_code(block) -> bool:
    text = block_text(block)
    if re.search(r"(^|\n)\s*\$\s", text):
        return True
    sizes = [s["size"] for ln in block.get("lines", []) for s in ln.get("spans", []) if s["text"].strip()]
    if sizes and max(sizes) >= 9.5 and re.match(r"^\s*(?:\d+\.|\u2022)\s*[A-Z(\u4e00-\u9fff]", text):
        return False
    total = courier = 0
    for ln in block.get("lines", []):
        for s in ln.get("spans", []):
            n = len(s["text"])
            total += n
            if "Courier" in s["font"]:
                courier += n
    return total > 0 and courier / total >= 0.5


def courier_counts(block):
    total = courier = 0
    for ln in block.get("lines", []):
        for s in ln.get("spans", []):
            n = len(s["text"])
            total += n
            if "Courier" in s["font"]:
                courier += n
    return courier, total


def block_min_x(block) -> float:
    xs = [s["origin"][0] for ln in block.get("lines", []) for s in ln.get("spans", []) if s["text"].strip()]
    return min(xs) if xs else 0.0


def code_text(block, base_x: float | None = None) -> str:
    """按 baseline 归行、按 x 坐标还原等宽缩进。"""
    spans = []
    for ln in block.get("lines", []):
        for s in ln.get("spans", []):
            if not s["text"].strip():
                continue
            spans.append(s)
    if not spans:
        return ""
    if base_x is None:
        base_x = min(s["origin"][0] for s in spans)
    rows = {}
    for s in spans:
        y = round(s["origin"][1], 1)
        key = None
        for k in rows:
            if abs(k - y) <= 1.2:
                key = k
                break
        if key is None:
            key = y
            rows[key] = []
        rows[key].append(s)

    lines = []
    for y in sorted(rows):
        row = sorted(rows[y], key=lambda s: s["origin"][0])
        parts, cursor = [], 0
        for s in row:
            size = s["size"] or 9
            cw = size * 0.6
            col = int(round((s["origin"][0] - base_x) / cw))
            if col > cursor:
                parts.append(" " * (col - cursor))
            elif col < cursor:
                parts.append(" ")
            parts.append(s["text"])
            cursor = int(round((s["bbox"][2] - base_x) / cw))
        line = "".join(parts).rstrip()
        lines.append(line)
    return "\n".join(lines)


def line_text(ln) -> str:
    spans = ln.get("spans", [])
    segs = []
    prev = None
    for s in spans:
        t = clean_text(s["text"])
        if prev is not None and t and not t[:1].isspace() and not prev["text"][-1:].isspace():
            if s["bbox"][0] - prev["bbox"][2] > 1.0:
                t = " " + t
        if t.strip() or t:
            prev = {"text": s["text"], "bbox": s["bbox"]}
        code = "Courier" in s["font"]
        if segs and segs[-1][0] == code:
            segs[-1] = (code, segs[-1][1] + t)
        else:
            segs.append((code, t))
    out = ""
    for code, t in segs:
        if code:
            stripped = t.strip()
            if stripped:
                lead = " " if t[:1].isspace() else ""
                trail = " " if t[-1:].isspace() else ""
                out += lead + chr(96) + stripped + chr(96) + trail
            else:
                out += t
        else:
            out += t
    return out


def prose_text(block) -> str:
    parts = []
    for ln in block.get("lines", []):
        parts.append(line_text(ln).strip())
    out = ""
    for row in parts:
        if not out:
            out = row
            continue
        if out.endswith("-") and row and row[0].islower():
            out = out[:-1] + row
        else:
            out = out + " " + row
    return WS_RE.sub(" ", out).strip()


def heading_of(block):
    """识别节标题、二级标题。返回 (level, text) 或 None。"""
    spans = [s for ln in block.get("lines", []) for s in ln.get("spans", []) if s["text"].strip()]
    if not spans:
        return None
    fonts = {s["font"] for s in spans}
    sizes = [round(s["size"], 1) for s in spans]
    if not all("Helvetica-Bold" in f or "Courier-Bold" in f or "Palatino-Bold" in f for f in fonts):
        return None
    if max(sizes) > 18:
        return None
    text = WS_RE.sub(" ", block_text(block).replace("\n", " ")).strip()
    if not text:
        return None
    m = re.match(r"^(\d+(?:\.\d+)+)\s*(.*)$", text)
    if m and min(sizes) >= 11:
        level = 2 if m.group(1).count(".") == 1 else 3
        return level, (m.group(1) + " " + m.group(2)).strip()
    if 9.5 <= max(sizes) <= 11.5:
        return 3, text
    return None


def figure_caption(block):
    spans = [s for ln in block.get("lines", []) for s in ln.get("spans", []) if s["text"].strip()]
    if not spans:
        return None
    if max(round(s["size"], 1) for s in spans) > 8.6:
        return None
    text = WS_RE.sub(" ", block_text(block).replace("\n", " ")).strip()
    text = re.sub(r"^(Figure\s+\d+\.\d+)(?=[A-Za-z])", r"\1 ", text)
    m = re.match(r"^Figure\s+(\d+\.\d+)\s+(.*)$", text)
    if not m:
        return None
    tail = m.group(2).strip()
    if re.match(r"^(shows|summarizes|lists|describes|illustrates|presents|depicts|indicates|contains|gives|provides)\b", tail, re.I):
        return None
    if len(tail) > 170:
        return None
    return m.group(1), tail


def note_text(block) -> str:
    return prose_text(block)


def looks_like_code(text: str) -> bool:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return False
    score = 0
    for s in lines:
        if s.startswith("#") or s.endswith(("{", "}", ";")) or ";" in s:
            score += 1
    return score / len(lines) >= 0.25


def is_body_para(block) -> bool:
    sizes = [round(s["size"], 1) for ln in block.get("lines", []) for s in ln.get("spans", [])]
    if not sizes or max(sizes) < 9.5:
        return False
    text = block_text(block).strip()
    if re.match(r"^([a-z]|\d+)\.\s|^•", text):
        return True
    return block["bbox"][0] <= 95 and (block["bbox"][2] - block["bbox"][0]) >= 110


def extract(pdf: Path, chapter_no: int, out_dir: Path):
    doc = pymupdf.open(str(pdf))
    start, end, title = chapter_pages(doc, chapter_no)
    ex_page = find_exercises(doc, start, end)
    stop_page = min(end, ex_page + 1)

    lines = []
    figures = []
    zone = []          # 图区缓冲：(kind, text, courier_chars, total_chars)
    last_page = None
    stopped = False
    para_state = {"idx": None, "x0": 0.0}

    def reset_para():
        para_state["idx"] = None

    def emit_para(para, x0):
        idx = para_state["idx"]
        if idx is not None and idx < len(lines):
            prev = lines[idx].rstrip()
            if (prev and prev[-1] not in ".!?:;”’\""
                    and (para[:1].islower() or para[:1] in ",;()]}" + chr(96))
                    and x0 >= para_state["x0"] - 4):
                if prev.endswith("-"):
                    lines[idx] = prev[:-1] + para + "\n\n"
                else:
                    lines[idx] = prev + " " + para + "\n\n"
                return
        lines.append(para + "\n\n")
        para_state["idx"] = len(lines) - 1
        para_state["x0"] = x0

    def fence(text):
        lang = "text" if re.search(r"^\s*\$\s", text, re.M) else "c"
        return "".join(["\n" + chr(96) * 3 + lang + "\n", text, "\n" + chr(96) * 3, "\n\n"])

    def flush_zone():
        nonlocal zone
        i = 0
        while i < len(zone):
            if zone[i][0] == "note":
                notes = []
                while i < len(zone) and zone[i][0] == "note":
                    notes.append(zone[i][1])
                    i += 1
                body = "\n\n".join(notes).strip()
                if body:
                    lines.append("\n[NOTE]\n" + body + "\n\n")
                reset_para()
            elif zone[i][0] == "text":
                while i < len(zone) and zone[i][0] == "text":
                    emit_para(zone[i][1], zone[i][2])
                    i += 1
            else:
                blocks = []
                while i < len(zone) and zone[i][0] == "code":
                    blocks.append(zone[i][1])
                    i += 1
                if blocks:
                    base = min(block_min_x(b) for b in blocks)
                    body = "\n".join(code_text(b, base) for b in blocks).rstrip("\n")
                    if body.strip():
                        lines.append(fence(body))
        zone = []
        reset_para()

    for pno in range(start, stop_page):
        page = doc[pno]
        if last_page is not None:
            lines.append("\n<!-- p%d -->\n\n" % (pno + 1))
        last_page = pno
        items = []
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            text = block_text(b).strip()
            if not text or re.match(r"^ptg\d+", text):
                continue
            y0, y1 = b["bbox"][1], b["bbox"][3]
            if y1 <= HEADER_Y or y0 >= FOOTER_Y:
                continue
            maxsize = max((s["size"] for ln in b.get("lines", []) for s in ln.get("spans", [])), default=0)
            if maxsize > 18:
                continue
            items.append(b)
        items.sort(key=lambda b: (round(b["bbox"][1] / 4), b["bbox"][0]))

        for b in items:
            text = WS_RE.sub(" ", block_text(b).replace("\n", " ")).strip()
            if text == "Exercises":
                flush_zone()
                stopped = True
                break

            cap = figure_caption(b)
            if cap:
                no, caption = cap
                code_blocks = [x[1] for x in zone if x[0] == "code"]
                if code_blocks:
                    base = min(block_min_x(b) for b in code_blocks)
                    code_txt = "\n".join(code_text(b, base) for b in code_blocks)
                else:
                    code_txt = ""
                courier = sum(e[3] for e in zone)
                total = sum(e[4] for e in zone)
                ratio = courier / total if total else 0
                kind = "code" if ratio >= 0.7 and looks_like_code(code_txt) else "image"
                if kind == "code":
                    flush_zone()
                    lines.append("*Figure %s %s*\n\n" % (no, caption))
                else:
                    kept = []
                    for e in zone:
                        if e[0] == "code":
                            if looks_like_code(code_text(e[1])):
                                kept.append(e)
                            continue
                        txt = e[1]
                        if e[0] == "note":
                            # 图前 8pt 块：只有以句末标点收尾的长段才是原书注记，其余是图内标签/表格
                            t = txt.rstrip()
                            if len(txt) > 100 and t.endswith((".", ":", "?", "!", "\u201d")):
                                kept.append(e)
                            continue
                        # 图前的正文：编号列表项整条保留；长句也要保留（原书常在图前放一句引导语）
                        if re.match(r"^\s*\d+\.\s+[A-Z]", txt) or re.match(r"^\s*\u2022\s", txt):
                            kept.append(e)
                        elif len(txt) > 80 and txt.rstrip().endswith((".", "!", "?")):
                            kept.append(e)
                    zone = kept
                    flush_zone()
                    lines.append("![图 %s](images/ch%02d/fig-%s-%s.png)\n\n" % (no, chapter_no, chapter_no, no.split(".")[1]))
                    lines.append("*Figure %s %s*\n\n" % (no, caption))
                figures.append({"no": no, "caption": caption, "page": pno + 1, "kind": kind})
                reset_para()
                continue

            h = heading_of(b)
            if h:
                flush_zone()
                level, htext = h
                lines.append("%s %s\n\n" % ("#" * level, htext))
                continue

            courier, total = courier_counts(b)
            if is_code(b):
                zone.append(("code", b, b["bbox"][0], courier, total, maxsize))
                continue

            sizes = [round(s["size"], 1) for ln in b.get("lines", []) for s in ln.get("spans", [])]
            if sizes and max(sizes) <= 8.6:
                zone.append(("note", note_text(b), b["bbox"][0], courier, total, maxsize))
                continue

            para = prose_text(b)
            if not para:
                continue
            if is_body_para(b):
                flush_zone()
                if "\u2022" in para:
                    for seg in re.split(r"(?=\u2022)", para):
                        seg = seg.strip()
                        if not seg:
                            continue
                        if seg.startswith("\u2022"):
                            emit_para("\u2022 " + seg[1:].strip(), b["bbox"][0])
                        else:
                            emit_para(seg, b["bbox"][0])
                elif re.match(r"^\d{1,2}\.\s", para) and re.search(r"\s\d{1,2}\.\s", para):
                    for seg in re.split(r"(?=\s\d{1,2}\.\s)", para):
                        seg = seg.strip()
                        if seg:
                            emit_para(seg, b["bbox"][0])
                else:
                    emit_para(para, b["bbox"][0])
            else:
                zone.append(("text", para, b["bbox"][0], courier, total, maxsize))

        if stopped:
            break

    flush_zone()
    body = "".join(lines)
    body = re.sub(r"\n{3,}", "\n\n", body).strip() + "\n"
    header = "# %s (Chapter %d)\n\nSource: p%d-p%d\n\n" % (title, chapter_no, start + 1, ex_page)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ("ch%02d.en.txt" % chapter_no)).write_text(header + body, encoding="utf-8")
    (out_dir / ("ch%02d.figures.json" % chapter_no)).write_text(
        json.dumps(figures, ensure_ascii=False, indent=1), encoding="utf-8")
    print("章节 %s  p%d-p%d  图 %d 张（图片 %d）" % (
        title, start + 1, stop_page, len(figures), sum(1 for f in figures if f["kind"] == "image")))
    for f in figures:
        print("  %-5s p%-4d %-5s %s" % (f["no"], f["page"], f["kind"], f["caption"][:70]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--chapter", type=int, required=True)
    ap.add_argument("--out", default=str(ROOT / "work" / "src"))
    args = ap.parse_args()
    return extract(Path(args.pdf), args.chapter, Path(args.out))


if __name__ == "__main__":
    raise SystemExit(main())