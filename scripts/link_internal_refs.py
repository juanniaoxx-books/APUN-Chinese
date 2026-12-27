#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把正文里的章节、图、表、例引用变成站内链接。

在 build_site.py 与 split_sections.py 之后运行。脚本只处理正文知识性引用：

* 第 N 章 → 章首/整章页；
* 第 N.M 节 → 对应标题；
* 图/表/例编号 → 对应图、表、例题注；
* 不会处理 [12] 之类的参考文献编号，也不会添加参考文献、附录等正文外内容。

图表示例的数字编号在部分书中会按页/节重新开始，所以回退顺序为：
同页唯一 → 同章唯一 → 全书唯一；仍不唯一则不链接。
"""
from __future__ import annotations

import posixpath
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHAPTERS = DOCS / "chapters"

NUMBER = r"[0-9A-Za-z]+(?:\s*[-–—.]\s*[0-9A-Za-z]+)*"
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]+\{#([^}\s]+)\}[ \t]*$", re.M)
CHAPTER_HEADING_RE = re.compile(r"^#\s+第\s*(\d+)\s*章", re.M)
SECTION_HEADING_RE = re.compile(r"^([0-9]+(?:\.[0-9]+)+)(?:\s|$)")

CAPTION_PREFIX_RE = re.compile(r"^\s*(图|表|例)\s*(" + NUMBER + r")")
CAPTION_LINE_RE = re.compile(
    r"^\s*\*{1,2}\s*(?:图|表|例)\s*" + NUMBER
)
FIGURE_RE = re.compile(r"<figure\b[^>]*>.*?</figure>", re.S)
BOOK_CAPTION_RE = re.compile(
    r"(<p class=\"book-caption\"[^>]*>)(.*?)</p>", re.S
)

CHAPTER_REF_RE = re.compile(r"第\s*(\d+)\s*章")
SECTION_REF_RE = re.compile(r"第\s*([0-9]+(?:\.[0-9]+)+)\s*节")
FIGURE_REF_RE = re.compile(r"图\s*(" + NUMBER + r")")
TABLE_REF_RE = re.compile(r"表\s*(" + NUMBER + r")")
EXAMPLE_REF_RE = re.compile(r"例\s*(" + NUMBER + r")")

PROTECT_RE = re.compile(
    r"`+[^`\n]*`+|!?\[[^\]\n]*\]\([^)\n]*\)|<[^>]+>|\[\^[^\]]+\]"
)

KIND_PREFIX = {"图": "fig", "表": "tbl", "例": "ex"}


def normalize_number(raw: str) -> str:
    value = re.sub(r"\s*[-–—.]\s*", "-", raw.strip().lower())
    return re.sub(r"-{2,}", "-", value).strip("-")


def id_set(text: str) -> set[str]:
    return set(re.findall(r"\{#([^}\s]+)\}", text)) | set(
        re.findall(r'\bid="([^"]+)"', text)
    )


def plain_heading(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[`*_]", "", text)).strip()


def slug_suffix(base: str, used: set[str]) -> str:
    candidate = base
    n = 2
    while candidate in used:
        candidate = "%s-%d" % (base, n)
        n += 1
    used.add(candidate)
    return candidate


def chapter_of(path: Path) -> str:
    rel = path.relative_to(CHAPTERS)
    return path.stem if len(rel.parts) == 1 else rel.parts[0]


def fence_toggle(line: str, fence):
    stripped = line.lstrip()
    if stripped.startswith("```") or stripped.startswith("~~~"):
        marker = stripped[0]
        if fence is None:
            return marker
        if fence == marker:
            return None
    return fence


def add_id_to_tag(tag: str, anchor: str) -> str:
    if re.search(r'\bid="[^"]+"', tag):
        return tag
    return tag[:-1] + ' id="%s">' % anchor


def add_caption_anchors(path: Path, text: str):
    """给 HTML 图题/表题与 Markdown 题注补锚点，并返回目标列表。"""
    used = id_set(text)
    targets = {"图": [], "表": [], "例": []}

    def add_target(kind, number, anchor):
        targets[kind].append((normalize_number(number), path, anchor))

    # <figure> 的图题：把 id 挂在 figure 容器上。
    def figure_repl(match):
        block = match.group(0)
        caption = re.search(r"<figcaption\b[^>]*>(.*?)</figcaption>", block, re.S)
        if not caption:
            return block
        plain = re.sub(r"<[^>]+>", "", caption.group(1))
        found = CAPTION_PREFIX_RE.match(plain)
        if not found:
            return block
        kind, number = found.group(1), found.group(2)
        opening = re.match(r"<figure\b[^>]*>", block)
        if not opening:
            return block
        tag = opening.group(0)
        existing = re.search(r'\bid="([^"]+)"', tag)
        if existing:
            anchor = existing.group(1)
        else:
            anchor = slug_suffix("%s-%s" % (KIND_PREFIX[kind], normalize_number(number)), used)
            block = add_id_to_tag(tag, anchor) + block[opening.end():]
        add_target(kind, number, anchor)
        return block

    text = FIGURE_RE.sub(figure_repl, text)

    # <p class="book-caption">图/表/例...：把 id 挂在 p 标签上。
    def book_caption_repl(match):
        opening, body = match.group(1), match.group(2)
        plain = re.sub(r"<[^>]+>", "", body)
        found = CAPTION_PREFIX_RE.match(plain)
        if not found:
            return match.group(0)
        kind, number = found.group(1), found.group(2)
        existing = re.search(r'\bid="([^"]+)"', opening)
        if existing:
            anchor = existing.group(1)
        else:
            anchor = slug_suffix("%s-%s" % (KIND_PREFIX[kind], normalize_number(number)), used)
            opening = add_id_to_tag(opening, anchor)
        add_target(kind, number, anchor)
        return opening + body + "</p>"

    text = BOOK_CAPTION_RE.sub(book_caption_repl, text)

    # Markdown 题注：**图 1.1 …**、*表 3-1 …*、**例 2-1 …** 等。
    lines = text.splitlines(keepends=True)
    out = []
    for index, line in enumerate(lines):
        match = re.match(r"^(\s*)\*{1,2}\s*(图|表|例)\s*(" + NUMBER + r")", line)
        if match and not line.lstrip().startswith("#"):
            kind, number = match.group(2), match.group(3)
            previous = re.search(r'<a id="([^"]+)"></a>\s*$',
                                 lines[index - 1]) if index > 0 else None
            if previous:
                anchor = previous.group(1)
                out.append(line)
            else:
                anchor = slug_suffix(
                    "%s-%s" % (KIND_PREFIX[kind], normalize_number(number)), used
                )
                ending = line[len(line.rstrip("\r\n")):]
                out.append('<a id="%s"></a>%s%s' % (anchor, ending or "\n", line))
            add_target(kind, number, anchor)
        else:
            out.append(line)
    text = "".join(out)

    return text, targets


def add_heading_targets(text: str, path: Path):
    """返回 (章号→目标, 节号→目标) 两组候选。"""
    chapters = []
    sections = []
    for match in CHAPTER_HEADING_RE.finditer(text):
        # 只取 H1 里的章节名；该正则只匹配 ^#，不会匹配 ##。
        chapters.append((match.group(1), path))
    for match in HEADING_RE.finditer(text):
        title = plain_heading(match.group(2))
        found = SECTION_HEADING_RE.match(title)
        if found:
            sections.append((found.group(1), path, match.group(3)))
    return chapters, sections


def choose(candidates, source_path: Path):
    """同页 → 同章 → 全书唯一；仍不唯一就跳过，避免指错目标。"""
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    same_file = [item for item in candidates if item["path"] == source_path]
    if len(same_file) == 1:
        return same_file[0]
    chapter = chapter_of(source_path)
    same_chapter = [item for item in candidates if chapter_of(item["path"]) == chapter]
    if len(same_chapter) == 1:
        return same_chapter[0]
    return None


def relative_link(current: Path, target: Path, anchor: str = "") -> str:
    rel = posixpath.relpath(
        target.relative_to(DOCS).as_posix(),
        posixpath.dirname(current.relative_to(DOCS).as_posix()) or ".",
    )
    return rel + (("#" + anchor) if anchor else "")


def markdown_link(label: str, href: str) -> str:
    label = label.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    return "[%s](%s)" % (label, href)


def linkify_plain(text, path, chapters, sections, captions, stats):
    source_chapter = chapter_of(path)
    claims = []

    def add_claim(start, end, label, href):
        claims.append((start, end, label, href))

    def occupied(start, end):
        return any(start < c[1] and c[0] < end for c in claims)

    for match in CHAPTER_REF_RE.finditer(text):
        if occupied(match.start(), match.end()):
            continue
        target = chapters.get(match.group(1))
        if target:
            add_claim(match.start(), match.end(), match.group(0),
                      relative_link(path, target))
            stats["chapter"] += 1
        else:
            stats["skip_chapter"] += 1

    for match in SECTION_REF_RE.finditer(text):
        if occupied(match.start(), match.end()):
            continue
        candidates = sections.get(match.group(1), [])
        target = choose(candidates, path)
        if target:
            add_claim(match.start(), match.end(), match.group(0),
                      relative_link(path, target["path"], target["anchor"]))
            stats["section"] += 1
        else:
            stats["skip_section"] += 1

    for group, label, pattern in (
        ("图", "figure", FIGURE_REF_RE),
        ("表", "table", TABLE_REF_RE),
        ("例", "example", EXAMPLE_REF_RE),
    ):
        for match in pattern.finditer(text):
            if occupied(match.start(), match.end()):
                continue
            key = normalize_number(match.group(1))
            target = choose(captions[group].get(key, []), path)
            if target:
                add_claim(match.start(), match.end(), match.group(0),
                          relative_link(path, target["path"], target["anchor"]))
                stats[label] += 1
            else:
                stats["skip_" + label] += 1

    if not claims:
        return text
    claims.sort(key=lambda item: item[0])
    result = []
    cursor = 0
    for start, end, label, href in claims:
        if start < cursor:
            continue
        result.append(text[cursor:start])
        result.append(markdown_link(label, href))
        cursor = end
    result.append(text[cursor:])
    return "".join(result)


def linkify_line(line, path, chapters, sections, captions, stats):
    stripped = line.lstrip()
    if stripped.startswith(("#", "<")) or CAPTION_LINE_RE.match(line):
        return line
    out = []
    cursor = 0
    for match in PROTECT_RE.finditer(line):
        out.append(linkify_plain(line[cursor:match.start()], path,
                                 chapters, sections, captions, stats))
        out.append(match.group(0))
        cursor = match.end()
    out.append(linkify_plain(line[cursor:], path, chapters, sections, captions, stats))
    return "".join(out)


def rewrite_document(text, path, chapters, sections, captions, stats):
    lines = text.splitlines(keepends=True)
    out = []
    fence = None
    in_frontmatter = False
    for index, line in enumerate(lines):
        if index == 0 and line.strip() == "---":
            in_frontmatter = True
            out.append(line)
            continue
        if in_frontmatter:
            out.append(line)
            if line.strip() == "---":
                in_frontmatter = False
            continue
        fence = fence_toggle(line, fence)
        if fence is not None:
            out.append(line)
            continue
        out.append(linkify_line(line, path, chapters, sections, captions, stats))
    return "".join(out)


def link_internal_refs():
    files = sorted(CHAPTERS.rglob("*.md"))
    if not files:
        print("正文内链：没有章节 Markdown，跳过。")
        return

    texts = {}
    originals = {}
    caption_targets = {"图": [], "表": [], "例": []}
    for path in files:
        text = path.read_text(encoding="utf-8")
        originals[path] = text
        text, caps = add_caption_anchors(path, text)
        for kind in caption_targets:
            caption_targets[kind].extend(caps[kind])
        texts[path] = text

    chapter_lists = defaultdict(list)
    section_lists = defaultdict(list)
    for path in files:
        chapters, sections = add_heading_targets(texts[path], path)
        for number, target_path in chapters:
            chapter_lists[number].append(target_path)
        for number, target_path, anchor in sections:
            section_lists[number].append(
                {"path": target_path, "anchor": anchor}
            )

    # 章号通常全书唯一；有冲突的（例如两本书合订）整组放弃，不猜。
    chapter_map = {
        number: paths[0] for number, paths in chapter_lists.items() if len(paths) == 1
    }
    captions = {
        kind: defaultdict(list) for kind in caption_targets
    }
    for kind, items in caption_targets.items():
        for number, target_path, anchor in items:
            captions[kind][number].append(
                {"path": target_path, "anchor": anchor}
            )

    stats = defaultdict(int)
    changed = 0
    for path in files:
        before = texts[path]
        after = rewrite_document(before, path, chapter_map, section_lists, captions, stats)
        if after != originals[path]:
            path.write_text(after, encoding="utf-8")
            changed += 1

    print(
        "正文内链：第N章 %d，第X.Y节 %d，图 %d，表 %d，例 %d；改写 %d 个页面；"
        "未找到唯一目标：章 %d、节 %d、图 %d、表 %d、例 %d。"
        % (
            stats["chapter"], stats["section"], stats["figure"], stats["table"], stats["example"],
            changed, stats["skip_chapter"], stats["skip_section"], stats["skip_figure"],
            stats["skip_table"], stats["skip_example"],
        )
    )


if __name__ == "__main__":
    link_internal_refs()
