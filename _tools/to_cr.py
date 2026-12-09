# -*- coding: utf-8 -*-
"""把数学区里的矩阵换行 \\ 改成 \\cr。

GitHub 会对公式内容做 Markdown 反斜杠还原，`\\` 会被吞成一个 `\`，
矩阵因此压成一行；`\cr` 不会被还原，KaTeX 与 MathJax 也都认。

顺序很重要：先处理 `\\[...]`（带行间距的换行），再统一替换 `\\`，
最后统一补上「命令后缺空格」的空格。这样 `\\` + `\frac` 这种三反斜杠
连写不会误伤。
"""
import glob
import re
import sys

FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
SPACED = re.compile(r"\\\\\[[^\]]{1,12}\]")
PLAIN = re.compile(r"\\\\")
GLUED = re.compile(r"\\cr(?=[A-Za-z])")


def fix_math(m):
    m = SPACED.sub(lambda x: "\\cr ", m)
    m = PLAIN.sub(lambda x: "\\cr", m)
    m = GLUED.sub(lambda x: "\\cr ", m)
    return m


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
                buf.append("$" + fix_math(line[i + 1 : k]) + "$")
                i = k + 1
                continue
        buf.append(ch)
        i += 1
    return "".join(buf)


def transform(path):
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    out, i, fence, in_block, buf = [], 0, None, False, []
    while i < len(lines):
        line = lines[i]
        m = FENCE.match(line)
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
    new = "\n".join(out)
    if new == text:
        return False
    open(path, "wb").write(new.encode("utf-8"))
    return True


if __name__ == "__main__":
    for folder in sys.argv[1:]:
        n = 0
        for p in sorted(glob.glob(folder + "/*.md")):
            if transform(p):
                n += 1
                print("改写:", p)
        print(folder, "文件数:", n)
