# -*- coding: utf-8 -*-
"""段落级强调符配对：跨行的 _ 配对（如 _ _ 填空 + \\sum_{ ）会让整段公式变原文。

用法：python _tools/para_emphasis.py juzhenlun zuiyouhua [--apply]
"""
import glob
import re
import sys

FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")


def inline_mask(line):
    mask = [False] * len(line)
    i, n = 0, len(line)
    while i < n:
        if line[i] == "\\":
            if i + 1 < n:
                mask[i + 1] = True
            i += 2
            continue
        if line[i] == "`":
            j = i + 1
            while j < n and line[j] != "`":
                j += 1
            if j < n:
                for k in range(i, j + 1):
                    mask[k] = True
                i = j + 1
                continue
        i += 1
    return mask


def roles(text, i):
    prev = text[i - 1] if i > 0 else ""
    nxt = text[i + 1] if i + 1 < len(text) else ""
    pw = prev == "" or prev.isspace()
    nw = nxt == "" or nxt.isspace()
    pp = (not pw) and not prev.isalnum()
    np_ = (not nw) and not nxt.isalnum()
    left = (not nw) and ((not np_) or pw or pp)
    right = (not pw) and ((not pp) or nw or np_)
    return (left and ((not right) or pp)), (right and ((not left) or np_))


def paragraphs(lines):
    i, n, fence = 0, len(lines), None
    in_block = False
    while i < n:
        if lines[i].strip() == "$$":
            in_block = not in_block
            i += 1
            continue
        if in_block:
            i += 1
            continue
        m = FENCE.match(lines[i])
        if fence is None and m:
            fence = m.group(1)
            i += 1
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue
        if not lines[i].strip():
            i += 1
            continue
        start = i
        buf = []
        while i < n and lines[i].strip() and not FENCE.match(lines[i]):
            buf.append(lines[i])
            i += 1
        yield start, buf


def find_pair(start, buf):
    text = "\n".join(buf)
    skip = []
    for l in buf:
        skip.extend(inline_mask(l))
        skip.append(False)
    spans, i, n = [], 0, len(text)
    while i < n:
        if text[i] == "$" and not skip[i] and not (i + 1 < n and text[i + 1] == "$"):
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "$" and not skip[j]:
                    break
                j += 1
            if j < n:
                spans.append((i, j))
                i = j + 1
                continue
        i += 1
    opens, closes = [], []
    for a, b in spans:
        for k in range(a + 1, b):
            if text[k] != "_" or skip[k]:
                continue
            o, c = roles(text, k)
            if o:
                opens.append(k)
            if c:
                closes.append(k)
    for o in sorted(opens):
        if any(c > o for c in closes):
            off, line_no = o, start
            for idx, l in enumerate(buf):
                if off <= len(l):
                    line_no = start + idx
                    break
                off -= len(l) + 1
            return line_no, off
    return None


def openers_in(start, buf):
    """返回该段所有「能开启强调」的 _ 的 (行号, 列号)。"""
    text = "\n".join(buf)
    skip = []
    for l in buf:
        skip.extend(inline_mask(l))
        skip.append(False)
    spans, i, n = [], 0, len(text)
    while i < n:
        if text[i] == "$" and not skip[i] and not (i + 1 < n and text[i + 1] == "$"):
            j = i + 1
            while j < n:
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "$" and not skip[j]:
                    break
                j += 1
            if j < n:
                spans.append((i, j))
                i = j + 1
                continue
        i += 1
    out = []
    for a, b in spans:
        for k in range(a + 1, b):
            if text[k] != "_" or skip[k]:
                continue
            o, _ = roles(text, k)
            if not o:
                continue
            off, line_no = k, start
            for idx, l in enumerate(buf):
                if off <= len(l):
                    line_no = start + idx
                    break
                off -= len(l) + 1
            out.append((line_no, off))
    return out


def apply_fix(path):
    total = 0
    for _ in range(200):
        lines = open(path, encoding="utf-8").read().split("\n")
        target = None
        for start, buf in paragraphs(lines):
            if find_pair(start, buf):
                target = (start, buf)
                break
        if not target:
            break
        # 把这一段的开符全部补空格
        for ln, col in sorted(openers_in(*target), reverse=True):
            lines[ln] = lines[ln][:col] + " " + lines[ln][col:]
            total += 1
        open(path, "wb").write("\n".join(lines).encode("utf-8"))
    return total


if __name__ == "__main__":
    apply_mode = "--apply" in sys.argv
    for d in [a for a in sys.argv[1:] if not a.startswith("--")]:
        for p in sorted(glob.glob(d + "/*.md")):
            lines = open(p, encoding="utf-8").read().split("\n")
            cnt = sum(1 for start, buf in paragraphs(lines) if find_pair(start, buf))
            if not cnt:
                continue
            print("%-44s %d 段" % (p, cnt))
            if apply_mode:
                print("    修复 %d 处" % apply_fix(p))
