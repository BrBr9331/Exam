#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dup_check.py

检查「练习题」是否与「例题」用了同一组数据（AGENTS.md 规则 24）。

讲义里的例题和练习题常常共用同一套模板，只改一个系数就变成两道题；
人工核对容易漏，这个脚本按题面比对，把疑似重复的对列出来。

用法：
  python _tools/dup_check.py zuiyouhua
  python _tools/dup_check.py zuiyouhua juzhenlun
  python _tools/dup_check.py zuiyouhua --verbose     # 连疑似度较低的也打印

判定方式：
  例题只取 `**例 X.Y**` 到 `解：` 之间的题面（不含解答），练习题取编号项。
  把题面按 = ≤ ≥ 切成式子，每段取「系数 + 变量」签名（如 3x1、-2x2、+4），
  再算练习题式子有多少比例能在例题里原样找到。数据照抄、只换措辞的题，
  这个比例接近 1；只改一个系数（规则 24 允许的做法）会明显掉下来。

输出两类：
  [重复] 数据签名基本一致且题面也像 —— 必须处理；
  [疑似] 数据签名一致但措辞差别大 —— 人工确认。

退出码：0 无重复，1 有重复或疑似。
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

EX_RE = re.compile(r"^\*\*例\s*(\d+\.\d+)")
ITEM_RE = re.compile(r"^(\d+)[.、．]\s*(.*)$")
SEC_RE = re.compile(r"^##\s+.*练习题")
FRAC_RE = re.compile(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
CMD_RE = re.compile(r"\\[A-Za-z]+")
KEEP_RE = re.compile(r"[0-9A-Za-z\u4e00-\u9fff.≤≥<>+\-*/×·=]")
SEG_RE = re.compile(r"[=≤≥<>]")
TOK_RE = re.compile(r"([+\-]?)(?:(\d+(?:\.\d+)?)([a-z])(\d*)|(\d+(?:\.\d+)?))")
SKIP_NAME = ("练习题解答", "作业")


def clean_math(text):
    """把 LaTeX 压成纯字符：关系符保留，\\frac 展开成 (a)/(b)，其余命令丢弃。"""
    for _ in range(3):
        new = FRAC_RE.sub(r"(\1)/(\2)", text)
        if new == text:
            break
        text = new
    text = re.sub(r"\\leq\b", "≤", text)
    text = re.sub(r"\\geq\b", "≥", text)
    text = re.sub(r"\\le\b", "≤", text)
    text = re.sub(r"\\ge\b", "≥", text)
    text = re.sub(r"\\times\b", "×", text)
    text = re.sub(r"\\cdot\b", "·", text)
    text = re.sub(r"\\(min|max)\b", "", text)
    text = CMD_RE.sub(" ", text)
    return text.replace("\\", " ")


def normalize(text):
    """题面 → 字符流，供相似度比较。"""
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"\$", "", text)
    # 去掉“（2019–2020 年考题）”“（真题风格）”这类标注，它们在例题和练习题里写法不一
    text = re.sub(r"（[^）]{0,20}(真题|考题|填空|计算题|改编|风格|反向)[^）]{0,10}）", "", text)
    text = clean_math(text)
    return "".join(ch for ch in text if KEEP_RE.match(ch)).lower()


def segment_sigs(text):
    """按关系符切式子，每段取系数-变量签名，如 ('-21.6x', '+3x2', '-1')。"""
    sigs = []
    for seg in SEG_RE.split(text):
        toks = []
        for m in TOK_RE.finditer(seg):
            sign, coef, var, idx, const = m.groups()
            toks.append(f"{sign}{coef or ''}{var}{idx}" if var else f"{sign}{const}")
        if toks:
            sigs.append(tuple(sorted(toks)))
    return sigs


class Item:
    def __init__(self, label, path, line, body):
        self.label = label
        self.path = path
        self.line = line
        self.raw = " ".join(body)
        self.text = normalize(self.raw)
        self.sigs = segment_sigs(self.text)


def read_lines(path):
    return path.read_text(encoding="utf-8").splitlines()


def collect_examples(lines, path):
    """例题题面：`**例 X.Y**` 之后，到 `解：`、下一例、标题或分隔线为止。"""
    out = []
    i = 0
    while i < len(lines):
        m = EX_RE.match(lines[i])
        if not m:
            i += 1
            continue
        line_no = i + 1
        body = [lines[i][m.end():]]
        i += 1
        while i < len(lines):
            s = lines[i].strip()
            if (EX_RE.match(lines[i]) or s.startswith("## ")
                    or s.startswith("---") or s.startswith(">")
                    or re.match(r"^(?:\*\*)?解(?:[:：]|\*\*)", s)):
                break
            body.append(lines[i])
            i += 1
        out.append(Item("例 " + m.group(1), path, line_no, body))
    return out


def collect_exercises(lines, path):
    """练习题题面：`## ... 练习题` 之后的编号项。"""
    out = []
    in_section = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            in_section = bool(SEC_RE.match(line))
            i += 1
            continue
        if not in_section:
            i += 1
            continue
        m = ITEM_RE.match(line)
        if not m:
            i += 1
            continue
        line_no = i + 1
        body = [m.group(2)]
        i += 1
        while i < len(lines):
            s = lines[i]
            if ITEM_RE.match(s) or s.lstrip().startswith("#") or s.lstrip().startswith(">") \
                    or s.strip() == "---":
                break
            body.append(s)
            i += 1
        out.append(Item("练习" + m.group(1), path, line_no, body))
    return out


def bigrams(text):
    return Counter(text[i:i + 2] for i in range(len(text) - 1))


def dice(a, b):
    A, B = bigrams(a), bigrams(b)
    sa, sb = sum(A.values()), sum(B.values())
    if not sa or not sb:
        return 0.0
    return 2 * sum((A & B).values()) / (sa + sb)


def sig_cover(pr, ex):
    """练习题的式子里，有多少比例能在例题里原样找到。"""
    if not pr.sigs:
        return 0.0
    a, b = Counter(pr.sigs), Counter(ex.sigs)
    return sum((a & b).values()) / sum(a.values())


def scan(root):
    paths = sorted(p for p in Path(root).glob("*.md")
                   if p.name != "README.md" and not any(k in p.name for k in SKIP_NAME))
    examples, exercises = [], []
    for path in paths:
        lines = read_lines(path)
        examples += collect_examples(lines, path)
        exercises += collect_exercises(lines, path)
    return examples, exercises


def main():
    parser = argparse.ArgumentParser(description="检查练习题与例题的数据重复")
    parser.add_argument("dirs", nargs="+", help="讲义目录，如 zuiyouhua juzhenlun")
    parser.add_argument("-t", "--threshold", type=float, default=0.9,
                        help="式子签名覆盖率阈值，默认 0.9")
    parser.add_argument("-d", "--dice", type=float, default=0.75,
                        help="判为「重复」而非「疑似」的题面相似度，默认 0.75")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="打印覆盖率高的一批，便于调整阈值")
    parser.add_argument("--min-len", type=int, default=24,
                        help="练习题题面的最短字符数，默认 24")
    args = parser.parse_args()

    hits, ranked = [], []
    for d in args.dirs:
        examples, exercises = scan(d)
        for ex in examples:
            if sum(len(s) for s in ex.sigs) < 3:
                continue
            for pr in exercises:
                if len(pr.text) < args.min_len or sum(len(s) for s in pr.sigs) < 3:
                    continue
                cover = sig_cover(pr, ex)
                score = dice(ex.text, pr.text)
                if cover >= 0.5:
                    ranked.append((cover, score, ex, pr))
                if cover >= args.threshold:
                    hits.append((cover, score, ex, pr))

    if args.verbose:
        print("覆盖率最高的一批（式子覆盖 / 题面 Dice）：")
        for cover, score, ex, pr in sorted(ranked, key=lambda x: (-x[0], -x[1]))[:15]:
            print(f"  {cover:.2f} / {score:.2f}  {rel(pr.path)}:{pr.line} {pr.label}"
                  f"  ↔  {ex.label} {rel(ex.path)}:{ex.line}")
            print(f"      练习：{short(pr.raw)}")
            print(f"      例题：{short(ex.raw)}")
        print()

    if not hits:
        print(f"[OK] {', '.join(args.dirs)} 未发现练习题与例题重复")
        return 0

    strong = [h for h in hits if h[1] >= args.dice]
    weak = [h for h in hits if h[1] < args.dice]
    for cover, score, ex, pr in sorted(strong, key=lambda x: -x[1]):
        print(f"[重复] {rel(pr.path)}:{pr.line}  {pr.label}"
              f"  ↔  {ex.label}（{rel(ex.path)}:{ex.line}）"
              f"  式子覆盖={cover:.2f}  题面 Dice={score:.2f}")
        print(f"       练习：{short(pr.raw)}")
        print(f"       例题：{short(ex.raw)}")
    for cover, score, ex, pr in sorted(weak, key=lambda x: -x[1]):
        print(f"[疑似] {rel(pr.path)}:{pr.line}  {pr.label}"
              f"  ↔  {ex.label}（{rel(ex.path)}:{ex.line}）"
              f"  式子覆盖={cover:.2f}  题面 Dice={score:.2f}")
    print()
    print(f"共 {len(strong)} 组重复、{len(weak)} 组疑似：按 AGENTS.md 规则 24 改数据并同步答案，"
          f"或标「（同例 X.Y）」；改题后核对题号与答案文件一一对应。")
    return 1


def rel(path):
    try:
        return path.resolve().relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.as_posix()


def short(text, limit=78):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit] + "…"


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
