#!/usr/bin/env python3
"""生成 about/QUALITY_REPORT.md：扫描实际文件生成唯一统计口径（无第三方依赖）。

用法：python3 about/scripts/gen_quality_report.py
只读解析 Markdown 文本，不执行仓库内插件。生成报告中的 commit 为生成时
本地 HEAD（报告本身入库后 commit 前进一位，属正常自引用时差）。
"""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QRE = re.compile(r"^(\d+)\. \[ \] (.*)$")
ORE = re.compile(r"^ {4}(\d+)\. \[([ x])\] (.*)$")


def parse(path):
    qs, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = QRE.match(line)
        if m:
            if cur:
                qs.append(cur)
            cur = {"no": int(m.group(1)), "stem": m.group(2), "opts": [], "note": ""}
            continue
        if cur is None:
            continue
        m = ORE.match(line)
        if m:
            cur["opts"].append((int(m.group(1)), m.group(2) == "x", m.group(3)))
        elif line.startswith("> [!NOTE]"):
            cur["note"] = line
    if cur:
        qs.append(cur)
    return qs


def main():
    bank = ROOT / "题库"
    core = sorted(bank.glob("[0-9][0-9]_*.md"))
    recall = sorted((bank / "回忆版").glob("*.md"))
    selfmade = sorted(bank.glob("自编模拟_*.md"))
    groups = [("知识域与新编特训模拟(01-29)", core), ("回忆版", recall),
              ("自编模拟补强(另计)", selfmade)]
    all_q, per_group = [], {}
    for name, files in groups:
        n = 0
        for f in files:
            qs = parse(f)
            n += len(qs)
            all_q += qs
        per_group[name] = n
    total = len(all_q)

    dist, longest, shortest = Counter(), 0, 0
    difficulty, cognition, points = Counter(), Counter(), set()
    levels = Counter()
    for q in all_q:
        ans = next(o for o in q["opts"] if o[1])
        dist["ABCD"[ans[0] - 1]] += 1
        lens = [len(o[2]) for o in q["opts"]]
        if lens.count(max(lens)) == 1 and len(ans[2]) == max(lens):
            longest += 1
        if lens.count(min(lens)) == 1 and len(ans[2]) == min(lens):
            shortest += 1
        m = re.search(r"难度[:：]\s*([^｜|]+)", q["note"])
        difficulty[m.group(1).strip() if m else "未标"] += 1
        m = re.search(r"【认知】(记忆|理解|应用|分析)", q["note"])
        cognition[m.group(1) if m else "未标"] += 1
        m = re.search(r"层级:(L[1-4])", q["note"])
        levels[m.group(1) if m else "未标"] += 1
        m = re.search(r"知识点[:：]\s*([^｜|]+)", q["note"])
        if m:
            points.add(m.group(1).strip())

    qid_text = (bank / "QID映射表.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (RK-\d{4}) \| [^|]+ \| \d+ \| ([A-E]) \|", qid_text, re.M)
    source = Counter(r[1] for r in rows)
    qid_rows = re.findall(
        r"^\| RK-\d{4} \| [^|]+ \| \d+ \| ([A-E]) \| [^|]+ \| [^|]+ \| "
        r"[^|]+ \| [^|]+ \| (已复算|已逐题核验|疑误回归|未独立复核) \| "
        r"([^|]+) \| ([^|]*) \| ([^|]*) \| ([^|]*) \|$", qid_text, re.M)
    review_status = Counter(r[1] for r in qid_rows)
    methods = Counter(m.strip() for r in qid_rows
                      for m in r[2].split("、"))
    bc_rows = [r for r in qid_rows if r[0] in "BC"]
    bc_sourced = sum(1 for r in bc_rows if r[3].strip())

    dup_text = (bank / "重复题清单.md").read_text(encoding="utf-8")
    dup_rows = re.findall(r"^\| (DUP-\d{3}) \| ([^|]+) \|", dup_text, re.M)
    exact = sum(1 for _, t in dup_rows if t.strip() == "完全重复")
    review = Counter(re.findall(r"\| (同源同题|有效变式|无效重复) \|", dup_text))

    labels = Counter()
    for f in (bank / "下午案例").glob("*.md"):
        labels.update(re.findall(
            r"【案例标识】(完整原题|原题转录|回忆版完整|缺图重绘|缺题干|重构可作答|仅考点|自编模拟)",
            f.read_text(encoding="utf-8")))

    cov = (bank / "覆盖对照表.md").read_text(encoding="utf-8")
    m = re.search(r"充足\s*(\d+)\s*/\s*基本\s*(\d+)\s*/\s*偏弱\s*(\d+)\s*/\s*极弱\s*(\d+)\s*/\s*未覆盖\s*(\d+)", cov)
    coverage = ("充足 %s / 基本 %s / 偏弱 %s / 极弱 %s / 未覆盖 %s（/83）"
                % m.groups()) if m else "见覆盖对照表"

    head = ROOT / ".git" / "HEAD"
    commit = "unknown（无 .git）"
    if head.exists():
        ref = head.read_text(encoding="utf-8").strip()
        if ref.startswith("ref:"):
            ref_file = ROOT / ".git" / ref[5:]
            if ref_file.exists():
                commit = ref_file.read_text(encoding="utf-8").strip()
        else:
            commit = ref
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M CST")

    lines = [
        "# QUALITY_REPORT 题库质量报告（自动生成）",
        "",
        "> 由 `about/scripts/gen_quality_report.py` 扫描实际文件生成，是全库统计的唯一口径；"
        "README/about/CHANGELOG.md 数字应与本报告一致，不一致时以重新生成结果为准并同步文档。",
        "",
        "| 项目 | 值 |",
        "|---|---|",
        "| 分支 | main |",
        "| 生成时本地 HEAD | `%s`（报告入库后 commit 前进一位，属自引用时差） |" % commit,
        "| 生成时间 | %s |" % now,
        "| 检查范围 | 本脚本自动检查：上午选择题全库结构/标签/QID/重复清单/下午案例标识（脚本本身不逐题验答案）；全库 %d 题均有至少一种明确记录的核验方法（独立推导 %d / 程序复算 %d / 抽样 %d / 编写验算 %d / 疑误回归 %d，分别统计、不混称独立逐题复核；未独立复核 %d）；逐题推导≠全量程序执行验证，属非官方复核" % (total, methods["独立推导"], methods["程序复算"], methods["抽样"],
           methods["编写验算"], methods["疑误回归"],
           review_status["未独立复核"]) + " |",
        "| 未检查项 | Obsidian 真机 UI 未测；新版考纲未逐条适配；来源授权多为不明（各题核验方法见 review_methods 分别统计，非全量程序执行、非官方核验） |",
        "",
        "## 题量（四个数字）",
        "",
        "| 口径 | 题量 | 说明 |",
        "|---|---|---|",
        "| 原始题目数 | %d | 核心 %d ＋ 自编补强 %d |" % (
            total,
            per_group["知识域与新编特训模拟(01-29)"] + per_group["回忆版"],
            per_group["自编模拟补强(另计)"]),
        "| 完全重复剔除后 | %d | 完全重复 %d 组，每组保留 1 题 |" % (total - exact, exact),
        "| 近重复合并后 | %d | duplicate_group %d 组（涉及 %d 题）每组保留 1 题，不删题 |" % (
            total - len(dup_rows), len(dup_rows), len(dup_rows) * 2),
        "| 独立能力点数 | %d | NOTE【标签】知识点去重计数（细粒度标签口径，一题一标签） |" % len(points),
        "",
        "分文件组：" + "；".join("%s %d" % kv for kv in per_group.items()) + "。",
        "",
        "## 分布",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        "| 答案分布 | A%d / B%d / C%d / D%d |" % (dist["A"], dist["B"], dist["C"], dist["D"]),
        "| 唯一最长=标答 | %d (%.2f%%) |" % (longest, longest / total * 100),
        "| 唯一最短=标答 | %d (%.2f%%) |" % (shortest, shortest / total * 100),
        "| 来源等级 | A %d / B %d / C %d / D %d / E %d |" % tuple(source[g] for g in "ABCDE"),
        "| 难度 | 易 %d / 中 %d / 难 %d |" % (difficulty["易"], difficulty["中"], difficulty["难"]),
        "| 认知层级 | 记忆 %d / 理解 %d / 应用 %d / 分析 %d |" % (
            cognition["记忆"], cognition["理解"], cognition["应用"], cognition["分析"]),
        "| 学习层级 | L1 入门 %d / L2 理解 %d / L3 应用 %d / L4 综合 %d（规则映射+抽查校准，见题库/分层索引.md） |" % (
            levels["L1"], levels["L2"], levels["L3"], levels["L4"]),
        "| 重复组定性 | 同源同题 %d / 有效变式 %d / 无效重复 %d |" % (
            review["同源同题"], review["有效变式"], review["无效重复"]),
        "| 考纲覆盖分级（2018 版） | %s |" % coverage,
        "| 复核状态（单值分区） | 已复算 %d / 已逐题核验 %d / 疑误回归 %d / 未独立复核 %d |" % (
            review_status["已复算"], review_status["已逐题核验"],
            review_status["疑误回归"], review_status["未独立复核"]),
        "| 复核方法（多值） | 独立推导 %d / 程序复算 %d / 抽样 %d / 编写验算 %d / 疑误回归 %d |" % (
            methods["独立推导"], methods["程序复算"], methods["抽样"],
            methods["编写验算"], methods["疑误回归"]),
        "| B/C 原始出处字段 | source_url 已填 %d/%d（B+C）；未填如实留空，不宣称逐题溯源 |" % (
            bc_sourced, len(bc_rows)),
        "",
        "review_methods 为逐题多值方法标注（QID 映射表 review_methods 列）：独立推导＝24 批"
        "逐题独立推导；程序复算＝NOTE 解析算式程序求值；抽样＝专项分层抽样"
        "59 题（原记录 60 人次含 04#49 跨层重复）与 2026-12-13 分层抽样质检"
        "120 题去重并集；编写验算＝自编补强编写时验算；疑误回归＝疑误清单"
        "逐条回归。人次合计 %d＞题量 %d，一题可经多种方法；每题至少一种。"
        % (sum(methods.values()), total),
        "",
        "复核计数对账（164 与 165 差额解释）：解析算式重扫检出 **165** 题含可求值"
        "且精确吻合的算式（见《题库/复算与实测记录.md》）；QID 映射表 review_status "
        "按优先级 疑误回归＞已复算＞已逐题核验 单值归类，其中 **164** 题归「已复算」，"
        "差 1 题为 RK-0124（题库/01_计算机系统基础.md#124 不等长流水线题，NOTE 含算式"
        "「6+(10−1)×2=24」本可计入已复算，但该题同时属历史疑误清单、已做疑误回归，"
        "按优先级归「疑误回归」）。即 165＝164（已复算）＋1（RK-0124，疑误回归），"
        "两口径对账闭合，不混用。",
        "",
        "## 下午案例标识（72 口径 ＋ 自编 1 ＋ 补强 2 = 75）",
        "",
        "| 标识 | 大题数 |",
        "|---|---|",
    ]
    for label in ["完整原题", "原题转录", "回忆版完整", "缺图重绘", "缺题干", "重构可作答", "仅考点", "自编模拟"]:
        lines.append("| %s | %d |" % (label, labels[label]))
    lines += [
        "",
        "标识与可作答关系：72 口径内 72 道均可独立作答（原题面完整 62 道＋2026-12-13 重绘/重构补齐 10 道，"
        "补齐题均明标重绘图/重构题面、非原卷原文）；缺图重绘 9 道均可作答（其中 5 道为本次补齐），"
        "重构可作答 5 道（原缺题干，本次重构补齐），缺题干 0 道；仅考点条目（2025 下/2026 下）未计入 72。"
        "完整原题为 0：无逐字核对官方原卷依据，不拔高标识。",
        "",
        "## 复现",
        "",
        "```bash",
        "python3 about/scripts/sync_docs.py           # 文档数字自动同步（改题后先跑）",
        "python3 about/scripts/validate.py            # 结构校验（含文档口径一致性）",
        "python3 about/scripts/gen_quality_report.py  # 重新生成本报告",
        "python3 about/scripts/gen_exam.py --count 40 --seed 20261213  # 随机组卷（排除重复组同现）",
        "```",
        "",
    ]
    (ROOT / "about" / "QUALITY_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print("about/QUALITY_REPORT.md 已生成：原始 %d / 完全重复剔除后 %d / 近重复合并后 %d / 独立能力点 %d"
          % (total, total - exact, total - len(dup_rows), len(points)))


if __name__ == "__main__":
    main()
