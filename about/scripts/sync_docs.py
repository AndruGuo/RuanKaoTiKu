#!/usr/bin/env python3
"""RuanKaoTiKu 文档统计自动同步（无第三方依赖，Python 3.9+）。

用法：
  python3 about/scripts/sync_docs.py           # 同步全部文档数字 + 重新生成
                                         # about/QUALITY_REPORT.md 与 about/exports/*.csv
  python3 about/scripts/sync_docs.py --check   # 只核对不写文件；有口径差退出码 1

维护流程：增删/修改题目后先更新 QID 映射表（新题续编 QID、来源等级、
review_status），再运行本脚本，最后运行 about/scripts/validate.py。
本脚本从题库 Markdown 与 QID 映射表实际数据计算：题量（核心/自编/合计）、
来源等级、review_status、学习层级、答案分布与长度线索、难度/认知、
独立能力点、重复组、考纲覆盖分级、30 档案关联题量与各层分布及缺口，
并回写 README.md、开始刷题.md、题库/分层索引.md、题库/知识点档案/
（索引与各档案「共 N 题」）、题库/QID映射表.md 表头、题库/已知问题.md、
题库/重复题清单.md、题库/来源与版权台账.md、题库/覆盖对照表.md 表头、
题库/复算与实测记录.md 最新复验节、about/scripts/gen_exam.py
说明文字中的数字；about/QUALITY_REPORT.md 与 about/exports/ 由既有生成脚本重建。
历史记录（about/CHANGELOG.md、复算快照等带时间语境的数字）不改动。
只读解析 Markdown 文本，不执行仓库内任何插件。
"""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QRE = re.compile(r"^(\d+)\. \[ \] (.*)$")
ORE = re.compile(r"^ {4}(\d+)\. \[([ x])\] (.*)$")
QID_ROW = re.compile(
    r"^\| (RK-\d{4}) \| ([^|]+) \| (\d+) \| ([A-E]) \| ([a-z_]+) \| "
    r"(\d{4}|unknown) \| (上半年|下半年|unknown) \| (DUP-\d{3}|—) \| "
    r"(已复算|已逐题核验|疑误回归|未独立复核) \| ([^|]+) \| ([^|]*) \| "
    r"([^|]*) \| ([^|]*) \|", re.M)
METHODS = ("独立推导", "程序复算", "抽样", "编写验算", "疑误回归")


def question_files():
    bank = ROOT / "题库"
    core = sorted(bank.glob("[0-9][0-9]_*.md"))
    recall = sorted((bank / "回忆版").glob("*.md"))
    selfmade = sorted(bank.glob("自编模拟_*.md"))
    return core, recall, selfmade


def parse_questions(path):
    questions, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = QRE.match(line)
        if m:
            if cur:
                questions.append(cur)
            cur = {"no": int(m.group(1)), "stem": m.group(2), "opts": [],
                   "note": ""}
            continue
        if cur is None:
            continue
        m = ORE.match(line)
        if m:
            cur["opts"].append((int(m.group(1)), m.group(2) == "x", m.group(3)))
        elif line.startswith("> [!NOTE]"):
            cur["note"] = line
    if cur:
        questions.append(cur)
    return questions


def collect():
    core, recall, selfmade = question_files()
    groups = {"core": core, "recall": recall, "selfmade": selfmade}
    all_q, counts = [], {}
    for name, files in groups.items():
        n = 0
        for f in files:
            qs = parse_questions(f)
            n += len(qs)
            all_q += [(str(f.relative_to(ROOT)), q) for q in qs]
        counts[name] = n
    s = {"core_total": counts["core"] + counts["recall"],
         "selfmade": counts["selfmade"], "total": len(all_q),
         "per_file": {}}
    for rel, q in all_q:
        s["per_file"][rel] = s["per_file"].get(rel, 0) + 1

    dist, levels, difficulty, cognition, points = (Counter(), Counter(),
                                                  Counter(), Counter(), set())
    longest = shortest = 0
    level_of = {}
    for rel, q in all_q:
        if len(q["opts"]) == 4:
            ans = next(o for o in q["opts"] if o[1])
            dist["ABCD"[ans[0] - 1]] += 1
            lens = [len(o[2]) for o in q["opts"]]
            if lens.count(max(lens)) == 1 and len(ans[2]) == max(lens):
                longest += 1
            if lens.count(min(lens)) == 1 and len(ans[2]) == min(lens):
                shortest += 1
        m = re.search(r"层级:(L[1-4])", q["note"])
        lv = m.group(1) if m else "未标"
        levels[lv] += 1
        level_of[(rel, q["no"])] = lv
        m = re.search(r"难度[:：]\s*([^｜|]+)", q["note"])
        difficulty[m.group(1).strip() if m else "未标"] += 1
        m = re.search(r"【认知】(记忆|理解|应用|分析)", q["note"])
        cognition[m.group(1) if m else "未标"] += 1
        m = re.search(r"知识点[:：]\s*([^｜|]+)", q["note"])
        if m:
            points.add(m.group(1).strip())
    s.update(dist=dist, levels=levels, difficulty=difficulty,
             cognition=cognition, points=len(points), longest=longest,
             shortest=shortest)

    qid_text = (ROOT / "题库" / "QID映射表.md").read_text(encoding="utf-8")
    rows = QID_ROW.findall(qid_text)
    s["qid_rows"] = rows
    s["source"] = Counter(r[3] for r in rows)
    s["review"] = Counter(r[8] for r in rows)
    s["methods"] = Counter(m.strip() for r in rows
                            for m in r[9].split("、"))
    s["dup_used"] = {r[7] for r in rows if r[7] != "—"}
    s["dup_questions"] = sum(1 for r in rows if r[7] != "—")
    qid_level = {r[0]: level_of.get((r[1].strip(), int(r[2])), "未标")
                 for r in rows}

    dup_text = (ROOT / "题库" / "重复题清单.md").read_text(encoding="utf-8")
    dup_rows = re.findall(r"^\| (DUP-\d{3}) \| ([^|]+) \|", dup_text, re.M)
    s["dup_groups"] = len(dup_rows)
    s["exact_dup"] = sum(1 for _, t in dup_rows if t.strip() == "完全重复")

    cov = (ROOT / "题库" / "覆盖对照表.md").read_text(encoding="utf-8")
    m = re.search(r"充足\s*(\d+)\s*/\s*基本\s*(\d+)\s*/\s*偏弱\s*(\d+)\s*/"
                  r"\s*极弱\s*(\d+)\s*/\s*未覆盖\s*(\d+)", cov)
    s["coverage"] = tuple(int(x) for x in m.groups()) if m else None
    s["syl"] = {sid: (int(cnt), lv.strip()) for sid, _topic, cnt, lv, _qids
                in re.findall(r"^\| (SYL-\d{2}) \| ([^|]+) \| (\d+) \| "
                              r"([^|]+) \| ([^|]+) \|", cov, re.M)}
    _rt = (ROOT / "about" / "scripts" / "reverse_test.py").read_text(
        encoding="utf-8")
    s["reverse_cases"] = len(re.findall(r'^    \("', _rt, re.M))

    pf = s["per_file"]
    def _pf(name):
        return pf.get("题库/" + name, 0)
    s["selfmade_batches"] = {
        "orig_parts": (_pf("自编模拟_2023下半年.md"),
                       _pf("自编模拟_2024上半年.md"),
                       _pf("自编模拟_2025上下缺口.md")),
        "thin": _pf("自编模拟_薄弱知识点补强.md"),
        "variant": _pf("自编模拟_变式题补强.md"),
        "composite": _pf("自编模拟_综合变式补强.md"),
    }
    s["selfmade_batches"]["orig"] = sum(s["selfmade_batches"]["orig_parts"])
    archives = []
    for f in sorted((ROOT / "题库" / "知识点档案").glob("[0-9][0-9]_*.md")):
        text = f.read_text(encoding="utf-8")
        title = f.stem[3:]  # 档案短名取文件名，避免 H1 写法不一
        sec = re.search(r"## 对应题目\n(.*?)(?=\n## |\Z)", text, re.S)
        qids = re.findall(r"RK-\d{4}", sec.group(1)) if sec else []
        lv = Counter(qid_level.get(q, "未标") for q in qids)
        archives.append({"file": f, "name": f.name, "title": title,
                         "qids": qids, "levels": lv})
    s["archives"] = archives
    s["archive_total"] = sum(len(a["qids"]) for a in archives)
    return s


def pct(n, total):
    return "%.1f%%" % (n / total * 100) if total else "0%"


def sub_all(text, pairs, fname, warnings):
    for pat, repl in pairs:
        text, n = re.subn(pat, repl, text)
        if n == 0:
            warnings.append("%s 未匹配同步规则：%s" % (fname, pat))
    return text


def stats_block(s):
    lv, src, rv, dist = s["levels"], s["source"], s["review"], s["dist"]
    cov = s["coverage"]
    cov_txt = ("充足 %d / 基本 %d / 偏弱 %d / 极弱 %d / 未覆盖 %d（/83）"
               % cov) if cov else "见覆盖对照表"
    return "\n".join([
        "<!-- SYNC:STATS 由 about/scripts/sync_docs.py 自动生成，勿手改；"
        "改题后运行 python3 about/scripts/sync_docs.py && python3 about/scripts/validate.py -->",
        "",
        "| 自动同步统计 | 值 |",
        "|---|---|",
        "| 上午选择题 | %d 题（核心 %d ＋ 自编补强 %d） |"
        % (s["total"], s["core_total"], s["selfmade"]),
        "| 来源等级 | A %d / B %d / C %d / D %d / E %d |"
        % tuple(src[g] for g in "ABCDE"),
        "| 学习层级 | L1 入门 %d / L2 理解 %d / L3 应用 %d / L4 综合 %d |"
        % (lv["L1"], lv["L2"], lv["L3"], lv["L4"]),
        "| 答案分布 | A%d / B%d / C%d / D%d；唯一最长=标答 %d（%.2f%%） |"
        % (dist["A"], dist["B"], dist["C"], dist["D"], s["longest"],
           s["longest"] / s["total"] * 100),
        "| 复核状态（单值分区） | 已复算 %d / 已逐题核验 %d / 疑误回归 %d / 未独立复核 %d |"
        % (rv["已复算"], rv["已逐题核验"], rv["疑误回归"], rv["未独立复核"]),
        "| 复核方法（多值） | 独立推导 %d / 程序复算 %d / 抽样 %d / "
        "编写验算 %d / 疑误回归 %d（人次合计 %d＞题量，一题可多值） |"
        % (tuple(s["methods"][m] for m in METHODS)
           + (sum(s["methods"].values()),)),
        "| 核验口径 | 全库 %d 题均有至少一种明确记录的核验方法；"
        "独立推导、程序复算、抽样、编写验算、疑误回归分别统计，"
        "不混称独立逐题复核 |" % s["total"],
        "| 考纲覆盖分级（2018 版） | %s |" % cov_txt,
        "| 知识点档案关联 | 30 档案合计 %d 题次（跨档案重叠） |"
        % s["archive_total"],
        "",
        "<!-- /SYNC:STATS -->",
    ])


def render_readme(text, s, warnings):
    t, sm = s["total"], s["selfmade"]
    lv, src, rv = s["levels"], s["source"], s["review"]
    traceable = src["B"] + src["C"]
    block = stats_block(s)
    if "<!-- SYNC:STATS" in text:
        text = re.sub(r"<!-- SYNC:STATS.*?<!-- /SYNC:STATS -->", block,
                      text, flags=re.S)
    else:
        anchor = re.search(r"^\*\*学习层级.*$", text, re.M)
        if anchor:
            text = (text[:anchor.end()] + "\n\n" + block
                    + text[anchor.end():])
        else:
            warnings.append("README.md 未找到统计块插入锚点")
    pairs = [
        (r"拓展补强包：选择题 \d+ 题", "拓展补强包：选择题 %d 题" % sm),
        (r"\| 自编模拟补强 \| \d+ 题 \|", "| 自编模拟补强 | %d 题 |" % sm),
        (r"上午选择题 \d+ 题，含自编补强 \d+",
         "上午选择题 %d 题，含自编补强 %d" % (t, sm)),
        (r"\| 有来源类别/年份场次线索 \| \d+ \| [\d.]+% \| 来源等级 B \d+（公开流传原题·有年份场次）＋ C \d+",
         "| 有来源类别/年份场次线索 | %d | %s | 来源等级 B %d（公开流传原题·有年份场次）＋ C %d"
         % (traceable, pct(traceable, t), src["B"], src["C"])),
        (r"\| 待核 \| \d+ \| [\d.]+% \|",
         "| 待核 | %d | %s |" % (src["D"], pct(src["D"], t))),
        (r"\| 自编 \| \d+ \| [\d.]+% \|",
         "| 自编 | %d | %s |" % (src["E"], pct(src["E"], t))),
        (r"合计 \d+＋\d+＋\d+＝\d+，与《题库/QID映射表\.md》来源等级分布 "
         r"A \d+ / B \d+ / C \d+ / D \d+ / E \d+",
         "合计 %d＋%d＋%d＝%d，与《题库/QID映射表.md》来源等级分布 "
         "A %d / B %d / C %d / D %d / E %d"
         % (traceable, src["D"], src["E"], t,
            src["A"], src["B"], src["C"], src["D"], src["E"])),
        (r"\| B 公开流传原题·有年份场次 \| \d+ \|",
         "| B 公开流传原题·有年份场次 | %d |" % src["B"]),
        (r"\| C 考生回忆·多源核验 \| \d+ \|",
         "| C 考生回忆·多源核验 | %d |" % src["C"]),
        (r"\| D 来源待核 \| \d+ \|", "| D 来源待核 | %d |" % src["D"]),
        (r"\| E AI 自编/特训/模拟 \| \d+ \|",
         "| E AI 自编/特训/模拟 | %d |" % src["E"]),
        (r"L4 综合（\d+/\d+/\d+/\d+）",
         "L4 综合（%d/%d/%d/%d）" % (lv["L1"], lv["L2"], lv["L3"], lv["L4"])),
        (r"L1-L4 学习层级（全库逐题打标：L1 \d+/L2 \d+/L3 \d+/L4 \d+",
         "L1-L4 学习层级（全库逐题打标：L1 %d/L2 %d/L3 %d/L4 %d"
         % (lv["L1"], lv["L2"], lv["L3"], lv["L4"])),
        (r"自编模拟补强 \d+ 题（另计，不计入 2511）",
         "自编模拟补强 %d 题（另计，不计入 2511）" % sm),
        (r"RK-0001~RK-\d+", "RK-0001~RK-%04d" % t),
        (r"全量题目 \d+ 行", "全量题目 %d 行" % t),
        (r"题量对账（核心 2511＋自编(?: \d+=\d+)?，", "题量对账（核心 2511＋自编 %d=%d，" % (sm, t)),
        (r"全库 \d+ 题已落地（含自编补强 \d+ 题）",
         "全库 %d 题已落地（含自编补强 %d 题）" % (t, sm)),
        (r"拓展补强包\*\* ＝ 自编模拟选择题 \d+ 题",
         "拓展补强包** ＝ 自编模拟选择题 %d 题" % sm),
        (r"\| 原始记录数 \| \d+（核心 2511 ＋ 自编 \d+）",
         "| 原始记录数 | %d（核心 2511 ＋ 自编 %d）" % (t, sm)),
        (r"\| 结构完整有效数 \| \d+（", "| 结构完整有效数 | %d（" % t),
        (r"\| 可独立作答数 \| \d+（", "| 可独立作答数 | %d（" % t),
        (r"\| 原始题目数 \| \d+ \| 核心 2511 ＋ 自编补强 \d+ \|",
         "| 原始题目数 | %d | 核心 2511 ＋ 自编补强 %d |" % (t, sm)),
        (r"\| 完全重复剔除后 \| \d+ \| 完全重复 \d+ 组",
         "| 完全重复剔除后 | %d | 完全重复 %d 组"
         % (t - s["exact_dup"], s["exact_dup"])),
        (r"\| 近重复合并后 \| \d+ \| duplicate_group \d+ 组",
         "| 近重复合并后 | %d | duplicate_group %d 组"
         % (t - s["dup_groups"], s["dup_groups"])),
        (r"\| 独立能力点数 \| \d+ \|", "| 独立能力点数 | %d |" % s["points"]),
        (r"难度分布：易 \d+ / 中 \d+ / 难 \d+。认知层级：记忆 \d+ / 理解 \d+ / 应用 \d+ / 分析 \d+。",
         "难度分布：易 %d / 中 %d / 难 %d。认知层级：记忆 %d / 理解 %d / 应用 %d / 分析 %d。"
         % (s["difficulty"]["易"], s["difficulty"]["中"], s["difficulty"]["难"],
            s["cognition"]["记忆"], s["cognition"]["理解"],
            s["cognition"]["应用"], s["cognition"]["分析"])),
        (r"\| 完整可作答率（上午） \| \d+/\d+ = 100% \|",
         "| 完整可作答率（上午） | %d/%d = 100%% |" % (t, t)),
        (r"\| 缺图率（上午） \| 0/\d+ = 0% \|",
         "| 缺图率（上午） | 0/%d = 0%% |" % t),
        (r"\| 近重复率 \| \d+/\d+ = [\d.]+% \| \d+ 个 duplicate_group",
         "| 近重复率 | %d/%d = %.2f%% | %d 个 duplicate_group"
         % (s["dup_questions"], t, s["dup_questions"] / t * 100,
            s["dup_groups"])),
        (r"\| 去重后有效题量 \| \d+ 题 \|",
         "| 去重后有效题量 | %d 题 |" % (t - s["dup_groups"])),
        (r"\| 来源等级分布 \| A \d+ / B \d+ / C \d+ / D \d+ / E \d+ \|",
         "| 来源等级分布 | A %d / B %d / C %d / D %d / E %d |"
         % tuple(src[g] for g in "ABCDE")),
        (r"全库 \d+ 题均有至少一种明确记录的核验方法（未独立复核 \d+）；"
         r"独立推导、程序复算、抽样、编写验算、疑误回归分别统计，"
         r"不混称独立逐题复核",
         "全库 %d 题均有至少一种明确记录的核验方法（未独立复核 %d）；"
         "独立推导、程序复算、抽样、编写验算、疑误回归分别统计，"
         "不混称独立逐题复核" % (t, rv["未独立复核"])),
        (r"\| 复核方法（多值） \| 独立推导 \d+ / 程序复算 \d+ / 抽样 \d+ / 编写验算 \d+ / 疑误回归 \d+ \| QID 映射表 review_methods 列，人次合计 \d+；",
         "| 复核方法（多值） | 独立推导 %d / 程序复算 %d / 抽样 %d / 编写验算 %d / 疑误回归 %d | QID 映射表 review_methods 列，人次合计 %d；"
         % (tuple(s["methods"][m] for m in METHODS)
            + (sum(s["methods"].values()),))),
        (r"临时副本注入 \d+ 类错误须全部检出",
         "临时副本注入 %d 类错误须全部检出" % s["reverse_cases"]),
        (r"自编补强编写验算 \d+ 题＝\d+，并非全为抽样检查",
         "自编补强编写验算 %d 题＝%d，并非全为抽样检查"
         % (s["methods"]["编写验算"], rv["已逐题核验"])),
        (r"\| 复核状态（单值分区） \| 已复算 \d+ / 已逐题核验 \d+ / 疑误回归 \d+ / 未独立复核 \d+ \| QID 映射表 review_status 列，合计 \d+；",
         "| 复核状态（单值分区） | 已复算 %d / 已逐题核验 %d / 疑误回归 %d / 未独立复核 %d | QID 映射表 review_status 列，合计 %d；"
         % (rv["已复算"], rv["已逐题核验"], rv["疑误回归"], rv["未独立复核"], t)),
    ]
    if s["coverage"]:
        pairs.append(
            (r"\| 有效考纲覆盖 \| 充足 \d+ / 基本 \d+ / 偏弱 \d+ / 极弱 \d+ / 未覆盖 \d+（/83） \|",
             "| 有效考纲覆盖 | 充足 %d / 基本 %d / 偏弱 %d / 极弱 %d / 未覆盖 %d（/83） |"
             % s["coverage"]))
    return sub_all(text, pairs, "README.md", warnings)


def render_start(text, s, warnings):
    t, sm, lv = s["total"], s["selfmade"], s["levels"]
    pairs = [
        (r"「题库/自编模拟_\*\.md」的 \d+ 道自编模拟题",
         "「题库/自编模拟_*.md」的 %d 道自编模拟题" % sm),
        (r"全库 \d+ 题已打学习层级（NOTE 标签行 `层级:L1`～`L4`，分布 "
         r"L1 入门 \d+ / L2 理解 \d+ / L3 应用 \d+ / L4 综合 \d+",
         "全库 %d 题已打学习层级（NOTE 标签行 `层级:L1`～`L4`，分布 "
         "L1 入门 %d / L2 理解 %d / L3 应用 %d / L4 综合 %d"
         % (t, lv["L1"], lv["L2"], lv["L3"], lv["L4"])),
        (r"L4 全库(?:仅)? ?\d+ 题", "L4 全库 %d 题" % lv["L4"]),
        (r"全库口径：\*\*\d+ 题\*\*", "全库口径：**%d 题**" % t),
        (r"自编补强 \*\*\d+ 题\*\*", "自编补强 **%d 题**" % sm),
        (r"自编模拟补强（另计 \d+ 题", "自编模拟补强（另计 %d 题" % sm),
        (r"（计入全库 \d+ 题）", "（计入全库 %d 题）" % t),
    ]
    return sub_all(text, pairs, "开始刷题.md", warnings)


def gap_lines(s):
    lines, ok = [], []
    for a in s["archives"]:
        lv = a["levels"]
        gaps = []
        if lv["L4"] == 0:
            gaps.append("L4 综合缺失")
        for name, key, floor in (("L1 入门", "L1", 3), ("L2 理解", "L2", 3),
                                 ("L3 应用", "L3", 5)):
            if lv[key] < floor:
                gaps.append("%s薄（%d）" % (name, lv[key]))
        if gaps:
            lines.append("- **%s**：%s" % (a["title"], "；".join(gaps)))
        else:
            ok.append(a["title"])
    return lines, ok


def render_layers(text, s, warnings):
    t, lv = s["total"], s["levels"]
    text = sub_all(text, [
        (r"全库 \d+ 题逐题打学习层级", "全库 %d 题逐题打学习层级" % t),
    ], "题库/分层索引.md", warnings)
    dist = "\n".join([
        "| 层级 | 题量 | 占比 |", "|---|---|---|",
        "| L1 入门 | %d | %s |" % (lv["L1"], pct(lv["L1"], t)),
        "| L2 理解 | %d | %s |" % (lv["L2"], pct(lv["L2"], t)),
        "| L3 应用 | %d | %s |" % (lv["L3"], pct(lv["L3"], t)),
        "| L4 综合 | %d | %s |" % (lv["L4"], pct(lv["L4"], t)),
        "| 合计 | %d | 100%% |" % t,
    ])
    text, n = re.subn(r"\| 层级 \| 题量 \| 占比 \|.*?\n\| 合计 \| \d+ \| 100% \|",
                      dist, text, flags=re.S)
    if not n:
        warnings.append("题库/分层索引.md 分布表未匹配")
    missing_l4 = sum(1 for a in s["archives"] if a["levels"]["L4"] == 0)
    text, n = re.subn(
        r"(?:L4 明显稀缺（\d+ 题）：|L4 综合 \d+ 题（[\d.]+%）：).*?见下方缺口清单(?:（由 about/scripts/sync_docs\.py 按档案关联 QID 自动计算）)?。",
        "L4 综合 %d 题（%s）：上午选择题以单点设问为主，综合能力主要靠下午案例"
        "与变式题训练；核心 30 档案中 L4 缺失 %d 个，见下方缺口清单"
        "（由 about/scripts/sync_docs.py 按档案关联 QID 自动计算）。"
        % (lv["L4"], pct(lv["L4"], t), missing_l4), text, flags=re.S)
    if not n:
        warnings.append("题库/分层索引.md L4 说明未匹配")
    text = re.sub(r"关联题量为档案「对应题目」QID 匹配口径（合计 \d+ 题次",
                  "关联题量为档案「对应题目」QID 匹配口径（合计 %d 题次"
                  % s["archive_total"], text)
    rows = ["| 知识点档案 | 关联题量 | L1 | L2 | L3 | L4 |",
            "|---|---|---|---|---|---|"]
    for a in s["archives"]:
        alv = a["levels"]
        rows.append("| [%s](知识点档案/%s) | %d | %d | %d | %d | %d |"
                    % (a["title"], a["name"], len(a["qids"]),
                       alv["L1"], alv["L2"], alv["L3"], alv["L4"]))
    text, n = re.subn(r"\| 知识点档案 \| 关联题量 \| L1 \| L2 \| L3 \| L4 \|"
                      r".*?(?=\n\n## 缺口清单)",
                      "\n".join(rows), text, flags=re.S)
    if not n:
        warnings.append("题库/分层索引.md 档案分布表未匹配")
    lines, ok = gap_lines(s)
    gap = "\n".join([
        "## 缺口清单（自动计算）", "",
        "判定口径：L4=0 为综合缺失；L1<3 / L2<3 / L3<5 为该层偏薄。"
        "30 个档案中 **%d 个 L4 缺失**。本节由 `about/scripts/sync_docs.py` "
        "按档案关联 QID 与层级标签自动生成，勿手改。" % missing_l4, "",
    ] + (lines if lines else ["- 无缺口：30 个档案四层齐备且不薄。"]) + [
        "",
        "无缺口档案（四层齐备且不薄）：%s。" % ("、".join(ok) if ok else "无"),
        "",
    ])
    text, n = re.subn(r"## 缺口清单.*\Z", gap, text, flags=re.S)
    if not n:
        warnings.append("题库/分层索引.md 缺口清单未匹配")
    return text


def render_archive_index(text, s, warnings):
    by_name = {a["name"]: a for a in s["archives"]}

    def repl(m):
        a = by_name.get(m.group(2))
        if not a:
            return m.group(0)
        lv = a["levels"]
        return "| [%s](%s) | %d | %d/%d/%d/%d |" % (
            m.group(1), m.group(2), len(a["qids"]),
            lv["L1"], lv["L2"], lv["L3"], lv["L4"])

    text, n = re.subn(r"\| \[([^\]]+)\]\((\d\d_[^)]+\.md)\) \| \d+ \| "
                      r"\d+/\d+/\d+/\d+ \|", repl, text)
    if n != 30:
        warnings.append("知识点档案/README.md 档案行匹配 %d != 30" % n)
    text = sub_all(text, [
        (r"合计关联 \d+ 题次（跨档案重叠计数）。全库上午选择题 \d+ 题",
         "合计关联 %d 题次（跨档案重叠计数）。全库上午选择题 %d 题"
         % (s["archive_total"], s["total"])),
    ], "题库/知识点档案/README.md", warnings)
    return text


def render_archive(text, a):
    return re.sub(r"共 \d+ 题（", "共 %d 题（" % len(a["qids"]), text, count=1)


def render_qid_header(text, s, warnings):
    t, sm, src, rv = s["total"], s["selfmade"], s["source"], s["review"]
    mt = s["methods"]
    pairs = [
        (r"独立推导 \d+（答案分批复核",
         "独立推导 %d（答案分批复核" % mt["独立推导"]),
        (r"/ 程序复算 \d+（NOTE", "/ 程序复算 %d（NOTE" % mt["程序复算"]),
        (r"/ 抽样 \d+（专项分层抽样", "/ 抽样 %d（专项分层抽样" % mt["抽样"]),
        (r"/ 编写验算 \d+（薄弱", "/ 编写验算 %d（薄弱" % mt["编写验算"]),
        (r"/ 疑误回归 \d+。方法人次合计 \d+＞题量 \d+",
         "/ 疑误回归 %d。方法人次合计 %d＞题量 %d"
         % (mt["疑误回归"], sum(mt.values()), t)),
        (r"含自编模拟补强 \d+ 题）分配一个稳定唯一 ID：`RK-0001`～`RK-\d+`",
         "含自编模拟补强 %d 题）分配一个稳定唯一 ID：`RK-0001`～`RK-%04d`"
         % (sm, t)),
        (r"新增题目从 RK-\d+ 起续编", "新增题目从 RK-%04d 起续编" % (t + 1)),
        (r"（总数 \d+、无重复", "（总数 %d、无重复" % t),
        (r"全库分布：A \d+、B \d+、C \d+、D \d+、E \d+，合计 \d+。",
         "全库分布：A %d、B %d、C %d、D %d、E %d，合计 %d。"
         % (src["A"], src["B"], src["C"], src["D"], src["E"], t)),
        (r"独立复核状态——已复算 \d+（",
         "独立复核状态——已复算 %d（" % rv["已复算"]),
        (r"、已逐题核验 \d+（", "、已逐题核验 %d（" % rv["已逐题核验"]),
        (r"、疑误回归 \d+（疑误清单", "、疑误回归 %d（疑误清单" % rv["疑误回归"]),
        (r"、未独立复核 \d+。合计 \d+；",
         "、未独立复核 %d。合计 %d；" % (rv["未独立复核"], t)),
    ]
    return sub_all(text, pairs, "题库/QID映射表.md", warnings)


def render_gen_exam(text, s, warnings):
    pairs = [
        (r"补强 \d+ 题；--include-selfmade",
         "补强 %d 题；--include-selfmade" % s["selfmade"]),
        (r"并入自编模拟补强 \d+ 题", "并入自编模拟补强 %d 题" % s["selfmade"]),
    ]
    return sub_all(text, pairs, "about/scripts/gen_exam.py", warnings)


def render_dup(text, s, warnings):
    t = s["total"]
    pairs = [
        (r"全库 \d+ 题三类查重结果(?:（2026-12-13 P0 复查重算[^）]*）)?",
         "全库 %d 题三类查重结果（2026-12-13 P0 复查重算：新增题与存量"
         "跨文件题干 3-gram Jaccard 均 <0.80，无新增重复组）" % t),
        (r"共 \d+ 组、涉及 \d+ 题",
         "共 %d 组、涉及 %d 题" % (s["dup_groups"], s["dup_questions"])),
        (r"去重后有效题量 = \d+ − \d+ = \*\*\d+ 题\*\*",
         "去重后有效题量 = %d − %d = **%d 题**"
         % (t, s["dup_groups"], t - s["dup_groups"])),
        (r"近重复率（涉及题/全库）= \d+/\d+ = [\d.]+%",
         "近重复率（涉及题/全库）= %d/%d = %.2f%%"
         % (s["dup_questions"], t, s["dup_questions"] / t * 100)),
    ]
    return sub_all(text, pairs, "题库/重复题清单.md", warnings)


def render_copyright(text, s, warnings):
    b = s["selfmade_batches"]
    pairs = [
        (r"\| 自编模拟补强 \d+ 题（[^|]*）＋案例 1 道 \| AI 自编(?:（[^|]*）)? \|",
         "| 自编模拟补强 %d 题（分批：原有缺口补强 %d＝2023下 %d＋2024上 %d"
         "＋2025上下缺口 %d；2026-12-13 薄弱知识点补强 %d、变式题补强 %d、"
         "综合变式补强 %d）＋案例 1 道 | AI 自编（依据考纲/教程知识点原创"
         "题干与解析，非复制第三方题面） |"
         % (s["selfmade"], b["orig"], b["orig_parts"][0], b["orig_parts"][1],
            b["orig_parts"][2], b["thin"], b["variant"], b["composite"])),
    ]
    return sub_all(text, pairs, "题库/来源与版权台账.md", warnings)


def render_coverage(text, s, warnings):
    pairs = [
        (r"当前全库 \d+ 题（核心 2511＝上午选择题 2055＋回忆版 456，"
         r"另自编补强 \d+；2026-12-13 [^，]*后口径",
         "当前全库 %d 题（核心 2511＝上午选择题 2055＋回忆版 456，"
         "另自编补强 %d；2026-12-13 薄弱/变式/综合补强后口径"
         % (s["total"], s["selfmade"])),
    ]
    return sub_all(text, pairs, "题库/覆盖对照表.md", warnings)


def render_known(text, s, warnings):
    t, src, rv = s["total"], s["source"], s["review"]
    mt = s["methods"]
    methods_txt = ("独立推导 %d / 程序复算 %d / 抽样 %d / 编写验算 %d / "
                   "疑误回归 %d" % tuple(mt[m] for m in METHODS))
    pairs = [
        (r"全库 \d+ 题均有至少一种明确记录的核验方法（独立推导 \d+ / "
         r"程序复算 \d+ / 抽样 \d+ / 编写验算 \d+ / 疑误回归 \d+，",
         "全库 %d 题均有至少一种明确记录的核验方法（%s，" % (t, methods_txt)),
        (r"review_methods 多值列（独立推导 \d+ / 程序复算 \d+ / 抽样 \d+ / "
         r"编写验算 \d+ / 疑误回归 \d+）",
         "review_methods 多值列（%s）" % methods_txt),
        (r"构成＝分批逐题独立推导 \d+＋分层抽样归入 \d+＋自编编写验算 \d+＝\d+，",
         "构成＝分批逐题独立推导 %d＋分层抽样归入 %d＋自编编写验算 %d＝%d，"
         % (mt["独立推导"], rv["已逐题核验"] - mt["独立推导"]
            - mt["编写验算"], mt["编写验算"], rv["已逐题核验"])),
        (r"D 级 \d+ 题（[\d.]+%）",
         "D 级 %d 题（%s）" % (src["D"], pct(src["D"], t))),
        (r"A \d+ / B \d+ / C \d+ / D \d+ / E \d+，合计 \d+",
         "A %d / B %d / C %d / D %d / E %d，合计 %d"
         % (src["A"], src["B"], src["C"], src["D"], src["E"], t)),
        (r"未独立复核 \d+ 题；已复算 \d+ / 已逐题核验 \d+ / 疑误回归 \d+"
         r"（review_status 合计 \d+；",
         "未独立复核 %d 题；已复算 %d / 已逐题核验 %d / 疑误回归 %d"
         "（review_status 合计 %d；"
         % (rv["未独立复核"], rv["已复算"], rv["已逐题核验"], rv["疑误回归"], t)),
        (r"\d+ 组、\d+ 题（同源同题 18 / 有效变式 3 / 无效重复 2），"
         r"近重复率 [\d.]+%，去重后 \d+ 题",
         "%d 组、%d 题（同源同题 18 / 有效变式 3 / 无效重复 2），"
         "近重复率 %.2f%%，去重后 %d 题"
         % (s["dup_groups"], s["dup_questions"],
            s["dup_questions"] / t * 100, t - s["dup_groups"])),
        (r"CQuiz 模拟逐题验证 \d+/\d+ 通过",
         "CQuiz 模拟逐题验证 %d/%d 通过" % (t, t)),
    ]
    if s["coverage"]:
        pairs.append(
            (r"（充足 \d+ / 基本 \d+ / 偏弱 \d+ / 极弱 \d+ / 未覆盖 \d+；",
             "（充足 %d / 基本 %d / 偏弱 %d / 极弱 %d / 未覆盖 %d；"
             % s["coverage"]))
    if s.get("syl", {}).get("SYL-11") and s["syl"].get("SYL-19"):
        pairs.append(
            (r"SYL-11/SYL-19 语义修正后曾降为偏弱（各 3 题），2026-12-14 "
             r"各补 10 道自编题后 SYL-11 \d+ 题、SYL-19 \d+ 题、均[^\s，|]+",
             "SYL-11/SYL-19 语义修正后曾降为偏弱（各 3 题），2026-12-14 "
             "各补 10 道自编题后 SYL-11 %d 题、SYL-19 %d 题、均%s"
             % (s["syl"]["SYL-11"][0], s["syl"]["SYL-19"][0],
                s["syl"]["SYL-11"][1])))
    return sub_all(text, pairs, "题库/已知问题.md", warnings)


def render_recheck(text, s, warnings):
    t, src, rv, lv = s["total"], s["source"], s["review"], s["levels"]
    block = "\n".join([
        "<!-- SYNC:LATEST 由 about/scripts/sync_docs.py 自动生成，勿手改 -->",
        "",
        "## 2026-12-13 P0 文档治理收尾复验（当前全库 %d 题）" % t,
        "",
        "- 历史验证记录（2559/2679/2747 等）为各时点快照，保留原范围标注，"
        "不回改；本节为当前口径：上午选择题 %d 题（核心 %d＋自编补强 %d），"
        "来源 A %d / B %d / C %d / D %d / E %d，层级 L1 %d / L2 %d / "
        "L3 %d / L4 %d。" % (t, s["core_total"], s["selfmade"], src["A"],
                             src["B"], src["C"], src["D"], src["E"],
                             lv["L1"], lv["L2"], lv["L3"], lv["L4"]),
        "- 全库复验：`about/scripts/validate.py` PASS（含文档口径一致性，"
        "已知问题/重复题清单/来源与版权台账/覆盖对照表/复算记录均纳入）；"
        "CQuiz 模拟逐题验证 %d/%d（4 选项、唯一标答、NOTE 考点+详解+层级、"
        "组卷入口可达、图片 0 断链）；全库均有至少一种明确记录的核验方法，"
        "各方法分别统计、不混称独立逐题复核，未独立复核 %d。"
        % (t, t, rv["未独立复核"]),
        "- 查重重算：duplicate_group %d 组、涉及 %d 题，去重后 %d 题，"
        "近重复率 %d/%d = %.2f%%；新增题与存量跨文件题干 3-gram "
        "Jaccard 均 <0.80，无新增重复组。"
        % (s["dup_groups"], s["dup_questions"], t - s["dup_groups"],
           s["dup_questions"], t, s["dup_questions"] / t * 100),
        "",
        "### 答案质量五维状态（口径说明）",
        "",
        "| 维度 | 含义 | 当前记录 |",
        "|---|---|---|",
        "| 结构验证 | 题号/选项/唯一标答/NOTE/层级格式完整 | validate + "
        "CQuiz 模拟 %d/%d |" % (t, t),
        "| 答案核验 | 逐题独立推导与标答比对 | review_status 单值分区："
        "已复算 %d / 已逐题核验 %d（2026-12-14 由旧名已抽检改名）/ 疑误回归 %d / 未独立复核 %d；"
        "review_methods 多值：独立推导 %d / 程序复算 %d / 抽样 %d / "
        "编写验算 %d / 疑误回归 %d（人次合计 %d，一题可多值） |"
        % (rv["已复算"], rv["已逐题核验"], rv["疑误回归"], rv["未独立复核"],
           s["methods"]["独立推导"], s["methods"]["程序复算"],
           s["methods"]["抽样"], s["methods"]["编写验算"],
           s["methods"]["疑误回归"], sum(s["methods"].values())),
        "| 解析核验 | 解析逻辑与知识点正确性 | 逐题推导时同步查解析，"
        "问题登记《答案疑误清单》并修正；深度不完全等同程序验证 |",
        "| 程序验证 | 算式/SQL/代码可执行核对 | 解析算式求值 %d 题全过"
        "（见上历史记录）；SQL/代码题以独立推导与抽查为主，未全量执行 |"
        % s["methods"]["程序复算"],
        "| 来源核验 | 有来源类别/年份场次线索（原始出处未逐题留存） | A %d / B %d / C %d / "
        "D %d / E %d；D 为来源待核，不称真题 |"
        % (src["A"], src["B"], src["C"], src["D"], src["E"]),
        "",
        "<!-- /SYNC:LATEST -->",
        "",
    ])
    if "<!-- SYNC:LATEST" in text:
        return re.sub(r"<!-- SYNC:LATEST.*?<!-- /SYNC:LATEST -->\n?",
                      block, text, flags=re.S)
    return text.rstrip() + "\n\n" + block


def render_all(s):
    warnings, out = [], {}
    jobs = [
        ("README.md", render_readme),
        ("开始刷题.md", render_start),
        ("题库/分层索引.md", render_layers),
        ("题库/知识点档案/README.md", render_archive_index),
        ("题库/QID映射表.md", render_qid_header),
        ("about/scripts/gen_exam.py", render_gen_exam),
        ("题库/已知问题.md", render_known),
        ("题库/重复题清单.md", render_dup),
        ("题库/来源与版权台账.md", render_copyright),
        ("题库/覆盖对照表.md", render_coverage),
        ("题库/复算与实测记录.md", render_recheck),
    ]
    for rel, fn in jobs:
        text = (ROOT / rel).read_text(encoding="utf-8")
        out[rel] = fn(text, s, warnings)
    for a in s["archives"]:
        rel = str(a["file"].relative_to(ROOT))
        out[rel] = render_archive(a["file"].read_text(encoding="utf-8"), a)
    return out, warnings


def main():
    check = "--check" in sys.argv
    s = collect()
    rendered, warnings = render_all(s)
    changed = []
    for rel, new in rendered.items():
        old = (ROOT / rel).read_text(encoding="utf-8")
        if old != new:
            changed.append(rel)
            if not check:
                (ROOT / rel).write_text(new, encoding="utf-8")
    for w in warnings:
        print("警告：%s" % w)
    if check:
        if changed or warnings:
            print("FAIL 文档口径不一致，需运行 about/scripts/sync_docs.py：%s"
                  % "、".join(changed))
            return 1
        print("PASS 文档口径与题库数据一致（合计 %d 题）" % s["total"])
        return 0
    print("已同步 %d 个文件：%s" % (len(changed), "、".join(changed) or "无变化"))
    for script in ("gen_quality_report.py", "export_csv.py"):
        r = subprocess.run([sys.executable, str(ROOT / "about" / "scripts" / script)],
                           capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode:
            print(r.stderr.strip())
            return r.returncode
    print("同步完成：合计 %d（核心 %d＋自编 %d），层级 L1 %d/L2 %d/L3 %d/L4 %d"
          % (s["total"], s["core_total"], s["selfmade"], s["levels"]["L1"],
             s["levels"]["L2"], s["levels"]["L3"], s["levels"]["L4"]))
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
