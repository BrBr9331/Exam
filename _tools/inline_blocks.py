# -*- coding: utf-8 -*-
"""把「解/证/例」段落里的单行公式块合并成行内。

条件（试点定下来的）：单行、<=60 字符、不含矩阵/对齐/多行环境、
前后不挨着另一个 $$ 块（成组的约束系统不动）、引导句不是标题或表格。
用法：python _tools/inline_blocks.py <目录> [--apply]
"""
import glob
import re
import sys

START = re.compile(r"^\s*(\*\*解\*\*|解：|解:|(\*\*)?证(\*\*)?：|证明：|\*\*证\*\*)")
END = re.compile(r"^\s*(#{1,6}\s|\*\*例|\*\*定理|\*\*定义|\*\*性质|\*\*推论|\*\*命题|\*\*注|---\s*$)")
BAN = ("\\begin{", "\\cr", "aligned", "cases", "array", "\\vdots")
MAXLEN = 60


def prev_nonblank(lines, i):
    k = i - 1
    while k >= 0 and lines[k].strip() == "":
        k -= 1
    return lines[k].strip() if k >= 0 else ""


def next_nonblank(lines, i):
    k = i + 1
    while k < len(lines) and lines[k].strip() == "":
        k += 1
    return lines[k].strip() if k < len(lines) else ""


def context_map(lines):
    ctx, out = False, {}
    for no, line in enumerate(lines, 1):
        if START.match(line):
            ctx = True
        elif END.match(line):
            ctx = False
        out[no] = ctx
    return out


def collect(lines):
    ctxmap = context_map(lines)
    hits, i = [], 0
    while i < len(lines):
        if lines[i].strip() == "$$":
            j = i + 1
            while j < len(lines) and lines[j].strip() != "$$":
                j += 1
            if j < len(lines):
                body = lines[i + 1:j]
                if ctxmap.get(i + 1) and len(body) == 1:
                    s = body[0].strip()
                    lead_i = i - 2
                    ok = (
                        s
                        and len(s) <= MAXLEN
                        and not any(b in s for b in BAN)
                        and lead_i >= 0
                        and lines[i - 1].strip() == ""
                        and lines[lead_i].strip() != ""
                        and not lines[lead_i].lstrip().startswith(("#", "|", ">"))
                        and prev_nonblank(lines, i) != "$$"
                        and next_nonblank(lines, j) != "$$"
                    )
                    if ok:
                        hits.append((i, lead_i, s))
            i = j + 1
            continue
        i += 1
    return hits


def apply(path, hits):
    lines = open(path, encoding="utf-8").read().split("\n")
    for i, lead_i, s in sorted(hits, reverse=True):
        body = s.rstrip(",").rstrip(".")
        body = body.replace("\\qquad", "\\quad")
        lead = lines[lead_i].rstrip()
        if lead.endswith("。"):      # 句号收尾的引导句改成逗号，避免"…向前走。 $x=…$"
            lead = lead[:-1] + "，"
        lines[lead_i] = lead + " $" + body + "$。"
        del lines[lead_i + 1:lead_i + 5]
    open(path, "wb").write("\n".join(lines).encode("utf-8"))


if __name__ == "__main__":
    apply_mode = "--apply" in sys.argv
    dirs = [a for a in sys.argv[1:] if not a.startswith("--")]
    total = 0
    for d in dirs:
        for p in sorted(glob.glob(d + "/*.md")):
            lines = open(p, encoding="utf-8").read().split("\n")
            hits = collect(lines)
            if not hits:
                continue
            print("%-40s %2d 处" % (p, len(hits)))
            total += len(hits)
            if apply_mode:
                apply(p, hits)
    print("合计 %d 处%s" % (total, "（已写入）" if apply_mode else "（dry-run）"))
