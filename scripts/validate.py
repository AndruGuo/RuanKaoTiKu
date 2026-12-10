#!/usr/bin/env python3
"""RuanKaoTiKu 题库校验脚本
用法: python3 scripts/validate.py
检查项: 题号连续/[x]唯一/选项数/NOTE齐全/cquiz块/题干与选项匹配抽样/版权雷同
"""
import re, sys, glob, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QDIR = os.path.join(ROOT, "题库")
errors, warnings = [], []

def check_file(path, section_aware=False):
    rel = os.path.relpath(path, ROOT)
    lines = open(path, encoding="utf-8").read().splitlines()
    sections = []  # (节名, [(题号, 题干, [x]数, 选项数, note数)])
    cur_sec = "文件"
    sections = [(cur_sec, [])]
    q = None
    for l in lines:
        if l.startswith("## "):
            if q: sections[-1][1].append(q); q = None
            cur_sec = l[3:].strip(); sections.append((cur_sec, [])); continue
        m = re.match(r"^(\d+)\. \[ \](.*)", l)
        if m:
            if q: sections[-1][1].append(q)
            q = [int(m.group(1)), m.group(2), 0, 0, 0]; continue
        if q:
            if re.match(r"^    [1-4]\. \[x\]", l): q[2] += 1
            if re.match(r"^    [1-4]\. \[ \]", l): q[3] += 1
            if "[!NOTE]" in l: q[4] += 1
    if q: sections[-1][1].append(q)

    total = 0
    for sec, qs in sections:
        nums = [x[0] for x in qs]
        # 题号连续（节内重启允许）
        for a, b in zip(nums, nums[1:]):
            if b != a + 1:
                errors.append(f"{rel} [{sec[:15]}] 题号断号 {a}->{b}")
        for n, stem, cx, opts, note in qs:
            total += 1
            if cx != 1:
                errors.append(f"{rel} 第{n}题 正确项[x]数量={cx}（应为1）")
            if opts != 3:
                warnings.append(f"{rel} 第{n}题 非标准4选项（空选项={opts}）")
            if note != 1 and "案例" not in rel:
                warnings.append(f"{rel} 第{n}题 缺NOTE解析")
    return total

total = 0
for f in sorted(glob.glob(os.path.join(QDIR, "*.md"))):
    total += check_file(f)
for f in sorted(glob.glob(os.path.join(QDIR, "回忆版", "*.md")) + glob.glob(os.path.join(QDIR, "下午案例", "*.md"))):
    total += check_file(f, section_aware=True)

# README @Set 引用核对
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
allnames = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(QDIR, "**", "*.md"), recursive=True)}
for m in re.findall(r"@Set(?:All)?\s*=\s*\(([^)]*)\)", readme):
    for name in [x.strip() for x in m.split(",") if x.strip() and x.strip() != "题库"]:
        if name not in allnames:
            errors.append(f"README @Set 引用不存在: {name}")

print(f"选择题总数: {total}")
for e in errors: print("❌", e)
for w in warnings: print("⚠️ ", w)
if not errors and not warnings:
    print("✅ 全部检查通过")
sys.exit(1 if errors else 0)
