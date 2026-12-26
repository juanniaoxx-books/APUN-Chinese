#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只把“阅读时间较长”的章节按 H2 小节拆成独立页面。

在 build_site.py 生成完整的 docs/chapters/*.md 后运行。短章保持整章页面；
阅读时间（章首的“阅读约 N 分钟”）达到阈值的章节才生成：

    docs/chapters/ch04/index.md       章首/导读与分节目录
    docs/chapters/ch04/<小节锚点>.md  各小节页

同时把导航里的整章条目换成章首 + 小节条目，改写目录页的旧链接，
并在章首页写入旧锚点映射，供 chapter-redirect.js 兼容旧网址。
脚本只使用 Python 标准库，属于幂等的构建后处理。
"""
from __future__ import annotations

import html
import json
import posixpath
import re
import shutil
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHAPTERS = DOCS / "chapters"
CONFIG = ROOT / "mkdocs.yml"

# 与《离散数学》保持一致：以章首元数据里的阅读时间作为“长章节”标准。
READING_RE = re.compile(r"阅读约\s*(\d+)\s*分钟")
MIN_READING_MINUTES = 60

H2_ID_RE = re.compile(r"^##\s+(.*?)\s+\{#([^}\s]+)\}\s*$")
HEADING_ID_RE = re.compile(r"^#{1,6}\s+.*\{#([^}]+)\}\s*$")
HEADING_RE = re.compile(r"^#{1,6}[ \t]+")
TABLE_RE = re.compile(r"^[ \t]*\|?[\s:|-]*-{3,}[\s:|-]*$")
NAV_FLAT_RE = re.compile(
    r"^(?P<indent>[ \t]*)-(?P<sp>[ \t]+)(?P<title>.+?):[ \t]*"
    r"chapters/(?P<slug>[^/\n]+)\.md[ \t]*$"
)
HTML_ATTR_RE = re.compile(
    r"(?P<prefix>\b(?:src|href)[ \t]*=[ \t]*)(?P<quote>[\"'])(?P<url>.*?)(?P=quote)"
)
MD_LINK_RE = re.compile(r"(?<!!)\[(?:[^\]\n]|\\.)*\]\(([^)\n]+)\)")
MD_IMAGE_RE = re.compile(r"!\[(?:[^\]\n]|\\.)*\]\(([^)\n]+)\)")
INLINE_CODE_RE = re.compile(r"`+[^`\n]*`+")

# 章末、不属于原书编号小节的 H2。它们仍在章首保留原文顺序，但样式上归到章末链接。
BACKMATTER = {
    "小结",
    "本章小结",
    "章注记",
    "章末注记",
    "文献注记",
    "参考文献",
    "原书脚注",
    "习题",
    "问题",
}


def cjk_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def fmt_words(count: int) -> str:
    return "约 %.1f 万字" % (count / 10000) if count >= 10000 else "约 %d 字" % count


def heading_plain(text: str) -> str:
    """供浏览器标题、导航、翻页和卡片显示的纯文本。"""
    text = re.sub(r"\$(.+?)\$", r"\1", text).replace("\\", "")
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def split_chapter(md: str):
    """按围栏代码之外的 H2 切开。H2 必须带显式 id。"""
    lines = md.splitlines()
    starts = []
    in_fence = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if not in_fence and line.startswith("## "):
            starts.append(index)
    if len(starts) < 2:
        raise ValueError("长章节没有至少两个 H2 小节，不能按小节拆分")
    parts = []
    for number, start in enumerate(starts):
        end = starts[number + 1] if number + 1 < len(starts) else len(lines)
        match = H2_ID_RE.match(lines[start])
        if not match:
            raise ValueError("小节标题缺少显式锚点：%s" % lines[start][:120])
        parts.append((match.group(1).strip(), match.group(2), "\n".join(lines[start:end]).strip()))
    return "\n".join(lines[: starts[0]]).strip(), parts


def promote_headings(md: str) -> str:
    """独立小节页把原来的 H2 提升为 H1，其余标题同步上提一级。"""
    out = []
    in_fence = False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence and HEADING_RE.match(line):
            line = line[1:]
        out.append(line)
    return "\n".join(out)


def heading_anchors(md: str):
    out = []
    in_fence = False
    for line in md.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_ID_RE.match(line)
        if match:
            out.append(match.group(1))
    return out


FOOTNOTE_DEF_RE = re.compile(r"^ {0,3}\[\^([^\]\n]+)\]:")
FOOTNOTE_REF_RE = re.compile(r"(?<!\\)\[\^([^\]\n]+)\]")


def _footnote_defs(text: str):
    """拆出脚注定义并返回 (去掉定义的正文, [(标签, 定义块)])。

    整章拆页后，脚注引用与定义不一定还在同一页；这里先把定义收起来，
    再按引用关系重新分配，避免 MkDocs 只显示“没有引用的脚注”或直接丢失注解。
    """
    lines = text.splitlines()
    defs = []
    keep = [True] * len(lines)
    fence = None
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if fence is None:
                fence = stripped[0]
            elif fence == stripped[0]:
                fence = None
            index += 1
            continue
        if fence is None:
            match = FOOTNOTE_DEF_RE.match(line)
            if match:
                start = index
                end = index + 1
                while end < len(lines):
                    current = lines[end]
                    if FOOTNOTE_DEF_RE.match(current):
                        break
                    if not current.strip():
                        look = end + 1
                        while look < len(lines) and not lines[look].strip():
                            look += 1
                        if look < len(lines) and re.match(r"^(?: {4}|\t)", lines[look]):
                            end = look
                            continue
                        break
                    if re.match(r"^(?: {4}|\t)", current):
                        end += 1
                        continue
                    break
                defs.append((match.group(1).strip(), "\n".join(lines[start:end]).rstrip()))
                for clear in range(start, end):
                    keep[clear] = False
                index = end
                continue
        index += 1
    if not defs:
        return text, []
    cleaned = "\n".join(line for keep_line, line in zip(keep, lines) if keep_line)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, defs


def _footnote_refs(text: str):
    """按首次出现顺序返回正文里的脚注引用标签（跳过代码与行内代码）。"""
    refs = []
    seen = set()
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if fence is None:
                fence = stripped[0]
            elif fence == stripped[0]:
                fence = None
            continue
        if fence is not None:
            continue
        visible = INLINE_CODE_RE.sub("", line)
        for match in FOOTNOTE_REF_RE.finditer(visible):
            label = match.group(1).strip()
            if label and label not in seen:
                seen.add(label)
                refs.append(label)
    return refs


def redistribute_footnotes(intro: str, pages):
    """让每张拆分页只带自己引用的脚注定义。

    返回 (章首正文, 章首脚注块)；小节页的脚注直接追加到 page["raw"]。
    没有对应引用的孤立定义留在它原来的页面，避免无提示丢内容。
    """
    intro_clean, intro_defs = _footnote_defs(intro)
    definitions = {}
    definition_order = []
    origin = {}
    for label, block in intro_defs:
        if label not in definitions:
            definitions[label] = block
            definition_order.append(label)
            origin[label] = 0

    page_defs = []
    for page_index, page in enumerate(pages, 1):
        cleaned, defs = _footnote_defs(page["raw"])
        page["raw"] = cleaned
        page_defs.append(defs)
        for label, block in defs:
            if label not in definitions:
                definitions[label] = block
                definition_order.append(label)
                origin[label] = page_index

    if not definitions:
        return intro, ""

    refs_by_scope = [set(_footnote_refs(intro_clean))]
    refs_by_scope.extend(set(_footnote_refs(page["raw"])) for page in pages)
    selected = {scope: [] for scope in range(len(pages) + 1)}
    for label in definition_order:
        scopes = [scope for scope, refs in enumerate(refs_by_scope) if label in refs]
        if not scopes:
            scopes = [origin[label]]
        for scope in scopes:
            selected[scope].append(label)

    order = {label: i for i, label in enumerate(definition_order)}
    intro_notes = []
    for label in sorted(selected[0], key=order.get):
        intro_notes.append(definitions[label])
    for page_index, page in enumerate(pages, 1):
        labels = sorted(selected[page_index], key=order.get)
        if not labels:
            continue
        page["raw"] = page["raw"].rstrip() + "\n\n" + "\n\n".join(definitions[label] for label in labels)
    return intro_clean, "\n\n".join(intro_notes)


def h1_info(intro: str):
    """返回 (原 H1 的纯文本, 章节标签, 章节名)。"""
    for line in intro.splitlines():
        if line.startswith("# "):
            match = re.match(r"^#\s+(.*?)\s+\{#[^}]+\}\s*$", line)
            raw = match.group(1).strip() if match else line[2:].strip()
            title = heading_plain(raw)
            parts = re.match(r"^(第\s*[0-9]+\s*章|附录\s*[A-Za-z0-9]+)[\s\u3000]+(.*)$", title)
            if parts:
                return title, parts.group(1), parts.group(2)
            return title, title, ""
    raise ValueError("章首没有 H1 标题")


def page_meta(counts) -> str:
    parts = [fmt_words(counts["cjk"]), "阅读约 %d 分钟" % max(1, round(counts["cjk"] / 430))]
    if counts["figures"]:
        parts.append("图 %d" % counts["figures"])
    if counts["tables"]:
        parts.append("表 %d" % counts["tables"])
    return '<div class="chap-meta section-meta">%s</div>' % "".join("<span>%s</span>" % p for p in parts)


def page_counts(raw: str):
    return {
        "cjk": cjk_count(raw),
        "figures": raw.count('<img class="zoomable"'),
        "tables": sum(1 for line in raw.splitlines() if "|" in line and TABLE_RE.match(line)),
    }


def is_backmatter(title: str) -> bool:
    return heading_plain(title) in BACKMATTER or heading_plain(title).startswith("习题 ")


def chapter_part_cards(info) -> str:
    """章首页的阅读卡片。编号节使用离散式的编号正文卡片，章末资料集中列在末尾。"""
    raw_titles = [heading_plain(page["title"]) for page in info["pages"]]
    # 只有全部章末资料都在末尾时才把它们从正文卡片里拿出来，避免打乱原书顺序。
    first_back = next((i for i, title in enumerate(raw_titles) if is_backmatter(title)), len(raw_titles))
    if any(not is_backmatter(title) for title in raw_titles[first_back:]):
        first_back = len(raw_titles)

    rows = [
        '<div class="chapter-map-note">本章篇幅较长，正文已按小节分页，当前页只加载本章开头内容。'
        "可按原书顺序阅读，也可直接跳到需要的小节。</div>",
        '<nav class="chapter-parts" aria-label="本章分节阅读">',
    ]
    ends = []
    for index, page in enumerate(info["pages"]):
        title = raw_titles[index]
        slug = page["slug"]
        if index >= first_back:
            ends.append(
                '<a class="chapter-part-end" href="%s/">%s <span aria-hidden="true">→</span></a>'
                % (slug, html.escape(title))
            )
            continue
        numbered = re.match(r"^([A-Za-z0-9]+\.\d+)[\s\u3000]+(.*)$", title)
        if numbered:
            rows.append('<div class="chapter-part-pair">')
            rows.append(
                '<a class="chapter-part-main" href="%s/">'
                '<span class="part-no">%s</span><span class="part-title">%s</span>'
                '<span class="part-kind">正文</span></a>'
                % (slug, html.escape(numbered.group(1)), html.escape(numbered.group(2)))
            )
            rows.append("</div>")
        else:
            # DDIA 等书的正文小节没有编号；仍给出独立的主卡片，但不能把标题硬拆成编号。
            rows.append(
                '<div class="chapter-part-pair"><a class="chapter-part-main" href="%s/">'
                '<span class="part-title">%s</span><span class="part-kind">正文</span></a></div>'
                % (slug, html.escape(title))
            )
    rows.append("</nav>")
    if ends:
        rows.append('<div class="chapter-end-links" aria-label="章末内容">')
        rows.extend(ends)
        rows.append("</div>")
    return "\n".join(rows)


def md_url_dir(source_path: str) -> str:
    """Markdown 源文件对应的渲染后目录（相对站点根，默认 directory_urls）。"""
    path = source_path.rsplit("/", 1)[0] if "/" in source_path else ""
    stem = source_path.rsplit("/", 1)[-1]
    if stem == "index.md":
        return (path + "/") if path else ""
    page_path = source_path[:-3] if source_path.endswith(".md") else source_path
    return page_path + "/"


def _anchor_page(split, fragment: str):
    """旧章节锚点 → (小节 slug, 是否可以在链接里省掉锚点)。"""
    if not fragment:
        return None
    anchor = unquote(fragment)
    target = split["anchors"].get(anchor)
    if not target:
        return None
    return target["page"].rstrip("/"), anchor, target["anchor"]


def _relative_url(target_as_site_path: str, from_url_dir: str, suffix: str = "") -> str:
    target = target_as_site_path.rstrip("/")
    base = from_url_dir.rstrip("/")
    rel = posixpath.relpath(target or ".", base or ".")
    if target_as_site_path.endswith("/"):
        rel = rel.rstrip("/") + "/"
    return rel + suffix


def rewrite_url(url: str, old_source_path: str, new_source_path: str, splits):
    """改写“URL 语义”的地址：原始 HTML 的 href/src、或链接里的目标目录。

    MkDocs 不会改原始 HTML 的相对路径，所以这里按最终页面 URL 的目录重算。
    小节页比原来的整章页深一层，所有相对图片/链接都必须跟着增加 ../。
    """
    if not url or url.startswith(("#", "/", "//")):
        return url
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return url
    path = parts.path
    if not path:
        return url
    old_dir = md_url_dir(old_source_path)
    new_dir = md_url_dir(new_source_path)
    target = posixpath.normpath(posixpath.join(old_dir, path))
    if target == ".":
        target = ""

    # 新生成的小节页路径已经是最终位置（重复运行/已被其它脚本改写过时保持不变）。
    if re.match(r"^chapters/[^/]+/.+\.md$", target):
        return url

    moved = old_dir != new_dir

    old_flat = re.match(r"^chapters/([^/]+)\.md$", target)
    directory = re.match(r"^chapters/([^/]+)$", target)
    slug = old_flat.group(1) if old_flat else (directory.group(1) if directory else None)
    if slug in splits:
        split = splits[slug]
        anchor = _anchor_page(split, parts.fragment)
        if anchor:
            page, heading_id, _stored_anchor = anchor
            suffix = "" if page == heading_id else ("#" + (parts.fragment or ""))
            return _relative_url("chapters/%s/%s/" % (slug, page), new_dir, suffix)
        elif not parts.fragment:
            # 章首/目录链接不变，但小节页里的相对地址需要重算。
            if not moved and not old_flat:
                return url
            return _relative_url("chapters/%s/" % slug, new_dir)
        else:
            # 找不到显式标题锚点时，退回章首页，至少不把旧链接变成 404。
            return _relative_url("chapters/%s/" % slug, new_dir, "#" + parts.fragment)

    # 短章/普通页面：只在小节页移动了层级时需要重算；其它页面保持原文。
    if moved:
        if old_flat:
            target = "chapters/%s/" % old_flat.group(1)
        elif directory:
            target = target.rstrip("/") + "/"
        elif target.endswith(".md"):
            target = target[:-3] + "/"
        return _relative_url(target, new_dir, ("#" + parts.fragment) if parts.fragment else "")
    return url


def rewrite_md_target(dest: str, source_path: str, new_source_path: str,
                      current_chapter: str, splits):
    """改写 Markdown 链接目标（MkDocs 会基于源文件相对路径生成页面 URL）。"""
    dest = dest.strip()
    if dest.startswith("<") and ">" in dest:
        url_text = dest[1:dest.index(">")]
        rest = dest[dest.index(">") + 1:]
    else:
        bits = dest.split(None, 1)
        url_text = bits[0] if bits else dest
        rest = (" " + bits[1]) if len(bits) > 1 else ""
    if not url_text or url_text.startswith(("#", "/", "//")):
        # 页内锚点：小节页里的锚点可能属于同章另一个小节。
        inside_split = re.fullmatch(r"chapters/([^/]+)/[^/]+\.md", new_source_path)
        if url_text.startswith("#") and inside_split and inside_split.group(1) == current_chapter:
            fragment = url_text[1:]
            found = _anchor_page(splits[current_chapter], fragment)
            if found:
                page, heading_id, _stored_anchor = found
                basename = new_source_path.rsplit("/", 1)[-1]
                current_page = None if basename == "index.md" else basename[:-3]
                if page == current_page:
                    target_text = url_text
                else:
                    target_text = page + ".md"
                    if page != heading_id:
                        target_text += "#" + fragment
                return target_text + rest
        return dest
    parts = urlsplit(url_text)
    if parts.scheme or parts.netloc:
        return dest
    if not parts.path:
        return dest
    old_dir = posixpath.dirname(source_path)
    target = posixpath.normpath(posixpath.join(old_dir, parts.path))
    if target.startswith("../"):
        return dest

    # 旧写法可能链接到整章目录（如 ../chapters/ch04/#41-xxx），Markdown 也统一处理。
    dir_match = re.fullmatch(r"chapters/([^/]+)", target)
    if dir_match and dir_match.group(1) in splits:
        slug = dir_match.group(1)
        split = splits[slug]
        anchor = _anchor_page(split, parts.fragment)
        if anchor:
            page, heading_id, _stored_anchor = anchor
            target = "chapters/%s/%s.md" % (slug, page)
            fragment = "" if page == heading_id else ("#" + (parts.fragment or ""))
        else:
            target = "chapters/%s/index.md" % slug
            fragment = ("#" + parts.fragment) if parts.fragment else ""
    else:
        old_flat = re.fullmatch(r"chapters/([^/]+)\.md", target)
        if old_flat and old_flat.group(1) in splits:
            slug = old_flat.group(1)
            split = splits[slug]
            anchor = _anchor_page(split, parts.fragment)
            if anchor:
                page, heading_id, _stored_anchor = anchor
                target = "chapters/%s/%s.md" % (slug, page)
                fragment = "" if page == heading_id else ("#" + (parts.fragment or ""))
            else:
                target = "chapters/%s/index.md" % slug
                fragment = ("#" + parts.fragment) if parts.fragment else ""
        else:
            fragment = ("#" + parts.fragment) if parts.fragment else ""

    rel = posixpath.relpath(target, posixpath.dirname(new_source_path) or ".")
    if parts.query:
        rel += "?" + parts.query
    return rel + fragment + rest


def rewrite_markdown_text(text: str, source_path: str, new_source_path: str,
                          current_chapter: str, splits):
    """只改写围栏代码和行内代码之外的 Markdown 链接 / 原始 HTML 地址。"""
    out = []
    fence = None
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if fence is None:
                fence = stripped[0]
            elif fence == stripped[0]:
                fence = None
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
            continue

        chunks = re.split(r"(`+[^`\n]*`+)", line)
        for index, chunk in enumerate(chunks):
            if index % 2:
                continue
            # Markdown 链接/图片先处理，再处理原始 HTML 属性。
            def repl_md(match):
                bold = match.group(0)
                inside = match.group(1)
                return bold[: bold.index("(") + 1] + rewrite_md_target(
                    inside, source_path, new_source_path, current_chapter, splits
                ) + ")"
            chunk = MD_IMAGE_RE.sub(repl_md, chunk)
            chunk = MD_LINK_RE.sub(repl_md, chunk)

            def repl_html(match):
                new_url = rewrite_url(
                    match.group("url"), source_path, new_source_path, splits
                )
                return match.group("prefix") + match.group("quote") + new_url + match.group("quote")
            chunk = HTML_ATTR_RE.sub(repl_html, chunk)
            chunks[index] = chunk
        out.append("".join(chunks))
    return "".join(out)


def rewrite_existing_docs(splits):
    """改写目录页、首页、短章等已有 Markdown 指向拆分章节的链接。

    这些文件不是本轮生成的，所以只对“目标变成新小节页”的链接进行改动；
    图片和其它相对链接保持原样。拆分章节目录内部由 write_split_chapters 已处理。
    """
    split_dirs = tuple(CHAPTERS / slug for slug in splits)
    changed = 0
    for path in DOCS.rglob("*.md"):
        if any(path.is_relative_to(directory) for directory in split_dirs):
            continue
        text = path.read_text(encoding="utf-8")
        source_path = path.relative_to(DOCS).as_posix()
        new = rewrite_existing_document(text, source_path, splits)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
    return changed


def rewrite_existing_document(text: str, source_path: str, splits):
    """仅改指向拆分章节的 markdown 链接与原始 HTML 地址，其余保持原样。"""
    out = []
    fence = None
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            if fence is None:
                fence = stripped[0]
            elif fence == stripped[0]:
                fence = None
            out.append(line)
            continue
        if fence is not None:
            out.append(line)
            continue
        chunks = re.split(r"(`+[^`\n]*`+)", line)
        for i, chunk in enumerate(chunks):
            if i % 2:
                continue
            def repl_md(match):
                whole = match.group(0)
                inside = match.group(1)
                new_inside = rewrite_md_target_existing(
                    inside, source_path, source_path, source_path.rsplit("/", 1)[0]
                    if "/" in source_path else "", splits
                )
                return whole[: whole.index("(") + 1] + new_inside + ")"
            old = chunk
            chunk = MD_IMAGE_RE.sub(repl_md, chunk)
            chunk = MD_LINK_RE.sub(repl_md, chunk)
            def repl_html(match):
                new_url = rewrite_url_existing(
                    match.group("url"), source_path, splits
                )
                return match.group("prefix") + match.group("quote") + new_url + match.group("quote")
            chunk = HTML_ATTR_RE.sub(repl_html, chunk)
            chunks[i] = chunk
        out.append("".join(chunks))
    return "".join(out)


def rewrite_md_target_existing(dest, source_path, new_source_path, source_dir, splits):
    """已有文档里只对旧章节/旧锚点的 Markdown 链接动用改写。"""
    old = dest
    result = rewrite_md_target(dest, source_path, new_source_path, "", splits)
    return result


def rewrite_url_existing(url, source_path, splits):
    """已有文档里只改旧整章锚点或旧 .md 指向拆分章的位置。"""
    if not url or url.startswith(("#", "/", "//")):
        return url
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return url
    old_dir = md_url_dir(source_path)
    target = posixpath.normpath(posixpath.join(old_dir, parts.path))
    if re.match(r"^chapters/[^/]+/.+\.md$", target):
        return url
    slug = None
    if re.fullmatch(r"chapters/[^/]+", target):
        slug = target.split("/", 1)[1]
    elif re.fullmatch(r"chapters/[^/]+\.md", target):
        slug = target.split("/", 1)[1][:-3]
    if slug not in splits:
        return url
    split = splits[slug]
    anchor = _anchor_page(split, parts.fragment)
    if anchor:
        page, heading_id, stored_anchor = anchor
        suffix = "" if page == heading_id else ("#" + (parts.fragment or ""))
        return _relative_url("chapters/%s/%s/" % (slug, page), old_dir, suffix)
    if re.fullmatch(r"chapters/[^/]+\.md", target):
        return _relative_url("chapters/%s/" % slug, old_dir)
    if parts.fragment:
        return _relative_url("chapters/%s/" % slug, old_dir, "#" + parts.fragment)
    return url


def relative_page_href(current: dict, target: dict) -> str:
    """小节翻页卡片使用的站点相对地址（最终 URL 仍是目录形式）。"""
    if target["chapter"] == current["chapter"]:
        if target["kind"] == "overview":
            return "../"
        return "../%s/" % target["page_slug"]
    if target["kind"] == "overview":
        return "../../%s/" % target["chapter"]
    return "../../%s/%s/" % (target["chapter"], target["page_slug"])


def pager_html(record, previous, following) -> str:
    links = []
    if previous:
        links.append(
            '<a class="section-pager__link section-pager__prev" href="%s">'
            '<span>上一页 <span aria-hidden="true">←</span></span><strong>%s</strong></a>'
            % (relative_page_href(record, previous), html.escape(previous["title"]))
        )
    else:
        links.append('<span class="section-pager__empty"></span>')
    if following:
        links.append(
            '<a class="section-pager__link section-pager__next" href="%s">'
            '<span>下一页 <span aria-hidden="true">→</span></span><strong>%s</strong></a>'
            % (relative_page_href(record, following), html.escape(following["title"]))
        )
    else:
        links.append('<span class="section-pager__empty"></span>')
    return '\n\n<nav class="section-pager" aria-label="章节翻页">\n%s\n</nav>' % "\n".join(links)


def _nav_flat_lines(text: str):
    rows = []
    for line in text.splitlines():
        match = NAV_FLAT_RE.match(line)
        if match:
            rows.append(match)
    return rows


def _rewrite_nav(text: str, splits):
    changed = False

    def replace_line(line: str):
        nonlocal changed
        stripped = line.rstrip("\n")
        match = NAV_FLAT_RE.match(stripped)
        if not match or match.group("slug") not in splits:
            return line
        changed = True
        indent = match.group("indent")
        slug = match.group("slug")
        info = splits[slug]
        child = indent + "    "
        entries = [
            indent + "- " + match.group("title").strip() + ":",
            child + '- "章首与导读": chapters/%s/index.md' % slug,
        ]
        for page in info["pages"]:
            entries.append(
                child + "- " + json.dumps(html.escape(heading_plain(page["title"])), ensure_ascii=False)
                + ": chapters/%s/%s.md" % (slug, page["slug"])
            )
        return "\n".join(entries) + "\n"

    new = "".join(replace_line(line) for line in text.splitlines(keepends=True))
    return new, changed


def _add_navigation_indexes(text: str) -> str:
    if "navigation.indexes" in text:
        return text
    match = re.search(r"(?m)^([ \t]*)- navigation\.sections[ \t]*$", text)
    if not match:
        return text
    return text[: match.end()] + "\n" + match.group(1) + "- navigation.indexes" + text[match.end():]


def _add_redirect_script(text: str) -> str:
    if "assets/js/chapter-redirect.js" in text:
        return text
    match = re.search(r"(?m)^([ \t]*)-[ \t]+assets/js/book\.js[ \t]*$", text)
    if not match:
        print("警告：未在 mkdocs.yml 找到 assets/js/book.js，未添加锚点重定向脚本。")
        return text
    return (
        text[: match.end()] + "\n" + match.group(1) + "- assets/js/chapter-redirect.js"
        + text[match.end():]
    )


def _rewrite_nav_config(text: str, splits):
    text, _ = _rewrite_nav(text, splits)
    text = _add_navigation_indexes(text)
    text = _add_redirect_script(text)
    return text


def _nav_reading_order(text: str, chapter_slugs):
    """从当前导航中读出整章顺序；导航已经被拆过时从嵌套条目推回章顺序。"""
    order = []
    for match in _nav_flat_lines(text):
        slug = match.group("slug")
        if slug in chapter_slugs and slug not in order:
            order.append(slug)
    if not order:
        # mkdocs.yml 已经是拆分后的结构（例如数据系统概念的导航是静态的）。
        for line in text.splitlines():
            match = re.search(r"chapters/([^/\s]+)/(?:index|[^/\s]+)\.md", line)
            if match and match.group(1) in chapter_slugs and match.group(1) not in order:
                order.append(match.group(1))
    if not order:
        order = sorted(chapter_slugs)
    return order


def _h1_title(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("# "):
            match = re.match(r"^#\s+(.*?)\s+\{#[^}]+\}\s*$", line)
            return heading_plain(match.group(1) if match else line[2:].strip())
    return path.stem


def _chapter_split(md: str, slug: str):
    intro, raw_parts = split_chapter(md)
    title, label, zh = h1_info(intro)
    pages = []
    seen_slugs = set()
    for part_title, anchor, raw in raw_parts:
        if re.search(r"[/\\?#%&:=]", anchor) or anchor == "index":
            raise ValueError("小节锚点不适合直接用作文件名：%s %s" % (slug, anchor))
        page = {
            "slug": anchor,
            "title": part_title,
            "plain_title": heading_plain(part_title),
            "raw": raw,
        }
        if anchor in seen_slugs:
            raise ValueError("章节网址重复：%s %s" % (slug, anchor))
        seen_slugs.add(anchor)
        pages.append(page)

    intro, intro_notes = redistribute_footnotes(intro, pages)
    anchors = {}
    for page in pages:
        anchor = page["slug"]
        heading_ids = heading_anchors(page["raw"])
        if anchor not in heading_ids:
            raise ValueError("小节标题未出现在自己的锚点列表：%s %s" % (slug, anchor))
        for heading_id in heading_ids:
            if heading_id in anchors:
                raise ValueError("章内锚点重复：%s %s" % (slug, heading_id))
            anchors[heading_id] = {"page": anchor + "/", "anchor": heading_id}
    if not pages:
        raise ValueError("长章节没有可拆分的小节：%s" % slug)
    return {
        "slug": slug,
        "intro": intro,
        "title": title,
        "label": label,
        "zh": zh,
        "intro_notes": intro_notes,
        "pages": pages,
        "anchors": anchors,
    }


def write_split_chapters(splits):
    """生成小节 Markdown，删除旧的整章 Markdown 与旧分节目录。"""
    for slug, split in splits.items():
        old_file = CHAPTERS / (slug + ".md")
        # 页面由我们自己生成；先清理旧目录，避免旧小节残留。
        directory = CHAPTERS / slug
        if directory.exists():
            shutil.rmtree(directory)
        directory.mkdir(parents=True)
        if old_file.exists():
            old_file.unlink()

        # 读取源文件后已经存入 split 的 md 文本；用临时结构复原同样的内容。
        text = split.pop("_md", None)
        if text is None:
            raise ValueError("缺少拆分源文本：%s" % slug)
        intro = split["intro"]
        source_path = "chapters/%s.md" % slug
        new_overview_path = "chapters/%s/index.md" % slug
        intro = rewrite_markdown_text(
            intro, source_path, new_overview_path, slug, splits
        )
        # 章首目录映射：旧 /chapters/chNN/#H3 也跳到包含它的新小节页。
        anchor_map = split["anchors"]
        payload = json.dumps(anchor_map, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        overview = "\n\n".join([
            intro,
            chapter_part_cards(split),
            split.get("intro_notes", ""),
            '<script type="application/json" id="book-chapter-anchor-map">%s</script>' % payload,
        ])
        overview_md = "---\ntitle: %s\n---\n\n%s" % (
            json.dumps(html.escape(split["title"]), ensure_ascii=False),
            overview,
        )
        (directory / "index.md").write_text(overview_md + "\n", encoding="utf-8")

        for page in split["pages"]:
            new_path = "chapters/%s/%s.md" % (slug, page["slug"])
            raw = rewrite_markdown_text(
                page["raw"], source_path, new_path, slug, splits
            )
            promoted = promote_headings(raw)
            lines = promoted.splitlines()
            if not lines or not lines[0].startswith("# "):
                raise ValueError("小节页缺少标题：%s/%s" % (slug, page["slug"]))
            heading = lines[0]
            rest = "\n".join(lines[1:]).lstrip("\n")
            context = (
                '<div class="section-context"><a class="section-back" href="../">'
                '<span aria-hidden="true">←</span> %s目录</a><span>%s</span></div>'
                % (html.escape(split["label"]), html.escape(split["title"]))
            )
            body = "\n\n".join([
                context,
                heading,
                page_meta(page_counts(page["raw"])),
                rest,
            ])
            page_md = "---\ntitle: %s\n---\n\n%s" % (
                json.dumps(html.escape(page["plain_title"]), ensure_ascii=False),
                body,
            )
            (directory / (page["slug"] + ".md")).write_text(page_md + "\n", encoding="utf-8")


def _reading_order_records(order, splits, all_titles):
    """按阅读顺序列出所有页面，供小节底部上一页/下一页使用。"""
    records = []
    for slug in order:
        if slug in splits:
            info = splits[slug]
            records.append({
                "chapter": slug,
                "kind": "overview",
                "page_slug": None,
                "title": info["title"],
            })
            for page in info["pages"]:
                records.append({
                    "chapter": slug,
                    "kind": "page",
                    "page_slug": page["slug"],
                    "title": page["plain_title"],
                })
        else:
            records.append({
                "chapter": slug,
                "kind": "overview",
                "page_slug": None,
                "title": all_titles.get(slug, slug),
            })
    return records


def split_long_chapters():
    """入口：由各书的 build_site.py 在 main() 之后调用。"""
    flat_files = sorted(CHAPTERS.glob("*.md"))
    if not flat_files:
        print("长章节拆分：没有找到整章 Markdown，跳过。")
        return
    original = {path.stem: path.read_text(encoding="utf-8") for path in flat_files}
    selected = {
        slug: text for slug, text in original.items()
        if (match := READING_RE.search(text)) and int(match.group(1)) >= MIN_READING_MINUTES
    }
    if not selected:
        print("长章节拆分：没有阅读时间达到 %d 分钟的章节。" % MIN_READING_MINUTES)
        return

    config_text = CONFIG.read_text(encoding="utf-8") if CONFIG.exists() else ""
    order = _nav_reading_order(config_text, list(original))
    all_titles = {slug: _h1_title(CHAPTERS / (slug + ".md")) for slug in original}
    splits = {}
    for slug, text in selected.items():
        split = _chapter_split(text, slug)
        split["_md"] = text
        splits[slug] = split

    # 先把源文件内容处理完（write_split_chapters 会删除原整章文件）。
    records = _reading_order_records(order, splits, all_titles)
    by_chapter = {}
    for idx, record in enumerate(records):
        if record["kind"] != "page":
            continue
        previous = records[idx - 1] if idx > 0 else None
        following = records[idx + 1] if idx + 1 < len(records) else None
        page = next(p for p in splits[record["chapter"]]["pages"] if p["slug"] == record["page_slug"])
        page["pager"] = pager_html(record, previous, following)

    write_split_chapters(splits)
    # 恢复给其它函数用的 pages（write_split_chapters 会消费 _md，不会消费 pages）。
    # 此时读取已写好的小节源文件，再补回 pager；pager 在上下文/元信息之后。
    for slug, split in splits.items():
        split.pop("_md", None)
        for page in split["pages"]:
            path = CHAPTERS / slug / (page["slug"] + ".md")
            body = path.read_text(encoding="utf-8").rstrip()
            path.write_text(body + page["pager"] + "\n", encoding="utf-8")

    config_text = _rewrite_nav_config(config_text, splits)
    CONFIG.write_text(config_text, encoding="utf-8")
    rewritten = rewrite_existing_docs(splits)
    page_count = sum(len(split["pages"]) for split in splits.values())
    print(
        "长章节拆分：%d 个长章 → %d 个章首页 + %d 个小节页（阈值：阅读约 ≥%d 分钟）；改写 %d 个已有 Markdown。"
        % (len(splits), len(splits), page_count, MIN_READING_MINUTES, rewritten)
    )


if __name__ == "__main__":
    split_long_chapters()
