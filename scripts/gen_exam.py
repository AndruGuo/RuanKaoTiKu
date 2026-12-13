#!/usr/bin/env python3
"""随机组卷（自动排除 duplicate_group 同组同现，无第三方依赖）。

CQuiz 组卷参数没有按 duplicate_group 排除同组题的功能，本脚本在工具层
补上：从 QID 映射表抽题，同一 duplicate_group 最多抽 1 题。

用法示例：
  python3 scripts/gen_exam.py --count 40 --seed 20261213
  python3 scripts/gen_exam.py --count 75 --seed 1 --domain 01-15
  python3 scripts/gen_exam.py --count 40 --seed 42 --grades B,C
  python3 scripts/gen_exam.py --count 40 --seed 42 --include-selfmade

默认题池为核心 2511 题（知识域/新编特训模拟/回忆版），不含自编模拟
补强 168 题；--include-selfmade 时并入。--domain 按文件名前缀编号过滤
（如 01-15 只抽知识域，回忆版/自编文件无编号前缀会被排除）。
输出 Markdown 题目清单（QID / 文件#题号 / 来源等级 / duplicate_group），
同一种子结果可复现。只读解析 QID 映射表，不执行仓库内插件。
"""
import argparse
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROW = re.compile(
    r"^\| (RK-\d{4}) \| ([^|]+) \| (\d+) \| ([A-E]) \| [^|]+ \| [^|]+ "
    r"\| [^|]+ \| ([^|]+) \| ([^|]+) \|$")


def load_pool():
    rows = []
    text = (ROOT / "题库" / "QID映射表.md").read_text(encoding="utf-8")
    for line in text.splitlines():
        m = ROW.match(line)
        if m:
            rows.append({
                "qid": m.group(1),
                "file": m.group(2).strip(),
                "no": int(m.group(3)),
                "grade": m.group(4),
                "dup": m.group(5).strip(),
                "review": m.group(6).strip(),
            })
    return rows


def domain_ok(row, lo, hi):
    m = re.match(r"题库/(\d\d)_", row["file"])
    return bool(m) and lo <= int(m.group(1)) <= hi


def main():
    ap = argparse.ArgumentParser(description="随机组卷（排除 duplicate_group 同组同现）")
    ap.add_argument("--count", type=int, default=40, help="题量（默认 40）")
    ap.add_argument("--seed", type=int, default=20261213,
                    help="随机种子，同一种子结果可复现（默认 20261213）")
    ap.add_argument("--domain", default=None,
                    help="知识域编号范围，如 01-15（默认不限）")
    ap.add_argument("--grades", default=None,
                    help="来源等级过滤，逗号分隔，如 B,C（默认不限）")
    ap.add_argument("--include-selfmade", action="store_true",
                    help="并入自编模拟补强 168 题（默认只抽核心 2511 题）")
    args = ap.parse_args()

    pool = load_pool()
    if not args.include_selfmade:
        pool = [r for r in pool if "自编模拟_" not in r["file"]]
    if args.domain:
        m = re.fullmatch(r"(\d{1,2})-(\d{1,2})", args.domain)
        if not m:
            ap.error("--domain 格式应为起-止，如 01-15")
        lo, hi = int(m.group(1)), int(m.group(2))
        pool = [r for r in pool if domain_ok(r, lo, hi)]
    if args.grades:
        grades = {g.strip().upper() for g in args.grades.split(",")}
        pool = [r for r in pool if r["grade"] in grades]

    rng = random.Random(args.seed)
    rng.shuffle(pool)
    picked, used_groups = [], set()
    for row in pool:
        if len(picked) >= args.count:
            break
        if row["dup"] != "—" and row["dup"] in used_groups:
            continue  # 同 duplicate_group 已抽过，跳过防同现
        picked.append(row)
        if row["dup"] != "—":
            used_groups.add(row["dup"])
    if len(picked) < args.count:
        print("题池不足：过滤后可抽 %d 题（已排除同组同现），少于要求的 %d 题"
              % (len(picked), args.count), file=sys.stderr)
        return 1

    print("# 随机组卷清单（%d 题，种子 %d%s%s）" % (
        args.count, args.seed,
        "，知识域 %s" % args.domain if args.domain else "",
        "，来源等级 %s" % args.grades if args.grades else ""))
    print()
    print("> 同一 duplicate_group 最多 1 题（自动排除同组同现）；"
          "按 QID 或文件#题号定位原题。")
    print()
    print("| # | QID | 定位 | 来源等级 | duplicate_group |")
    print("|---|---|---|---|---|")
    for i, row in enumerate(picked, 1):
        print("| %d | %s | %s#%d | %s | %s |" % (
            i, row["qid"], row["file"], row["no"], row["grade"], row["dup"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
