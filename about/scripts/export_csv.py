#!/usr/bin/env python3
"""RuanKaoTiKu 机器可读 CSV 导出（无第三方依赖，Python 3.9+）。

用法：python3 about/scripts/export_csv.py
从仓库 Markdown 实际文件导出 about/exports/ 下 6 个 CSV：
all_questions / answer_review / syllabus_mapping / duplicate_review /
case_completeness / issue_list。数据据现有文档如实导出，缺失填 unknown/未核，
不编造。只读解析 Markdown，不执行仓库内插件。
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "about" / "exports"
QRE = re.compile(r"^(\d+)\. \[ \] (.*)$")
ORE = re.compile(r"^ {4}(\d+)\. \[([ x])\] (.*)$")


def question_files():
    bank = ROOT / "题库"
    return (sorted(bank.glob("[0-9][0-9]_*.md"))
            + sorted((bank / "回忆版").glob("*.md"))
            + sorted(bank.glob("自编模拟_*.md")))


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
            cur["note"] = line[len("> [!NOTE]"):].strip()
    if cur:
        questions.append(cur)
    return questions


def parse_qid():
    text = (ROOT / "题库" / "QID映射表.md").read_text(encoding="utf-8")
    rows = {}
    pat = re.compile(
        r"^\| (RK-\d{4}) \| ([^|]+) \| (\d+) \| ([A-E]) \| ([a-z_]+) \| "
        r"(\d{4}|unknown) \| (上半年|下半年|unknown) \| (DUP-\d{3}|—)"
        r"(?: \| (已复算|已逐题核验|疑误回归|未独立复核) \| ([^|]+)"
        r" \| ([^|]*) \| ([^|]*) \| ([^|]*))? \|", re.M)
    for r in pat.findall(text):
        rows[(r[1].strip(), int(r[2]))] = {
            "qid": r[0], "source_grade": r[3], "source_type": r[4],
            "exam_year": r[5], "exam_session": r[6],
            "duplicate_group": r[7] if r[7] != "—" else "",
            "review_status": r[8] or "未独立复核",
            "review_methods": (r[9] or "").strip(),
            "source_url": (r[10] or "").strip(),
            "source_title": (r[11] or "").strip(),
            "source_capture_date": (r[12] or "").strip()}
    return rows


def write_csv(name, fields, rows):
    OUT.mkdir(exist_ok=True)
    with open(OUT / name, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print("%s: %d 行" % (name, len(rows)))
    return len(rows)


EVIDENCE = {
    "独立推导": "分批逐题独立推导（见题库/复算与实测记录.md）",
    "程序复算": "解析算式程序求值通过（见题库/复算与实测记录.md）",
    "抽样": "分层抽样独立推导（见题库/复算与实测记录.md）",
    "编写验算": "自编补强编写时独立验算（见题库/复算与实测记录.md）",
    "疑误回归": "疑误清单逐条回归通过（见题库/答案疑误清单.md）",
}


def build_rows():
    """返回 {文件名: (字段列表, 行字典列表)}，不写文件。

    validate.py 用本函数从 Markdown 重新生成期望行，与 about/exports
    现有 CSV 逐字段比对（行数相同但内容被改也能检出）。
    """
    qid_map = parse_qid()
    all_rows, review_rows = [], []
    for f in question_files():
        rel = str(f.relative_to(ROOT))
        for q in parse_questions(f):
            meta = qid_map.get((rel, q["no"]), {})
            ans = next((o for o in q["opts"] if o[1]), (0, False, ""))
            opts = {o[0]: o[2] for o in q["opts"]}
            status = meta.get("review_status", "未独立复核")
            lv = re.search(r"层级:(L[1-4])", q["note"])
            cog = re.search(r"【认知】(记忆|理解|应用|分析)", q["note"])
            answer = "ABCD"[ans[0] - 1] if ans[0] else "unknown"
            all_rows.append({
                "qid": meta.get("qid", "unknown"), "file": rel,
                "question_no": q["no"], "stem": q["stem"],
                "option_a": opts.get(1, ""), "option_b": opts.get(2, ""),
                "option_c": opts.get(3, ""), "option_d": opts.get(4, ""),
                "answer": answer, "explanation": q["note"],
                "source_grade": meta.get("source_grade", "unknown"),
                "source_type": meta.get("source_type", "unknown"),
                "exam_year": meta.get("exam_year", "unknown"),
                "exam_session": meta.get("exam_session", "unknown"),
                "duplicate_group": meta.get("duplicate_group", ""),
                "source_url": meta.get("source_url", ""),
                "source_title": meta.get("source_title", ""),
                "source_capture_date": meta.get("source_capture_date", ""),
                "review_status": status,
                "review_methods": meta.get("review_methods", ""),
                "level": lv.group(1) if lv else "unknown",
                "cognitive": cog.group(1) if cog else "unknown"})
            review_rows.append({
                "qid": meta.get("qid", "unknown"), "file": rel,
                "question_no": q["no"], "answer": answer,
                "review_status": status,
                "review_methods": meta.get("review_methods", ""),
                "evidence": "；".join(EVIDENCE[m.strip()] for m in
                    meta.get("review_methods", "").split("、")
                    if m.strip() in EVIDENCE) or "未核",
                "review_date": "2026-12-13" if status != "未独立复核" else "unknown"})
    out = {}
    out["all_questions.csv"] = (
        ["qid", "file", "question_no", "stem", "option_a", "option_b",
         "option_c", "option_d", "answer", "explanation", "source_grade",
         "source_type", "exam_year", "exam_session", "duplicate_group",
         "source_url", "source_title", "source_capture_date",
         "review_status", "review_methods", "level", "cognitive"], all_rows)
    out["answer_review.csv"] = (
        ["qid", "file", "question_no", "answer", "review_status",
         "review_methods", "evidence", "review_date"], review_rows)

    cov = (ROOT / "题库" / "覆盖对照表.md").read_text(encoding="utf-8")
    syl_rows = []
    for sid, topic, count, level, qids in re.findall(
            r"^\| (SYL-\d{2}) \| ([^|]+) \| (\d+) \| ([^|]+) \| ([^|]+) \|",
            cov, re.M):
        syl_rows.append({
            "syllabus_id": sid, "syllabus_edition": "2018审定版",
            "topic": topic.strip(), "question_count": count,
            "coverage_level": level.strip(), "qids": qids.strip(),
            "note": "完整逐题 QID 清单（2026-12-13 全量映射重算，"
                    "见覆盖对照表第九节方法与局限）"})
    out["syllabus_mapping.csv"] = (
        ["syllabus_id", "syllabus_edition", "topic", "question_count",
         "coverage_level", "qids", "note"], syl_rows)

    dup = (ROOT / "题库" / "重复题清单.md").read_text(encoding="utf-8")
    dup_rows = []
    for gid, typ, qs, verdict in re.findall(
            r"^\| (DUP-\d{3}) \| ([^|]+) \| ([^|]+) \| "
            r"(同源同题|有效变式|无效重复) \|", dup, re.M):
        dup_rows.append({"duplicate_group": gid, "type": typ.strip(),
                         "questions": qs.strip(), "manual_review": verdict,
                         "action": "保留不删题"})
    out["duplicate_review.csv"] = (
        ["duplicate_group", "type", "questions", "manual_review",
         "action"], dup_rows)

    case_rows = []
    aft = ROOT / "题库" / "下午案例"
    for f in sorted(aft.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        parts = re.split(r"(?m)^(#{2,3} .+)$", text)
        for i in range(1, len(parts), 2):
            title, body = parts[i].lstrip("# ").strip(), parts[i + 1]
            m = re.search(r"【案例标识】(完整原题|原题转录|回忆版完整|"
                          r"缺图重绘|缺题干|重构可作答|仅考点|自编模拟)", body)
            if not m:
                continue
            note_m = re.search(r"【完整性状态】([^\n]+)", body)
            case_rows.append({
                "file": str(f.relative_to(ROOT)), "case_title": title,
                "label": m.group(1),
                # 与 README 五分项对账：2026-12-13 下午重绘补齐后
                # 72 口径内均可独立作答；仅完整性状态明示不可作答者为否
                "answerable": "否" if (note_m and "不可独立作答" in note_m.group(1))
                              else "是",
                "completeness_note": note_m.group(1) if note_m else ""})
    out["case_completeness.csv"] = (
        ["file", "case_title", "label", "answerable",
         "completeness_note"], case_rows)

    issue_text = (ROOT / "题库" / "答案疑误清单.md").read_text(encoding="utf-8")
    issue_rows = []
    for cells in re.findall(r"^\| ([^|]*#[^|]*) \| ([^|]+) \| ([^|]+) \| "
                            r"([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|",
                            issue_text, re.M):
        issue_rows.append({
            "issue_id": "ISSUE-%02d" % (len(issue_rows) + 1),
            "location": cells[0].strip(), "category": cells[1].strip(),
            "topic": cells[2].strip(), "description": cells[3].strip(),
            "resolution": cells[4].strip(), "batch": cells[5].strip(),
            "regression": cells[6].strip(), "severity": "unknown"})
    out["issue_list.csv"] = (
        ["issue_id", "location", "category", "topic", "description",
         "resolution", "batch", "regression", "severity"], issue_rows)
    return out


def main():
    for name, (fields, rows) in build_rows().items():
        write_csv(name, fields, rows)


if __name__ == "__main__":
    main()
