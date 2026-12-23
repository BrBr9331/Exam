#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""github_math_check.py

找出 Markdown 里「本地预览能渲染、推到 GitHub 却变成原文」的行内公式。

背景：GitHub 用自己服务端的解析器判定 $...$ 的边界，比 KaTeX / MathJax
的前端 auto-render 严格得多，所以 VS Code 里那些插件永远会骗你。

用法：
  python github_math_check.py docs/README.md             # 离线扫描（快，保守规则）
  python github_math_check.py docs/README.md --fix       # 自动补空格，原文件备份为 .bak
  python github_math_check.py docs/README.md --verify    # 调 GitHub 官方 Markdown API 拿真实结果
  python github_math_check.py docs/*.md                  # 多个文件

  --verify 走的是渲染 README 的同一套服务，是唯一 100% 对齐的判据；
  未认证每小时 60 次请求，设置 GITHUB_TOKEN 环境变量可提到 5000 次。
  全部候选行合并成一次请求，所以通常只需 1 次。

退出码：0 无问题，1 有问题（可直接挂到 pre-commit / CI）。
"""

import argparse
import fnmatch
import glob
import html as html_lib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request

API = "https://api.github.com/markdown"
ASCII_ALNUM = re.compile(r"[A-Za-z0-9]")
LIST_PREFIX = re.compile(r"^(\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)+)")


# ---------------------------------------------------------------- 代码区屏蔽

def inline_mask(line: str):
    """标出这一行里属于行内代码 / 转义字符的位置，True 表示不该当公式看。"""
    mask = [False] * len(line)
    i, n = 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            mask[i] = mask[i + 1] = True
            i += 2
            continue
        if ch == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            run = line[i:j]
            k = line.find(run, j)
            if k == -1:
                for t in range(i, j):
                    mask[t] = True
                i = j
            else:
                for t in range(i, k + len(run)):
                    mask[t] = True
                i = k + len(run)
            continue
        i += 1
    return mask


def build_masks(lines):
    """返回 [(line, mask, skip)]，围栏代码块与块级公式整行跳过。"""
    out = []
    fence = None
    display = False
    for line in lines:
        m = re.match(r"^[ \t]*(`{3,}|~{3,})", line)
        if fence is None and m:
            fence = m.group(1)
            out.append((line, [True] * len(line), True))
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append((line, [True] * len(line), True))
            continue
        s = line.strip()
        if s == "$$":
            display = not display
            out.append((line, [True] * len(line), True))
            continue
        if display or (s.startswith("$$") and s.endswith("$$") and len(s) > 4):
            out.append((line, [True] * len(line), True))
            continue
        out.append((line, inline_mask(line), False))
    return out


# ---------------------------------------------------------------- 找公式

def find_math(line, mask):
    """返回 [(open_idx, close_idx, is_display)]；close_idx 指向闭合 $ 的最后一个字符。"""
    res, i, n = [], 0, len(line)
    while i < n:
        if line[i] != "$" or mask[i]:
            i += 1
            continue

        # 行内块级 $$...$$
        if i + 1 < n and line[i + 1] == "$" and not mask[i + 1]:
            j = i + 2
            while j < n - 1:
                if line[j] == "$" and line[j + 1] == "$" and not mask[j] and j > i + 2:
                    res.append((i, j + 1, True))
                    i = j + 2
                    j = None
                    break
                j += 1
            if j is not None:
                i += 2
            continue

        # 行内 $...$：开符后不能是空白，闭符前不能是空白（与 Pandoc / GitHub 一致）
        if i + 1 >= n or line[i + 1].isspace():
            i += 1
            continue
        j, found = i + 1, None
        while j < n:
            if line[j] == "$" and not mask[j]:
                if line[j - 1].isspace():
                    j += 1
                    continue
                if j + 1 < n and line[j + 1] == "$":
                    j += 2
                    continue
                found = j
                break
            j += 1
        if found is None or found == i + 1:
            i += 1
            continue
        res.append((i, found, False))
        i = found + 1
    return res


def scan_line(line, mask):
    """返回问题列表；每条含风险类型，用于生成提示和自动修复。"""
    issues = []
    is_row = line.lstrip().startswith("|")
    for s, e, is_disp in find_math(line, mask):
        left = line[s - 1] if s > 0 else None
        right = line[e + 1] if e + 1 < len(line) else None
        if is_row and left == "|":
            left = None  # 表格单元格边界
        if is_row and right == "|":
            right = None
        risks = []
        # `**$x$**` 是合法写法（加粗里的公式），左边紧贴 * 或 _ 不算问题；
        # 在这里插空格反而会让 `**` 开符后跟空格、加粗失效。
        if left is not None and not left.isspace() and left not in "*_":
            risks.append("left")
        if is_disp:
            before = line[:s].strip().strip("|").strip()
            after = line[e + 1 :].strip().strip("|").strip()
            if before or after:
                risks.append("display-inline")
        elif right is not None and ASCII_ALNUM.match(right):
            risks.append("right")
        if not is_disp and "\\begin{" in line[s : e + 1]:
            risks.append("begin")
        if risks:
            issues.append(
                {"start": s, "end": e, "display": is_disp, "risks": risks, "snippet": line[s:e + 1]}
            )
    return issues


def split_cells(line):
    """表格行按 | 切成单元格：单元格是各自独立的行内解析上下文。"""
    if line.lstrip().startswith("|"):
        marks = [i for i, ch in enumerate(line) if ch == "|"]
        bounds = [(a + 1, b) for a, b in zip(marks, marks[1:])]
        if bounds:
            return bounds
    return [(0, len(line))]


def underscore_roles(line, i, s0, s1):
    """按 CommonMark 的 flanking 规则判断这个 _ 能否开启/关闭强调。"""
    prev = line[i - 1] if i > s0 else ""
    nxt = line[i + 1] if i + 1 < s1 else ""
    prev_ws = prev == "" or prev.isspace()
    next_ws = nxt == "" or nxt.isspace()
    prev_p = (not prev_ws) and (not prev.isalnum())
    next_p = (not next_ws) and (not nxt.isalnum())
    left = (not next_ws) and ((not next_p) or prev_ws or prev_p)
    right = (not prev_ws) and ((not prev_p) or next_ws or next_p)
    can_open = left and ((not right) or prev_p)
    can_close = right and ((not left) or next_p)
    return can_open, can_close


def scan_emphasis(line, mask):
    """只检查数学区里的下划线：_ 能把后面的 _ 当闭合时，Markdown 会把它俩当强调符吞掉。

    典型：\\dot{\\mathbf A}_{R,x}+\\dot{\\mathbf A}_{T,x}
    与  \\|A\\|_2=\\max_{\\|x\\|_2=1}\\|Ax\\|_2（前者 } 后接 _，后者 | 后接 _）。
    """
    spans = find_math(line, mask)
    if not spans:
        return []
    out = []
    for s0, s1 in split_cells(line):
        roles = []
        for i in range(max(s0, 1), s1):
            if line[i] != "_" or mask[i]:
                continue
            if not any(a < i < b for a, b, _ in spans):
                continue
            o, c = underscore_roles(line, i, s0, s1)
            if o or c:
                roles.append((i, o, c))
        if not roles:
            continue
        opens = [i for i, o, _ in roles if o]
        closes = [i for i, _, c in roles if c]
        if opens and closes and min(opens) < max(closes):
            out.append({"positions": [i for i, _, _ in roles], "start": min(opens), "end": max(closes)})
    return out


FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")


def scan_details(lines):
    """<details> 的配对情况；行内代码与代码块里的不算。"""
    inside = [False] * len(lines)
    opened = []
    depth = 0
    fence = None
    for i, line in enumerate(lines):
        m0 = FENCE_RE.match(line)
        if fence is None and m0:
            fence = m0.group(1)
            inside[i] = depth > 0
            continue
        if fence is not None:
            if m0 and m0.group(1)[0] == fence[0] and len(m0.group(1)) >= len(fence):
                fence = None
            inside[i] = depth > 0
            continue
        low = line.lower()
        mask = inline_mask(line)
        opens = sum(1 for m in re.finditer(r"<details", low) if not mask[m.start()])
        for _ in range(opens):
            depth += 1
            opened.append(i)
        inside[i] = depth > 0
        closes = sum(1 for m in re.finditer(r"</details\s*>", low) if not mask[m.start()])
        for _ in range(closes):
            depth = max(0, depth - 1)
            if opened:
                opened.pop()

    issues = []
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if inside[i] and s.startswith("$$"):
            if s == "$$":
                j = i + 1
                while j < len(lines) and lines[j].strip() != "$$":
                    j += 1
                if j < len(lines):
                    issues.append({"start": i, "end": j, "content": lines[i + 1 : j]})
                    i = j + 1
                    continue
            else:
                issues.append({"start": i, "end": i,
                               "content": [s.replace("$$", "").strip()]})
        i += 1
    return issues, opened


def scan_display_blocks(lines):
    """$$ 块必须与正文之间空一行（代码块里的不算）。"""
    issues = []
    fence = None
    i, n = 0, len(lines)
    while i < n:
        m = FENCE_RE.match(lines[i])
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if lines[i].strip() == "$$":
            j = i + 1
            while j < n and lines[j].strip() != "$$":
                j += 1
            if j >= n:
                break
            before_ok = i == 0 or lines[i - 1].strip() == ""
            after_ok = j + 1 >= n or lines[j + 1].strip() == ""
            if not (before_ok and after_ok):
                issues.append({"start": i, "end": j, "before": before_ok, "after": after_ok})
            i = j + 1
            continue
        i += 1
    return issues


BLOCK_CONFLICT_RULES = [
    ("blank", re.compile(r"^[ \t]*$"),
     "公式块内部不能有空行，GitHub 会把 $$ 块拆成两段，整块公式变成原文"),
    ("fence", re.compile(r"^ {0,3}(?:`{3,}|~{3,})"),
     "公式行以代码围栏开头会截断 $$ 公式块，整块公式变原文"),
    ("setext-eq", re.compile(r"^ {0,3}=+[ \t]*$"),
     "公式块里单独一行的 = 会被 Markdown 当成标题下划线，整块公式变原文（把 = 接到上一行或下一行）"),
    ("rule", re.compile(r"^ {0,3}-+[ \t]*$"),
     "公式块里单独一行的 - / *** / ___ 会被 Markdown 当成标题下划线或分隔线，整块公式变原文"),
    ("rule", re.compile(r"^ {0,3}(?:\*[ \t]*){3,}$|^ {0,3}(?:_[ \t]*){3,}$"),
     "公式块里单独一行的 - / *** / ___ 会被 Markdown 当成标题下划线或分隔线，整块公式变原文"),
    ("heading", re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)"),
     "公式行以 # 开头会被当成 Markdown 标题，整块公式变原文"),
    ("quote", re.compile(r"^ {0,3}>"),
     "公式行以 > 开头会被当成 Markdown 引用块，整块公式变原文"),
    ("list", re.compile(r"^ {0,3}[-+*][ \t]+\S"),
     "公式行以列表标记开头会被当成 Markdown 列表，整块公式变原文"),
    ("list", re.compile(r"^ {0,3}1[.)][ \t]+\S"),
     "公式行以列表标记开头会被当成 Markdown 列表，整块公式变原文"),
    ("html", re.compile(
        r"^ {0,3}(?:<!--|<\?|<!\[CDATA\[|<![A-Za-z]|</?(?:address|article|aside|base|basefont|blockquote|body|"
        r"caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|"
        r"frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|"
        r"optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)"
        r"(?=[ \t/>]|$))", re.I),
     "公式行以 HTML 块开头会截断 $$ 公式块，整块公式变原文"),
]

BLOCK_CONFLICT_MESSAGES = {}
for _kind, _rx, _msg in BLOCK_CONFLICT_RULES:
    BLOCK_CONFLICT_MESSAGES.setdefault(_kind, _msg)


def block_conflict_kind(line):
    for kind, rx, _msg in BLOCK_CONFLICT_RULES:
        if rx.search(line):
            return kind
    return None


def scan_display_conflicts(lines):
    """$$ 块内部出现空行、单独 = 行、标题/引用/列表/围栏等 Markdown 块语法时，整块公式会变原文。"""
    out = []
    fence = None
    i, n = 0, len(lines)
    while i < n:
        m = FENCE_RE.match(lines[i])
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if lines[i].strip() == "$$":
            j = i + 1
            while j < n and lines[j].strip() != "$$":
                kind = block_conflict_kind(lines[j])
                if kind:
                    out.append({"line": j, "kind": kind})
                j += 1
            if j >= n:
                break
            i = j + 1
            continue
        i += 1
    return out


def fix_display_conflicts(lines):
    """就地修正两类安全项：删块内空行、把单独的 = 并到相邻公式行。返回修正数量。"""
    conflicts = scan_display_conflicts(lines)
    fixed = 0
    for it in sorted(conflicts, key=lambda x: x["line"], reverse=True):
        ln = it["line"]
        if ln >= len(lines):
            continue
        if it["kind"] == "blank":
            del lines[ln]
            fixed += 1
            continue
        if it["kind"] == "setext-eq":
            mark = lines[ln].strip()
            prev = lines[ln - 1] if ln > 0 else ""
            nxt = lines[ln + 1] if ln + 1 < len(lines) else ""
            if prev.strip() and prev.strip() != "$$":
                lines[ln - 1] = prev + mark
                del lines[ln]
                fixed += 1
            elif nxt.strip() and nxt.strip() != "$$":
                lines[ln] = mark + nxt
                del lines[ln + 1]
                fixed += 1
    return fixed


def space_out_blocks(lines):
    """给每个 $$ 块前后各补一个空行（已有则跳过，代码块内的不动）。"""
    out, i, n, added = [], 0, len(lines), 0
    fence = None
    while i < n:
        m = FENCE_RE.match(lines[i])
        if fence is None and m:
            fence = m.group(1)
            out.append(lines[i])
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append(lines[i])
            i += 1
            continue
        if lines[i].strip() == "$$":
            j = i + 1
            while j < n and lines[j].strip() != "$$":
                j += 1
            if j < n:
                if out and out[-1].strip() != "":
                    out.append("")
                    added += 1
                out.extend(lines[i : j + 1])
                if j + 1 < n and lines[j + 1].strip() != "":
                    out.append("")
                    added += 1
                i = j + 1
                continue
        out.append(lines[i])
        i += 1
    return out, added



GLUED = re.compile(r"\\(lbrace|rbrace|thinspace|negthinspace|cr)(?=[A-Za-z])")

FORBIDDEN = [
    ("\\operatorname", "\\mathrm"),
    ("\\tag{", "\\qquad\\text{(…)}"),
    ("\\{", "\\lbrace"),
    ("\\}", "\\rbrace"),
    ("\\,", "\\thinspace"),
    ("\\!", "\\negthinspace"),
]



INNER = re.compile(r"(?<!\\)\$(?!\$)([^$\n]*)(?<!\\)\$")


def scan_inner_space(lines):
    """行内公式的 $ 与内容之间不能有空格：$ x$ 与 $x $ 都不会渲染。"""
    out = []
    fence = None
    for i, line in enumerate(lines):
        m0 = FENCE_RE.match(line)
        if fence is None and m0:
            fence = m0.group(1)
            continue
        if fence is not None:
            if m0 and m0.group(1)[0] == fence[0] and len(m0.group(1)) >= len(fence):
                fence = None
            continue
        mask = inline_mask(line)
        for m in INNER.finditer(line):
            if m.start() < len(mask) and mask[m.start()]:
                continue
            body = m.group(1)
            if body.strip() and (body[:1].isspace() or body[-1:].isspace()):
                out.append({"line": i + 1, "col": m.start(), "body": body})
    return out


def strip_inner_space(text):
    """把行内公式内容两端的空格去掉。"""
    def fix_line(line):
        buf, i, n = [], 0, len(line)
        while i < n:
            ch = line[i]
            if ch == "\\" and i + 1 < n:
                buf.append(line[i : i + 2])
                i += 2
                continue
            if ch == "`":
                k = line.find("`", i + 1)
                if k != -1:
                    buf.append(line[i : k + 1])
                    i = k + 1
                    continue
            if ch == "$":
                k = i + 1
                while k < n:
                    if line[k] == "\\":
                        k += 2
                        continue
                    if line[k] == "$":
                        break
                    k += 1
                if k < n:
                    buf.append("$" + line[i + 1 : k].strip() + "$")
                    i = k + 1
                    continue
            buf.append(ch)
            i += 1
        return "".join(buf)

    out, fence = [], None
    for line in text.split("\n"):
        m0 = FENCE_RE.match(line)
        if fence is None and m0:
            fence = m0.group(1)
            out.append(line)
            continue
        if fence is not None:
            if m0 and m0.group(1)[0] == fence[0] and len(m0.group(1)) >= len(fence):
                fence = None
            out.append(line)
            continue
        out.append(fix_line(line))
    return "\n".join(out)



def _flanking(text, i):
    prev = text[i - 1] if i > 0 else ""
    nxt = text[i + 1] if i + 1 < len(text) else ""
    pw = prev == "" or prev.isspace()
    nw = nxt == "" or nxt.isspace()
    pp = (not pw) and (not prev.isalnum())
    np_ = (not nw) and (not nxt.isalnum())
    left = (not nw) and ((not np_) or pw or pp)
    right = (not pw) and ((not pp) or nw or np_)
    return (left and ((not right) or pp)), (right and ((not left) or np_))


def scan_para_emphasis(lines):
    """强调符可以跨行配对：同一段里的 _ 会把后面另一处 _ 当闭合，整段公式变原文。

    $$ 块内部不参与（块级公式不会被强调解析），只看行内公式。
    """
    hits = []
    i, n, fence, in_block = 0, len(lines), None, False
    while i < n:
        line = lines[i]
        if line.strip() == "$$":
            in_block = not in_block
            i += 1
            continue
        if in_block:
            i += 1
            continue
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if not line.strip() or lines[i].lstrip().startswith("|"):
            i += 1
            continue
        start = i
        buf = []
        while (i < n and lines[i].strip() and lines[i].strip() != "$$"
               and not FENCE_RE.match(lines[i]) and not lines[i].lstrip().startswith("|")):
            buf.append(lines[i])
            i += 1
        text = "\n".join(buf)
        if "$" not in text:
            continue
        skip = []
        for l in buf:
            skip.extend(inline_mask(l))
            skip.append(False)
        spans, k, m2 = [], 0, len(text)
        while k < m2:
            if text[k] == "$" and not skip[k] and not (k + 1 < m2 and text[k + 1] == "$"):
                j = k + 1
                while j < m2:
                    if text[j] == "\\":
                        j += 2
                        continue
                    if text[j] == "$" and not skip[j]:
                        break
                    j += 1
                if j < m2:
                    spans.append((k, j))
                    k = j + 1
                    continue
            k += 1
        opens, closes = [], []
        for a, b in spans:
            for q in range(a + 1, b):
                if text[q] != "_" or skip[q]:
                    continue
                o, c = _flanking(text, q)
                if o:
                    opens.append(q)
                if c and not o:
                    closes.append(q)
        for c in closes:
            if any(o < c for o in opens):
                off, ln = c, start
                for idx, l in enumerate(buf):
                    if off <= len(l):
                        ln = start + idx
                        break
                    off -= len(l) + 1
                hits.append((ln, off))
    return hits



BLOCK_TAG = re.compile(r"^\s*<(p|img|div|figure|table)\b", re.I)


def scan_block_html(lines):
    """块级 HTML（<p>/<img>/<div>）前后要留空行，否则会跟正文粘成一段。"""
    out = []
    i, n, fence = 0, len(lines), None
    while i < n:
        line = lines[i]
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if BLOCK_TAG.match(line):
            prev = lines[i - 1].strip() if i > 0 else ""
            nxt = lines[i + 1].strip() if i + 1 < n else ""
            prev_html = prev.startswith("<")
            next_html = nxt.startswith("<")
            if (prev and not prev_html) or (nxt and not next_html):
                out.append(i)
        i += 1
    return out



NUM_ITEM = re.compile(r"^(\d+)\.\s")



def conv_norm_math(s):
    s = s.replace("\\left\\|", "\\left\\lVert").replace("\\right\\|", "\\right\\rVert")
    parts = s.split("\\|")
    if len(parts) % 2 == 0:
        return s  # 奇数个，不猜
    out = parts[0]
    for k in range(1, len(parts)):
        out += ("\\lVert" if k % 2 == 1 else "\\rVert") + parts[k]
    out = re.sub(r"(\\(?:lVert|rVert))(?=[A-Za-z])", r"\1 ", out)
    out = re.sub(r"(\\(?:lVert|rVert))\s+_", r"\1_", out)
    return out


def _conv_norm_line(line):
    buf, i, n = [], 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n:
            buf.append(line[i : i + 2])
            i += 2
            continue
        if ch == "`":
            k = line.find("`", i + 1)
            if k != -1:
                buf.append(line[i : k + 1])
                i = k + 1
                continue
        if ch == "$":
            k = i + 1
            while k < n:
                if line[k] == "\\":
                    k += 2
                    continue
                if line[k] == "$":
                    break
                k += 1
            if k < n:
                buf.append("$" + conv_norm_math(line[i + 1 : k]) + "$")
                i = k + 1
                continue
        buf.append(ch)
        i += 1
    return "".join(buf)


def scan_norm_bars(lines):
    """公式里的 `\\|A\\|` 会被 GitHub 还原成 `|A|`（单竖线），本地预览仍是双竖线。

    范数统一改成 `\\lVert A\\rVert`；只查数学区，代码与行内代码跳过。
    """
    out = []
    fence = None
    in_block = False
    for i, line in enumerate(lines):
        m0 = FENCE_RE.match(line)
        if fence is None and m0:
            fence = m0.group(1)
            continue
        if fence is not None:
            if m0 and m0.group(1)[0] == fence[0] and len(m0.group(1)) >= len(fence):
                fence = None
            continue
        if line.strip() == "$$":
            in_block = not in_block
            continue
        if in_block:
            if "\\|" in line:
                out.append(i + 1)
            continue
        mask = inline_mask(line)
        for mm in re.finditer(r"(?<!\\)\$([^$\n]+)\$", line):
            if mm.start() < len(mask) and mask[mm.start()]:
                continue
            if "\\|" in mm.group(1):
                out.append(i + 1)
                break
    return out


def fix_norm_bars(text):
    lines = text.split("\n")
    out, i, fence = [], 0, None
    while i < len(lines):
        l = lines[i]
        m = FENCE_RE.match(l)
        if fence is None and m:
            fence = m.group(1)
            out.append(l)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append(l)
            i += 1
            continue
        if l.strip() == "$$":
            j = i + 1
            buf = []
            while j < len(lines) and lines[j].strip() != "$$":
                buf.append(lines[j])
                j += 1
            if j < len(lines) and "\\|" in "\n".join(buf):
                body = conv_norm_math("\n".join(buf))
                out.append(l)
                out.extend(body.split("\n"))
                out.append(lines[j])
                i = j + 1
                continue
            out.extend(lines[i : j + 1])
            i = j + 1
            continue
        out.append(_conv_norm_line(l))
        i += 1
    return "\n".join(out)


def scan_numbered_break(lines):
    """编号 >= 2 的列表项不能紧贴上一段：CommonMark 只允许以 1. 开头的列表中断段落。

    典型：练习题第 2 题里插了 $$ 块，公式后的续句成了新段落，紧跟的 "3. ..." 被并进这一段，
    3/4/5 挤成一行。在它前面补一个空行，3. 会重新起一个有序列表（显示编号不变）。
    """
    out = []
    fence = None
    in_block = False
    for i, line in enumerate(lines):
        m0 = FENCE_RE.match(line)
        if fence is None and m0:
            fence = m0.group(1)
            continue
        if fence is not None:
            if m0 and m0.group(1)[0] == fence[0] and len(m0.group(1)) >= len(fence):
                fence = None
            continue
        if line.strip() == "$$":
            in_block = not in_block
            continue
        if in_block:
            continue
        m = NUM_ITEM.match(line)
        if not m or int(m.group(1)) < 2 or i == 0:
            continue
        prev = lines[i - 1]
        if not prev.strip() or NUM_ITEM.match(prev):
            continue
        if prev[:1] in (" ", "\t"):          # 缩进续行（如子选项）不算
            continue
        if prev.lstrip().startswith((">", "|")):
            continue
        out.append(i)
    return out


def scan_tex(lines):
    """GitHub 会对数学内容做 ASCII 反斜杠还原，并过滤部分宏。

    这些写法在 LaTeX / 本地预览里正常，在 GitHub 上会失效：
    { } 被还原成弯括号、, 变成逗号、! 变成感叹号；operatorname 被宏过滤；
    tag 会把整条公式压成一列。
    """
    issues = []
    i, n, fence = 0, len(lines), None
    while i < n:
        line = lines[i]
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if line.strip() == "$$":
            j = i + 1
            while j < n and lines[j].strip() != "$$":
                j += 1
            body = "\n".join(lines[i + 1 : j]) if j < n else ""
            for tok, hint in FORBIDDEN:
                if tok in body:
                    issues.append({"line": i + 1, "token": tok, "hint": hint, "kind": "块"})
            if "\\\\" in body:
                issues.append({"line": i + 1, "token": "\\\\",
                               "hint": "矩阵换行用 \\cr，GitHub 会把 \\\\ 吞成单个反斜杠", "kind": "块"})
            if GLUED.search(body):
                issues.append({"line": i + 1, "token": GLUED.search(body).group(0),
                               "hint": "命令后面缺空格，会被当成未定义命令", "kind": "块"})
            i = j + 1
            continue
        for mm in re.finditer(r"(?<!\\)\$([^$\n]+)\$", line):
            body = mm.group(1)
            for tok, hint in FORBIDDEN:
                if tok in body:
                    issues.append({"line": i + 1, "token": tok, "hint": hint, "kind": "行内"})
            if "\\\\" in body:
                issues.append({"line": i + 1, "token": "\\\\",
                               "hint": "矩阵换行用 \\cr，GitHub 会把 \\\\ 吞成单个反斜杠", "kind": "行内"})
            if GLUED.search(body):
                issues.append({"line": i + 1, "token": GLUED.search(body).group(0),
                               "hint": "命令后面缺空格，会被当成未定义命令", "kind": "行内"})
        i += 1
    return issues


def fix_forbidden(text):
    """按行处理，只改数学区里的危险序列。"""
    def fix_math(math):
        math = math.replace("\\operatorname*", "\\operatorname")
        math = math.replace("\\operatorname{", "\\mathrm{")
        for tok, name in (("\\{", "\\lbrace"), ("\\}", "\\rbrace"), ("\\,", "\\thinspace"), ("\\!", "\\negthinspace")):
            pat = re.escape(tok)
            math = re.sub(pat + r"(?=[A-Za-z])", lambda m, n=name: n + " ", math)
            math = re.sub(pat + r"(?![A-Za-z])", lambda m, n=name: n, math)
        math = re.sub(r"\\\\\[[^\]]{1,12}\]", lambda m: "\\cr ", math)
        math = re.sub(r"\\\\(?=[A-Za-z])", lambda m: "\\cr ", math)
        math = re.sub(r"\\\\", lambda m: "\\cr", math)
        return GLUED.sub(lambda m: "\\" + m.group(1) + " ", math)

    def fix_line(line):
        buf, i, n2 = [], 0, len(line)
        while i < n2:
            ch = line[i]
            if ch == "\\" and i + 1 < n2:
                buf.append(line[i : i + 2])
                i += 2
                continue
            if ch == "`":
                k = line.find("`", i + 1)
                if k != -1:
                    buf.append(line[i : k + 1])
                    i = k + 1
                    continue
            if ch == "$":
                k = i + 1
                while k < n2:
                    if line[k] == "\\":
                        k += 2
                        continue
                    if line[k] == "$":
                        break
                    k += 1
                if k < n2:
                    buf.append("$" + fix_math(line[i + 1 : k]) + "$")
                    i = k + 1
                    continue
            buf.append(ch)
            i += 1
        return "".join(buf)

    out, i, n, fence, in_block, buf = [], 0, len(text.split("\n")), None, False, []
    lines = text.split("\n")
    while i < n:
        line = lines[i]
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            out.append(line)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append(line)
            i += 1
            continue
        if line.strip() == "$$":
            if in_block:
                out.append(fix_math("\n".join(buf)))
                buf = []
                in_block = False
            else:
                in_block = True
            out.append(line)
            i += 1
            continue
        if in_block:
            buf.append(line)
            i += 1
            continue
        out.append(fix_line(line))
        i += 1
    return "\n".join(out)


def fix_positions(issues, em_issues):
    pos = set()
    for it in issues:
        for risk in it["risks"]:
            if risk == "left":
                pos.add(it["start"])
            elif risk == "right":
                pos.add(it["end"] + 1)
    for e in em_issues:
        pos.update(e["positions"])
    return sorted(pos, reverse=True)


def fix_line(line, positions):
    out = line
    for p in positions:
        if p > 0 and not out[p - 1].isspace():
            out = out[:p] + " " + out[p:]
    return out


# ---------------------------------------------------------------- GitHub 真值

def github_markdown(text, token=None, timeout=40):
    req = urllib.request.Request(
        API,
        data=json.dumps({"text": text, "mode": "gfm"}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "User-Agent": "github-math-check",
        },
    )
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def verify_lines(items, token=None):
    """items: [(lineno, line, issues)]，把每条候选行做成一个独立段落，一次请求拿真值。"""
    payload, sent = [], []
    for lineno, line, issues in items:
        if any(it["display"] for it in issues):
            continue  # 块级公式单独成段会打乱段落对齐，跳过
        if line.lstrip().startswith("|"):
            continue  # 表格单元里的公式语义不同，跳过
        body = LIST_PREFIX.sub("", line).strip()
        if not body:
            continue
        payload.append(body)
        sent.append((lineno, line, issues))

    if not sent:
        return {}

    page = github_markdown("\n\n".join(payload), token=token)
    paras = re.findall(r"<p>(.*?)</p>", page, re.S)
    verdict = {}
    for (lineno, line, issues), para in zip(sent, paras):
        # 被 GitHub 认下的公式会包在 <math-renderer> 里，取回它认下的 LaTeX 原文
        rendered = {
            html_lib.unescape(m).strip()
            for m in re.findall(r"<math-renderer[^>]*>\s*\$([^$]*)\$\s*</math-renderer>", para)
        }
        verdict[lineno] = [it["snippet"][1:-1] in rendered for it in issues]
    return verdict


# ---------------------------------------------------------------- 主流程

def describe(it):
    parts = []
    for r in it["risks"]:
        if r == "left":
            parts.append("左侧紧贴非空白字符")
        elif r == "right":
            parts.append("右侧紧跟英文字母/数字")
        elif r == "begin":
            parts.append("行内公式里有 \\begin 环境，GitHub 只在块级识别")
        elif r == "display-inline":
            parts.append("$$ 夹在文字中间，GitHub 不按块级处理")
    return "、".join(parts)


def process(path, do_fix, do_verify, token, ignores=()):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8", "replace")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")

    norm = path.replace("\\", "/")
    if any(fnmatch.fnmatch(norm, g.replace("\\", "/")) for g in ignores):
        print("\n%s\n  [--] 命中忽略规则，跳过" % path)
        return 0
    head = "\n".join(text.split("\n")[:10])
    if re.search(r"github-math-lint:\s*off", head, re.I):
        print("\n%s\n  [--] 文件头有 github-math-lint: off，跳过" % path)
        return 0

    lines = text.split("\n")
    masks = build_masks(lines)

    found = []
    for idx, ((line, mask, in_fence), lineno) in enumerate(zip(masks, range(1, len(lines) + 1))):
        if in_fence:
            continue
        issues = scan_line(line, mask)
        em = scan_emphasis(line, mask)
        if issues or em:
            found.append((lineno, line, issues, em))

    dd, unclosed = scan_details(lines)
    db = scan_display_blocks(lines)
    tex = scan_tex(lines)
    inner = scan_inner_space(lines)
    para_em = scan_para_emphasis(lines)
    html_blk = scan_block_html(lines)
    num_break = scan_numbered_break(lines)
    norms = scan_norm_bars(lines)
    block_conf = scan_display_conflicts(lines)

    print("\n%s" % path)
    if unclosed:
        print("  [警告] 第 %s 行的 <details> 没有闭合，它后面的内容都会被折叠进去"
              % "、".join(str(x + 1) for x in unclosed))
    if not found and not dd and not db and not tex and not inner and not para_em and not html_blk and not num_break and not norms and not unclosed and not block_conf:
        print("  [OK] 没发现风险写法")
        return 0

    verdict = {}
    if do_verify:
        try:
            verdict = verify_lines([(ln, l, it) for ln, l, it, _ in found if it], token=token)
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                print("  [!] GitHub 接口限流，请设 GITHUB_TOKEN 环境变量后重试")
            else:
                print("  [!] 接口返回错误：%s" % exc)
        except Exception as exc:  # 网络不通等情况
            print("  [!] 接口不可用，跳过真实渲染校验：%s" % exc)

    for lineno, line, issues, em in found:
        print("  %s:%d" % (path, lineno))
        print("      源码  %s" % line.strip())
        for k, it in enumerate(issues):
            mark = ""
            if lineno in verdict and k < len(verdict[lineno]):
                mark = "  [GitHub 实测：%s]" % ("渲染正常" if verdict[lineno][k] else "未渲染")
            print("      问题  %s   片段 %s%s" % (describe(it), it["snippet"], mark))
        for e in em:
            print(
                "      问题  同一段有 %d 处「标点后的下划线」，会被当成强调符吞掉（第 %s 列）"
                % (len(e["positions"]), "、".join(str(p + 1) for p in e["positions"]))
            )
        fixed = fix_line(line, fix_positions(issues, em))
        if fixed != line:
            print("      建议  %s" % fixed.strip())

    for ln in html_blk:
        print("  %s:%d" % (path, ln + 1))
        print("      问题  块级 HTML（<p>/<img>/<div>）前后要留空行，否则会和正文粘连")

    for ln in num_break:
        print("  %s:%d" % (path, ln + 1))
        print("      问题  编号 %s. 紧贴上一段，会被并进同一段（前面补一个空行）" % NUM_ITEM.match(lines[ln]).group(1))

    for ln in norms:
        print("  %s:%d" % (path, ln))
        print("      问题  公式里用了 \\|，GitHub 会还原成单竖线 |，改用 \\lVert ... \\rVert")

    for ln, col in para_em:
        print("  %s:%d" % (path, ln + 1))
        print("      问题  同段内的 _ 会跨行配对成强调符，整条公式变原文（第 %d 列）" % (col + 1))

    for it in inner:
        print("  %s:%d" % (path, it["line"]))
        print("      问题  行内公式内容与 $ 之间有空隙，GitHub 不渲染：$%s$" % it["body"][:36])

    for it in tex:
        print("  %s:%d" % (path, it["line"]))
        print("      问题  %s公式里的 %s 在 GitHub 上失效，改用 %s" % (it["kind"], it["token"], it["hint"]))

    for it in db:
        why = []
        if not it["before"]:
            why.append("前面")
        if not it["after"]:
            why.append("后面")
        print("  %s:%d" % (path, it["start"] + 1))
        print("      源码  $$ … $$（%d 行内容）" % (it["end"] - it["start"] - 1))
        print("      问题  公式块%s缺空行，会被并入段落，GitHub 显示成原文" % "、".join(why))

    for it in block_conf:
        print("  %s:%d" % (path, it["line"] + 1))
        print("      源码  %s" % (lines[it["line"]].strip() or "（空行）"))
        print("      问题  %s" % BLOCK_CONFLICT_MESSAGES[it["kind"]])

    for it in dd:
        print("  %s:%d" % (path, it["start"] + 1))
        print("      源码  %s" % lines[it["start"]].strip())
        print("      问题  <details> 折叠块里的 $$ 块级公式不会被渲染（行内 $...$ 不受影响）")
        if len(it["content"]) == 1 and it["content"][0].strip():
            print("      建议  $\\displaystyle %s$" % it["content"][0].strip())

    if do_fix:
        new_lines = list(lines)
        for lineno, line, issues, em in found:
            new_lines[lineno - 1] = fix_line(line, fix_positions(issues, em))
        for it in sorted(dd, key=lambda x: x["start"], reverse=True):
            c = it["content"]
            if len(c) == 1 and c[0].strip():
                new_lines[it["start"]:it["end"] + 1] = ["$\\displaystyle %s$" % c[0].strip()]
        if html_blk:
            for ln in sorted(html_blk, reverse=True):
                if ln + 1 < len(new_lines) and new_lines[ln + 1].strip():
                    new_lines.insert(ln + 1, "")
                if ln > 0 and new_lines[ln - 1].strip():
                    new_lines.insert(ln, "")
        if num_break:
            for ln in sorted(num_break, reverse=True):
                new_lines.insert(ln, "")
        if para_em:
            for ln, col in sorted(para_em, reverse=True):
                new_lines[ln] = new_lines[ln][:col] + " " + new_lines[ln][col:]
            para_em = []
        if inner:
            new_lines = strip_inner_space("\n".join(new_lines)).split("\n")
        if tex:
            new_lines = fix_forbidden("\n".join(new_lines)).split("\n")
        if norms:
            new_lines = fix_norm_bars("\n".join(new_lines)).split("\n")
        if db:
            new_lines, _ = space_out_blocks(new_lines)
        fix_display_conflicts(new_lines)
        new_text = "\n".join(new_lines)
        if new_text != text:
            shutil.copyfile(path, path + ".bak")
            if crlf:
                new_text = new_text.replace("\n", "\r\n")
            with open(path, "wb") as f:
                f.write(new_text.encode("utf-8"))
            print("  [FIX] 已修正，备份：%s.bak" % path)

    return 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description="检查行内公式在 GitHub 上是否会渲染失败")
    ap.add_argument("paths", nargs="+", help="Markdown 文件，支持通配符")
    ap.add_argument("--fix", action="store_true", help="自动补空格（原文件备份为 .bak）")
    ap.add_argument("--verify", action="store_true", help="调用 GitHub 官方 Markdown API 校验真实渲染")
    ap.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="GLOB",
        help="跳过匹配的文件，可重复，例如 --ignore '**/paper/**'",
    )
    args = ap.parse_args()

    files = []
    for p in args.paths:
        hit = glob.glob(p)
        files.extend(hit or [p])

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    bad = 0
    for path in files:
        if not os.path.isfile(path):
            print("\n%s\n  [!] 文件不存在" % path)
            bad = 1
            continue
        bad |= process(path, args.fix, args.verify, token, args.ignore)

    print()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
