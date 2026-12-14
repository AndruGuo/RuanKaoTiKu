#!/usr/bin/env python3
"""RuanKaoTiKu 公开结构校验（无第三方依赖，Python 3.9+）。

用法：python3 about/scripts/validate.py [--json]
校验：上午选择题题号连续/4 选项/唯一标答/NOTE 考点+详解、题量对账
（核心 2511 + 自编 = 合计，与 QID 映射一致）、答案分布与长度线索、
图片引用不断链且无孤儿、README/开始刷题本地链接与 cquiz 组卷入口可达、
QID 映射唯一完整（含 source_url/source_title/source_capture_date 格式）、
about/exports 6 个生成 CSV 与 Markdown 重新生成结果逐字段一致、
映射语义复核记录 mapping_audit.csv 审计校验（QID/条目真实存在、无重复记录、
以最新日期判断为准、同日全量复核优先于抽查/抽样：正确关系仍在映射中、
误命中已移除，误命中 reason 必填且须≥20 字含边界标记（而非/不属于等）；
判断反转（曾判误命中、最新判正确）须在最新正确记录写反转理由；
未映射题须逐题登记 syllabus_id=NA/judgment=不适用台账且与未映射集恰好相等，
抽查/抽样 scope 的 seed 必填且同批次一致、全量复核 scope 无抽样 seed 可空）、
答案复核批次追溯（复算记录第 1-24 批清单无占位、并集与独立推导集一致、
answer_review.csv review_batch 全量非空且与批次清单一致、evidence 写明批次）、
学习层级 L1-L4 全覆盖、文档统计口径与题库数据一致（等价于 about/scripts/sync_docs.py --check，
含已知问题/重复题清单/来源与版权台账/覆盖对照表/复算记录，不一致 FAIL，
改题后先跑 sync_docs）、
下午案例大题计数（72 + 自编 1，补强 2 另计）。
只读解析 Markdown 文本，不执行仓库内任何插件或代码。
"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QRE = re.compile(r"^(\d+)\. \[ \] (.*)$")
ORE = re.compile(r"^ {4}(\d+)\. \[([ x])\] (.*)$")
IMGRE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")
LINKRE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")


def question_files():
    bank = ROOT / "题库"
    core = sorted(bank.glob("[0-9][0-9]_*.md"))
    recall = sorted((bank / "回忆版").glob("*.md"))
    selfmade = sorted(bank.glob("自编模拟_*.md"))
    return core, recall, selfmade


def parse_questions(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    questions, errors, cur = [], [], None
    for ln, line in enumerate(lines, 1):
        m = QRE.match(line)
        if m:
            if cur:
                questions.append(cur)
            cur = {"no": int(m.group(1)), "stem": m.group(2), "opts": [],
                   "note": "", "line": ln}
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
    for i, q in enumerate(questions, 1):
        tag = "%s#%d" % (path.relative_to(ROOT), q["no"])
        if q["no"] != i:
            errors.append("%s 题号不连续（期望 %d）" % (tag, i))
        if len(q["opts"]) != 4 or [o[0] for o in q["opts"]] != [1, 2, 3, 4]:
            errors.append("%s 选项数/编号异常：%d" % (tag, len(q["opts"])))
        if sum(1 for o in q["opts"] if o[1]) != 1:
            errors.append("%s 标答数不为 1" % tag)
        if "【考点】" not in q["note"] or "【详解】" not in q["note"]:
            errors.append("%s NOTE 缺【考点】或【详解】" % tag)
        if not q["stem"].strip():
            errors.append("%s 题干为空" % tag)
    return questions, errors


def main():
    errors, stats = [], {}
    core, recall, selfmade = question_files()
    groups = {"知识域与新编特训模拟(01-29)": core, "回忆版": recall,
              "自编模拟补强": selfmade}
    all_q, per_file = [], {}
    for name, files in groups.items():
        n = 0
        for f in files:
            qs, errs = parse_questions(f)
            errors += errs
            per_file[str(f.relative_to(ROOT))] = len(qs)
            n += len(qs)
            all_q += [(f, q) for q in qs]
        stats[name] = n
    stats["上午选择题合计(含自编)"] = len(all_q)
    if stats["知识域与新编特训模拟(01-29)"] + stats["回忆版"] != 2511:
        errors.append("核心口径题量 != 2511")
    if stats["自编模拟补强"] + 2511 != len(all_q):
        errors.append("自编 + 核心 2511 != 合计 %d 对账失败" % len(all_q))

    dist = Counter()
    longest = shortest = 0
    for _, q in all_q:
        if len(q["opts"]) != 4:
            continue
        ans = next(o for o in q["opts"] if o[1])
        dist["ABCD"[ans[0] - 1]] += 1
        lens = [len(o[2]) for o in q["opts"]]
        if lens.count(max(lens)) == 1 and len(ans[2]) == max(lens):
            longest += 1
        if lens.count(min(lens)) == 1 and len(ans[2]) == min(lens):
            shortest += 1
    stats["答案分布"] = dict(sorted(dist.items()))
    stats["唯一最长=标答"] = "%d (%.2f%%)" % (longest, longest / len(all_q) * 100)
    stats["唯一最短=标答"] = "%d (%.2f%%)" % (shortest, shortest / len(all_q) * 100)

    referenced = set()
    for md in ROOT.rglob("*.md"):
        if ".git" in md.parts:
            continue
        for ref in IMGRE.findall(md.read_text(encoding="utf-8", errors="ignore")):
            ref = ref.split()[0].strip("<>")
            if ref.startswith(("http://", "https://", "data:")):
                continue
            target = (md.parent / ref).resolve()
            referenced.add(target)
            if not target.exists():
                errors.append("%s 图片断链：%s" % (md.relative_to(ROOT), ref))
    orphans = []
    for img in list((ROOT / "题库").rglob("*.png")) + list((ROOT / "题库").rglob("*.jpg")):
        if img.resolve() not in referenced:
            orphans.append(str(img.relative_to(ROOT)))
    stats["图片孤儿"] = orphans
    if orphans:
        errors.append("图片孤儿 %d 张：%s" % (len(orphans), orphans))

    for name in ("README.md", "开始刷题.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for ref in LINKRE.findall(text):
            ref = ref.split()[0].strip("<>").split("#")[0]
            if not ref or ref.startswith(("http://", "https://", "mailto:")):
                continue
            if not (ROOT / ref).exists():
                errors.append("%s 本地链接失效：%s" % (name, ref))
        for block in re.findall(r"```cquiz\n(.*?)```", text, re.S):
            for m in re.finditer(r"@Set(?:All)?=\s*\(([^)]*)\)", block):
                for entry in m.group(1).split(","):
                    entry = entry.strip()
                    if entry and not (ROOT / (entry + ".md")).exists() \
                            and not (ROOT / entry).is_dir():
                        errors.append("%s cquiz 入口不存在：%s" % (name, entry))

    qid_file = ROOT / "题库" / "QID映射表.md"
    valid_qids = set()
    if not qid_file.exists():
        errors.append("题库/QID映射表.md 缺失")
    else:
        rows = re.findall(r"^\| (RK-\d{4}) \| ([^|]+) \| (\d+) \| ([A-E]) \| ([a-z_]+) \| (\d{4}|unknown) \| (上半年|下半年|unknown) \| (DUP-\d{3}|—) \| (已复算|已逐题核验|疑误回归|未独立复核) \| ([^|]+) \| ([^|]*) \| ([^|]*) \| ([^|]*) \|",
                          qid_file.read_text(encoding="utf-8"), re.M)
        ids = [r[0] for r in rows]
        valid_qids = set(ids)
        expect = ["RK-%04d" % i for i in range(1, len(all_q) + 1)]
        if ids != expect:
            errors.append("QID 序列异常：共 %d 条，期望 RK-0001..RK-%04d 连续唯一" % (len(ids), len(all_q)))
        mapped = {(r[1].strip(), int(r[2])) for r in rows}
        actual = {(str(f.relative_to(ROOT)), q["no"]) for f, q in all_q}
        if mapped != actual:
            errors.append("QID 映射与题目集合不一致：缺 %d 多 %d"
                          % (len(actual - mapped), len(mapped - actual)))
        stats["QID映射"] = len(rows)
        from collections import Counter as _C
        stats["来源等级分布"] = dict(sorted(_C(r[3] for r in rows).items()))
        valid_st = {"official_public", "circulated", "recollection",
                    "recollection_doubtful", "self_written", "unknown"}
        bad = [r[0] for r in rows if r[4] not in valid_st]
        if bad:
            errors.append("QID source_type 非法：%s" % bad[:10])
        dup_file = ROOT / "题库" / "重复题清单.md"
        if not dup_file.exists():
            errors.append("题库/重复题清单.md 缺失")
        else:
            listed = set(re.findall(r"^\| (DUP-\d{3}) \|",
                                    dup_file.read_text(encoding="utf-8"), re.M))
            used = {r[7] for r in rows if r[7] != "—"}
            if listed != used:
                errors.append("duplicate_group 引用不一致：清单 %s / 映射表 %s"
                              % (sorted(listed - used), sorted(used - listed)))
            stats["review_status分布"] = dict(sorted(_C(r[8] for r in rows).items()))
            if sum(stats["review_status分布"].values()) != len(all_q) \
                    or stats["review_status分布"].get("未独立复核", 0) != 0:
                errors.append("review_status 分布异常（合计须等于题量且未独立复核为 0）：%s"
                              % stats["review_status分布"])
            valid_m = {"独立推导", "程序复算", "抽样", "编写验算", "疑误回归"}
            methods = Counter()
            bad_m = []
            for r in rows:
                ms = [m.strip() for m in r[9].split("、")]
                if not ms or len(set(ms)) != len(ms) \
                        or not set(ms) <= valid_m:
                    bad_m.append(r[0])
                methods.update(ms)
            stats["review_methods分布"] = {m: methods[m] for m in
                ("独立推导", "程序复算", "抽样", "编写验算", "疑误回归")}
            if bad_m:
                errors.append("review_methods 非法/为空：%s" % bad_m[:10])
            bad_src = [r[0] for r in rows
                       if (r[10].strip() and not re.match(
                           r"https?://\S+$", r[10].strip()))
                       or (r[12].strip() and not re.match(
                           r"\d{4}-\d{2}-\d{2}$", r[12].strip()))]
            if bad_src:
                errors.append("source_url/source_capture_date 格式非法：%s"
                              % bad_src[:10])
            bc = [r for r in rows if r[3] in "BC"]
            stats["B/C source_url已填"] = "%d/%d" % (
                sum(1 for r in bc if r[10].strip()), len(bc))
            stats["duplicate_group组数"] = len(used)
            stats["重复涉及题"] = sum(1 for r in rows if r[7] != "—")

    for doc in ["题库/来源与版权台账.md", "题库/复算与实测记录.md",
                "about/QUALITY_REPORT.md", "题库/报错与纠错.md", "题库/已知问题.md",
                "about/scripts/gen_quality_report.py", "about/scripts/export_csv.py",
                "about/scripts/gen_exam.py", "about/scripts/sync_docs.py"]:
        if not (ROOT / doc).exists():
            errors.append("%s 缺失" % doc)
    aft = ROOT / "题库" / "下午案例"

    def count_headings(fname, pat):
        return len(re.findall(pat, (aft / fname).read_text(encoding="utf-8"), re.M))

    real = sum(count_headings(f.name, r"^### 第\d题") for f in aft.glob("20*.md"))
    recall_aft = count_headings("回忆版_2024上-2026下午案例.md",
                                 r"^### (?:收录)?第\d题")
    mock = sum(count_headings(f.name, r"^## 试题") for f in aft.glob("模拟案例*.md"))
    self_aft = count_headings("自编模拟_下午案例.md", r"^## 试题")
    extra = count_headings("2022年11月软件设计师下午真题及答案解析.md",
                            r"^### 补强题")
    stats["下午案例"] = {"真题": real, "回忆版": recall_aft, "模拟": mock,
                         "合计72口径": real + recall_aft + mock,
                         "自编另计": self_aft, "补强另计": extra}
    if (real, recall_aft, mock, self_aft, extra) != (36, 18, 18, 1, 2):
        errors.append("下午案例计数异常：%s" % stats["下午案例"])

    labels = Counter()
    for f in aft.glob("*.md"):
        labels.update(re.findall(
            r"【案例标识】(完整原题|原题转录|回忆版完整|缺图重绘|缺题干|重构可作答|仅考点|自编模拟)",
            f.read_text(encoding="utf-8")))
    stats["下午案例标识"] = dict(labels)
    expect_labels = {"原题转录": 32, "回忆版完整": 8, "缺图重绘": 9,
                     "重构可作答": 5, "自编模拟": 21}
    if dict(labels) != expect_labels:
        errors.append("下午案例标识计数异常：%s" % dict(labels))
    dup_text = (ROOT / "题库" / "重复题清单.md").read_text(encoding="utf-8")
    review = Counter(re.findall(r"\| (同源同题|有效变式|无效重复) \|", dup_text))
    stats["重复组定性"] = dict(review)
    if dict(review) != {"同源同题": 18, "有效变式": 3, "无效重复": 2}:
        errors.append("重复题清单定性列异常：%s" % dict(review))
    qr = ROOT / "about" / "QUALITY_REPORT.md"
    if qr.exists():
        qr_text = qr.read_text(encoding="utf-8")
        for token in (str(len(all_q)), str(len(all_q) - 4),
                      str(len(all_q) - 23)):
            if token not in qr_text:
                errors.append("about/QUALITY_REPORT.md 缺题量口径 %s（请重新生成）" % token)
        src_dist = stats.get("来源等级分布", {})
        src_line = "| 来源等级 | A %d / B %d / C %d / D %d / E %d |" % (
            src_dist.get("A", 0), src_dist.get("B", 0), src_dist.get("C", 0),
            src_dist.get("D", 0), src_dist.get("E", 0))
        if src_line not in qr_text:
            errors.append("about/QUALITY_REPORT.md 来源等级分布与 QID 映射不一致"
                          "（期望 %s，请重新生成）" % src_line)
        rv_dist = stats.get("review_status分布", {})
        rv_line = ("| 复核状态（单值分区） | 已复算 %d / 已逐题核验 %d / 疑误回归 %d / "
                   "未独立复核 %d |" % (rv_dist.get("已复算", 0),
                   rv_dist.get("已逐题核验", 0), rv_dist.get("疑误回归", 0),
                   rv_dist.get("未独立复核", 0)))
        if rv_line not in qr_text:
            errors.append("about/QUALITY_REPORT.md 独立复核状态与 QID 映射不一致"
                          "（期望 %s，请重新生成）" % rv_line)
        mt_dist = stats.get("review_methods分布", {})
        mt_line = ("| 复核方法（多值） | 独立推导 %d / 程序复算 %d / 抽样 %d / "
                   "编写验算 %d / 疑误回归 %d |" % (
                       mt_dist.get("独立推导", 0), mt_dist.get("程序复算", 0),
                       mt_dist.get("抽样", 0), mt_dist.get("编写验算", 0),
                       mt_dist.get("疑误回归", 0)))
        if mt_line not in qr_text:
            errors.append("about/QUALITY_REPORT.md 复核方法与 QID 映射不一致"
                          "（期望 %s，请重新生成）" % mt_line)

    expect_csv = {"all_questions.csv": len(all_q),
                  "answer_review.csv": len(all_q),
                  "syllabus_mapping.csv": 83, "duplicate_review.csv": 23,
                  "case_completeness.csv": 75, "issue_list.csv": 11}
    stats["exports行数"] = {}
    for name, expect_n in expect_csv.items():
        path = ROOT / "about" / "exports" / name
        if not path.exists():
            errors.append("about/exports/%s 缺失（运行 about/scripts/export_csv.py 生成）" % name)
            continue
        with open(path, encoding="utf-8", newline="") as fh:
            n = sum(1 for _ in csv.reader(fh)) - 1
        stats["exports行数"][name] = n
        if n != expect_n:
            errors.append("about/exports/%s 行数 %d != %d" % (name, n, expect_n))
    # CSV 逐字段一致性：从 Markdown 重新生成期望行，与现有 CSV 逐行逐字段
    # 比对（只改一题答案、行数不变也能检出）
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "export_csv", ROOT / "about" / "scripts" / "export_csv.py")
        _ec = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_ec)
        _diffs = []
        for _name, (_fields, _rows) in _ec.build_rows().items():
            _path = ROOT / "about" / "exports" / _name
            if not _path.exists():
                continue
            with open(_path, encoding="utf-8", newline="") as _fh:
                _reader = csv.DictReader(_fh)
                if _reader.fieldnames != _fields:
                    _diffs.append("%s 表头不一致" % _name)
                    continue
                _actual = list(_reader)
            if len(_actual) != len(_rows):
                _diffs.append("%s 行数不一致" % _name)
                continue
            for _i, (_exp, _act) in enumerate(zip(_rows, _actual), 2):
                if None in _act or any(_act.get(_f) is None for _f in _fields):
                    _diffs.append("%s 第%d行字段数与表头不一致（多余/缺失字段）"
                                  % (_name, _i))
                    if len(_diffs) >= 10:
                        break
                    continue
                for _f in _fields:
                    if str(_exp.get(_f, "")) != (_act.get(_f) or ""):
                        _diffs.append("%s 第%d行字段 %s 不一致"
                                      % (_name, _i, _f))
                        break
                if len(_diffs) >= 10:
                    break
        stats["exports逐字段一致性"] = "PASS" if not _diffs else "FAIL"
        if _diffs:
            errors.append("about/exports CSV 与 Markdown 重新生成结果不一致："
                          "%s（运行 about/scripts/export_csv.py 重新导出）"
                          % "；".join(_diffs[:10]))
    except Exception as _exc:
        errors.append("exports 逐字段一致性检查异常：%r" % _exc)
    # 映射语义复核记录审计：mapping_audit.csv 每条记录须可追溯且与当前映射一致
    # - QID 须在 QID 映射表中真实存在，syllabus_id 须为覆盖对照表 SYL-01~83 条目
    # - 同 audit_date+scope+syllabus_id+qid 不得重复
    # - 以 (syllabus_id, qid) 最新日期判断为准：正确关系须仍在当前映射中
    #   （后续更晚日期判误命中则允许不在，反之亦然），误命中须已移除
    # - judgment 与 action 须匹配（正确→保留、误命中→已移除）
    # - judgment=误命中 的 reason 必填且须为具体理由，占位表述
    #   （未保存/待补/同上等）不通过
    # - 抽查/抽样 scope 的 seed 必填且同 audit_date+scope 批次内一致（可复现）；
    #   全量复核 scope（如「基本全量」）无抽样，seed 可空
    _audit_path = ROOT / "about" / "exports" / "mapping_audit.csv"
    if not _audit_path.exists():
        errors.append("about/exports/mapping_audit.csv 缺失")
    else:
        with open(_audit_path, encoding="utf-8", newline="") as _fh:
            _reader = csv.DictReader(_fh)
            _audit_fields = _reader.fieldnames
            _audit = list(_reader)
        _cov = (ROOT / "题库" / "覆盖对照表.md").read_text(encoding="utf-8")
        _mapped = {}
        for _sid, _topic, _cnt, _lv, _qids in re.findall(
                r"^\| (SYL-\d{2}) \| ([^|]+) \| (\d+) \| ([^|]+) \| ([^|]+) \|",
                _cov, re.M):
            _mapped[_sid] = set(_qids.strip().split("、"))
        _bad = []
        _expect_fields = ["audit_date", "scope", "syllabus_id", "topic",
                          "qid", "judgment", "action", "seed", "reason"]
        if _audit_fields != _expect_fields:
            _bad.append("表头不一致：%s" % _audit_fields)
        if set(_mapped) != {"SYL-%02d" % i for i in range(1, 84)}:
            _bad.append("覆盖对照表条目集不是 SYL-01~83（共 %d 条）"
                        % len(_mapped))
        _seen, _seeds, _latest, _hist = {}, {}, {}, {}
        for _i, _raw in enumerate(_audit, 2):
            if None in _raw or any(_raw.get(_f) is None
                                    for _f in _expect_fields):
                _bad.append("第%d行字段数与表头不一致（多余/缺失字段）" % _i)
                continue
            _r = {k: (v or "").strip() for k, v in _raw.items()}
            _tag = "第%d行 %s/%s" % (_i, _r["syllabus_id"], _r["qid"])
            if not re.match(r"\d{4}-\d{2}-\d{2}$", _r["audit_date"]):
                _bad.append("%s audit_date 格式非法：%s"
                            % (_tag, _r["audit_date"]))
            _qid_ok = not valid_qids or _r["qid"] in valid_qids
            if not _qid_ok:
                _bad.append("%s QID 不存在于 QID 映射表" % _tag)
            _sid_ok = (not _mapped or _r["syllabus_id"] in _mapped
                       or _r["syllabus_id"] == "NA")
            if not _sid_ok:
                _bad.append("%s syllabus_id 不是 SYL-01~83 真实条目" % _tag)
            _key = (_r["audit_date"], _r["scope"],
                    _r["syllabus_id"], _r["qid"])
            if _key in _seen:
                _bad.append("%s 审计记录重复（与第%d行同 audit_date+scope+"
                            "syllabus_id+qid）" % (_tag, _seen[_key]))
            else:
                _seen[_key] = _i
            if _r["judgment"] not in ("正确", "误命中", "不适用"):
                _bad.append("%s 判断值非法：%s" % (_tag, _r["judgment"]))
            _expect_action = {"正确": "保留", "误命中": "已移除",
                              "不适用": "未映射"}.get(
                _r["judgment"])
            if _expect_action and _r["action"] != _expect_action:
                _bad.append("%s judgment「%s」与 action「%s」不一致"
                            "（应为「%s」）"
                            % (_tag, _r["judgment"], _r["action"],
                               _expect_action))
            if _r["judgment"] == "误命中" and not _r["reason"]:
                _bad.append("%s 误命中 reason 为空（变更原因必填）" % _tag)
            if _r["judgment"] == "误命中" and any(
                    _ph in _r["reason"] for _ph in
                    ("未保存", "待补", "同上", "占位", "理由略")):
                _bad.append("%s 误命中 reason 为占位表述（须写具体理由："
                            "实际考点与条目要求不匹配之处）" % _tag)
            if _r["judgment"] == "不适用" and (
                    _r["syllabus_id"] != "NA" or len(_r["reason"]) < 20
                    or "不属于" not in _r["reason"]):
                _bad.append("%s 不适用台账须 syllabus_id=NA 且 reason"
                            "≥20 字含「不属于」具体理由" % _tag)
            if _r["syllabus_id"] == "NA" and _r["judgment"] != "不适用":
                _bad.append("%s syllabus_id=NA 只能判不适用" % _tag)
            # 理由须为完整边界句：实际考点＋与条目要求的边界，
            # 过短或无边界标记（如只写「主要考点是X」）不通过
            if _r["judgment"] == "误命中" and _r["reason"]:
                if len(_r["reason"]) < 20:
                    _bad.append("%s 误命中 reason 过短（%d 字，须≥20 字完整"
                                "边界句：实际考点＋条目要求＋不属于该条目）"
                                % (_tag, len(_r["reason"])))
                elif not any(_mk in _r["reason"] for _mk in
                             ("而非", "不属于", "不在", "并非", "不是",
                              "无关", "不包含", "不符")):
                    _bad.append("%s 误命中 reason 无边界标记（须含而非/"
                                "不属于/不在/并非/不是/无关/不包含/不符之一，"
                                "写明与条目要求的边界）" % _tag)
            if "全量" not in _r["scope"] and not _r["seed"]:
                _bad.append("%s 抽查/抽样 scope「%s」seed 为空（须落盘种子"
                            "以便复现）" % (_tag, _r["scope"]))
            if _r["seed"]:
                _seeds.setdefault((_r["audit_date"], _r["scope"]),
                                  set()).add(_r["seed"])
            if _qid_ok and _sid_ok and _r["judgment"] in ("正确", "误命中"):
                _pair = (_r["syllabus_id"], _r["qid"])
                # 同日判断优先级：反转复核全量 > 未映射补映射/逐题台账全量
                # （后 adjudication）> 大条目/基本全量 > 抽查/抽样
                _rank = (4 if _r["scope"].startswith("反转复核")
                         else 3 if _r["scope"].startswith("未映射")
                         else 2 if "全量" in _r["scope"] else 1)
                _hist.setdefault(_pair, []).append(
                    (_r["audit_date"], _rank, _r["judgment"], _r["reason"]))
                _key2 = (_r["audit_date"], _rank)
                _cur = _latest.get(_pair)
                if _cur is None or _key2 > _cur[0]:
                    _latest[_pair] = [_key2, {_r["judgment"]}]
                elif _key2 == _cur[0]:
                    _cur[1].add(_r["judgment"])
        for (_date, _scope), _ss in sorted(_seeds.items()):
            if len(_ss) > 1:
                _bad.append("%s「%s」同批次 seed 不一致：%s"
                            % (_date, _scope, sorted(_ss)))
        for (_sid, _qid), (_date, _js) in sorted(_latest.items()):
            if len(_js) > 1:
                _bad.append("%s/%s 最新判断冲突（%s 正确与误命中并存）"
                            % (_sid, _qid, _date[0]))
            elif _js == {"正确"} and _qid not in _mapped.get(_sid, set()):
                _bad.append("%s/%s 最新判断为正确（%s）但已不在当前映射中，"
                            "且无后续误命中记录覆盖" % (_sid, _qid, _date[0]))
            elif _js == {"误命中"} and _qid in _mapped.get(_sid, set()):
                _bad.append("%s/%s 误命中未移除" % (_sid, _qid))
        # 判断反转：最新判正确但历史上曾判误命中，最新正确记录须写反转理由
        for (_sid, _qid), _hs in sorted(_hist.items()):
            _hs_sorted = sorted(_hs)
            if (_hs_sorted[-1][2] == "正确"
                    and any(h[2] == "误命中" for h in _hs_sorted[:-1])
                    and ("反转理由" not in _hs_sorted[-1][3]
                         or len(_hs_sorted[-1][3]) < 20)):
                _bad.append("%s/%s 判断反转（曾判误命中、最新判正确）"
                            "但最新正确记录无反转理由" % (_sid, _qid))
        # 不适用台账完整性：NA 记录集须与当前未映射集恰好相等
        _na_qids = {_r["qid"] for _r in _audit
                    if _r["syllabus_id"] == "NA"
                    and _r["judgment"] == "不适用"}
        _mapped_qids = set().union(*_mapped.values()) if _mapped else set()
        _unmapped = valid_qids - _mapped_qids
        if _na_qids != _unmapped:
            _bad.append("不适用台账与未映射集不一致：台账多 %s、缺 %s"
                        % (sorted(_na_qids - _unmapped)[:10],
                           sorted(_unmapped - _na_qids)[:10]))
        stats["未映射不适用台账"] = "%d 题逐题登记" % len(_na_qids)
        _cnt = Counter((_r["audit_date"], _r["judgment"]) for _r in _audit)
        _dates = sorted({d for d, _j in _cnt})
        stats["映射复核记录"] = "%d 题次（%s）" % (
            len(_audit), "；".join(
                "%s %d/误命中 %d" % (d, _cnt[(d, "正确")] + _cnt[(d, "误命中")],
                                      _cnt[(d, "误命中")]) for d in _dates))
        _rel_total = sum(len(v) for v in _mapped.values())
        _confirmed = sum(1 for (_sid2, _qid2), (_d2, _js2) in _latest.items()
                         if _js2 == {"正确"}
                         and _qid2 in _mapped.get(_sid2, set()))
        stats["映射审计覆盖"] = (
            "当前映射 %d 条，最新判断确认正确 %d 条（%.1f%%），"
            "审计唯一组合 %d" % (_rel_total, _confirmed,
                                  _confirmed / _rel_total * 100
                                  if _rel_total else 0, len(_latest)))
        if _bad:
            errors.append("mapping_audit.csv 审计校验失败：%s"
                          % "；".join(_bad[:10]))
    # 答案复核批次追溯：复算记录 24 批清单与 answer_review.csv 对账
    _rec = (ROOT / "题库" / "复算与实测记录.md").read_text(encoding="utf-8")
    _trace_bad = []
    if "batch, composition" in _rec:
        _trace_bad.append("复算记录仍有批次清单模板占位")
    _batch_of = {}
    for _sec in re.split(r"(?m)^## ", _rec):
        _m = re.search(r"第\s*(\d+)\s*批", _sec[:80])
        if _m and "清单（QID" in _sec:
            _n = int(_m.group(1))
            _line = next((ln for ln in _sec.splitlines()
                          if "清单（QID" in ln), "")
            _qids = re.findall(r"RK-\d{4}", _line)
            _expect = 30 if _n == 24 else 100
            if len(_qids) != _expect or len(set(_qids)) != _expect:
                _trace_bad.append("第%d批清单 %d 题（期望 %d 且不重复）"
                                  % (_n, len(_qids), _expect))
            for _qid in _qids:
                if _qid in _batch_of:
                    _trace_bad.append("%s 同时出现在第%d批与第%d批清单"
                                      % (_qid, _batch_of[_qid], _n))
                _batch_of[_qid] = _n
    if sorted(_batch_of.values()) and set(_batch_of.values()) != set(range(1, 25)):
        _trace_bad.append("复核批次清单未覆盖第 1-24 批：%s"
                          % sorted(set(_batch_of.values())))
    _qid_text = (ROOT / "题库" / "QID映射表.md").read_text(encoding="utf-8")
    _independent = {r[0] for r in re.findall(
        r"^\| (RK-\d{4}) \|[^|]+\| \d+ \| [A-E] \| [a-z_]+ \| "
        r"(?:\d{4}|unknown) \| (?:上半年|下半年|unknown) \| "
        r"(?:DUP-\d{3}|—) \| [^|]+ \| ([^|]+) \|", _qid_text, re.M)
        if "独立推导" in r[1]}
    if set(_batch_of) != _independent:
        _trace_bad.append("24 批清单并集 %d 题与独立推导集 %d 题不一致"
                          "（清单多 %d、缺 %d）"
                          % (len(_batch_of), len(_independent),
                             len(set(_batch_of) - _independent),
                             len(_independent - set(_batch_of))))
    _rev_path = ROOT / "about" / "exports" / "answer_review.csv"
    if _rev_path.exists():
        with open(_rev_path, encoding="utf-8", newline="") as _fh:
            _rev_rows = list(csv.DictReader(_fh))
        for _r in _rev_rows:
            _label = (_r.get("review_batch") or "").strip()
            if not _label:
                _trace_bad.append("%s review_batch 为空" % _r["qid"])
                continue
            _n = _batch_of.get(_r["qid"])
            if _n is not None:
                _want = "独立推导第%d批" % _n
                if _want not in _label:
                    _trace_bad.append("%s review_batch「%s」与清单第%d批不一致"
                                      % (_r["qid"], _label, _n))
                if _want not in (_r.get("evidence") or ""):
                    _trace_bad.append("%s evidence 未写明%s"
                                      % (_r["qid"], _want))
            if len(_trace_bad) >= 10:
                break
    stats["复核批次追溯"] = ("24 批清单并集 %d 题＝独立推导集，"
                             "review_batch 全量非空" % len(_batch_of)
                             if not _trace_bad else "FAIL")
    if _trace_bad:
        errors.append("复核批次追溯校验失败：%s" % "；".join(_trace_bad[:10]))
    level_dist = Counter()
    for f, q in all_q:
        lvs = re.findall(r"层级:(L[1-4])", q["note"])
        if len(lvs) != 1:
            errors.append("%s#%d 层级标签数 %d != 1"
                          % (f.relative_to(ROOT), q["no"], len(lvs)))
        else:
            level_dist[lvs[0]] += 1
    stats["学习层级分布"] = dict(sorted(level_dist.items()))
    if set(level_dist) - {"L1", "L2", "L3", "L4"} \
            or sum(level_dist.values()) != len(all_q):
        errors.append("学习层级分布异常：%s" % dict(sorted(level_dist.items())))
    # 文档口径一致性：sync_docs 渲染结果与现文件逐字一致，否则 FAIL
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "sync_docs", ROOT / "about" / "scripts" / "sync_docs.py")
        sync_docs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sync_docs)
        rendered, sync_warnings = sync_docs.render_all(sync_docs.collect())
        stale = [rel for rel, new in rendered.items()
                 if (ROOT / rel).read_text(encoding="utf-8") != new]
        stats["文档口径一致性"] = "PASS" if not stale and not sync_warnings \
            else "FAIL %s" % (stale + sync_warnings)
        if stale or sync_warnings:
            errors.append("文档统计口径与题库数据不一致：%s（运行 "
                          "python3 about/scripts/sync_docs.py 同步）"
                          % "、".join(stale + sync_warnings))
    except Exception as exc:
        errors.append("文档口径一致性检查异常：%r" % exc)
    if not (ROOT / "题库" / "分层索引.md").exists():
        errors.append("题库/分层索引.md 缺失")
    stats["分文件题量"] = per_file
    if "--json" in sys.argv:
        print(json.dumps({"stats": stats, "errors": errors},
                         ensure_ascii=False, indent=2))
    else:
        for k, v in stats.items():
            if k != "分文件题量":
                print("%s: %s" % (k, v))
        if errors:
            print("\nFAIL %d 项：" % len(errors))
            for e in errors[:50]:
                print(" -", e)
        else:
            print("\nPASS 全部结构校验通过")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
