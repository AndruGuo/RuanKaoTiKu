#!/usr/bin/env python3
"""validate.py 反向测试：故意注入错误，确认校验确实报错。

用法：python3 about/scripts/reverse_test.py
在临时目录复制仓库（不含 .git），逐项注入错误后运行副本内的
validate.py，每项都应 FAIL（退出码非 0）；全部检出才 PASS。
不修改原仓库。无第三方依赖，Python 3.9+。
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def run_validate(repo):
    r = subprocess.run(
        [sys.executable, str(repo / "about" / "scripts" / "validate.py")],
        capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


def inject_readme_total(repo):
    p = repo / "README.md"
    t = p.read_text(encoding="utf-8")
    import re
    m = re.search(r"上午选择题 (\d+) 题", t)
    assert m, "README 未找到上午选择题总题量"
    total = int(m.group(1))
    p.write_text(t.replace(f"上午选择题 {total} 题", f"上午选择题 {total - 1} 题", 1),
                 encoding="utf-8")


def inject_csv_answer(repo):
    import csv
    p = repo / "about" / "exports" / "all_questions.csv"
    with open(p, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    rows[0]["answer"] = "A" if rows[0]["answer"] != "A" else "B"
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def inject_csv_extra_field(repo):
    p = repo / "about" / "exports" / "duplicate_review.csv"
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[1] = lines[1] + ",EXTRA"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def inject_mapping_qid(repo):
    p = repo / "about" / "exports" / "syllabus_mapping.csv"
    t = p.read_text(encoding="utf-8")
    assert "RK-0017" in t
    p.write_text(t.replace("RK-0017", "RK-9999", 1), encoding="utf-8")


def _audit_rows(repo):
    import csv
    p = repo / "about" / "exports" / "mapping_audit.csv"
    with open(p, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return p, reader.fieldnames, list(reader)


def _write_audit(p, fields, rows):
    import csv
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def inject_audit_fake_qid(repo):
    p, fields, rows = _audit_rows(repo)
    rows[0]["qid"] = "RK-9999"
    _write_audit(p, fields, rows)


def inject_audit_duplicate(repo):
    p, fields, rows = _audit_rows(repo)
    rows.append(dict(rows[0]))
    _write_audit(p, fields, rows)


def inject_audit_correct_removed(repo):
    # SYL-01/RK-0898 于 2026-12-13 判「正确」且无后续误命中覆盖；
    # 同步从覆盖对照表与 syllabus_mapping.csv 移除（两处一致、题量同步），
    # 只有审计校验的「正确关系须保留」能检出
    cov = repo / "题库" / "覆盖对照表.md"
    lines = cov.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| SYL-01 |"):
            m = re.search(r"\| (\d+) \|", line)
            assert "、RK-0898" in line and m
            cnt = int(m.group(1))
            lines[i] = line.replace("、RK-0898", "", 1).replace(
                "| %d |" % cnt, "| %d |" % (cnt - 1), 1)
            break
    else:
        raise AssertionError("覆盖对照表无 SYL-01 行")
    cov.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import csv
    p = repo / "about" / "exports" / "syllabus_mapping.csv"
    with open(p, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    for r in rows:
        if r["syllabus_id"] == "SYL-01":
            assert "RK-0898、" in r["qids"]
            r["qids"] = r["qids"].replace("RK-0898、", "", 1)
            r["question_count"] = str(int(r["question_count"]) - 1)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def inject_audit_missing_reason(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["judgment"] == "误命中":
            r["reason"] = ""
            break
    _write_audit(p, fields, rows)


def inject_audit_missing_seed(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if "抽查" in r["scope"]:
            r["seed"] = ""
            break
    _write_audit(p, fields, rows)


def inject_audit_action_mismatch(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["judgment"] == "误命中":
            r["action"] = "保留"
            break
    _write_audit(p, fields, rows)


def inject_audit_placeholder_reason(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["judgment"] == "误命中":
            r["reason"] = "上轮抽查判定误命中（逐题理由未保存）"
            break
    _write_audit(p, fields, rows)


def inject_audit_short_reason(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["judgment"] == "误命中":
            r["reason"] = "主要考点是多媒体五大分类"
            break
    _write_audit(p, fields, rows)


def inject_audit_no_boundary_reason(repo):
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["judgment"] == "误命中":
            r["reason"] = "主要考点是多媒体五大分类与表现媒体的判定方法说明"
            break
    _write_audit(p, fields, rows)


def inject_review_batch_empty(repo):
    import csv
    p = repo / "about" / "exports" / "answer_review.csv"
    with open(p, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    rows[0]["review_batch"] = ""
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def inject_batch_list_placeholder(repo):
    # 第 4 批清单改回模板占位：批次追溯校验应检出
    p = repo / "题库" / "复算与实测记录.md"
    t = p.read_text(encoding="utf-8")
    import re
    t2, n = re.subn(r"- 清单（QID，反推）：RK-0403、[^\n]*",
                    "- 选样 QID：batch, composition, qids。", t, count=1)
    assert n == 1
    p.write_text(t2, encoding="utf-8")


def inject_reversal_no_reason(repo):
    # SYL-10/RK-0087 为判断反转保留，清空其反转理由应被检出
    p, fields, rows = _audit_rows(repo)
    for r in rows:
        if r["syllabus_id"] == "SYL-10" and r["qid"] == "RK-0087" \
                and r["judgment"] == "正确" and "反转理由" in r["reason"]:
            r["reason"] = ""
            break
    else:
        raise AssertionError("未找到 SYL-10/RK-0087 反转理由记录")
    _write_audit(p, fields, rows)


def inject_na_ledger_missing(repo):
    # 删除一条不适用台账记录，未映射集与台账集不一致应被检出
    p, fields, rows = _audit_rows(repo)
    rows2 = [r for r in rows if not (
        r["syllabus_id"] == "NA" and r["qid"] == "RK-0065")]
    assert len(rows2) == len(rows) - 1
    _write_audit(p, fields, rows2)


CASES = [
    ("README 总题量减1", inject_readme_total),
    ("all_questions.csv 改一题答案（行数不变）", inject_csv_answer),
    ("duplicate_review.csv 注入额外字段", inject_csv_extra_field),
    ("syllabus_mapping.csv QID 改为不存在的 RK-9999", inject_mapping_qid),
    ("mapping_audit.csv 注入假 QID RK-9999", inject_audit_fake_qid),
    ("mapping_audit.csv 注入重复审计记录", inject_audit_duplicate),
    ("判「正确」的 SYL-01/RK-0898 从映射中删除（对照表与 CSV 同步改）",
     inject_audit_correct_removed),
    ("mapping_audit.csv 误命中 reason 清空", inject_audit_missing_reason),
    ("mapping_audit.csv 抽查记录 seed 清空", inject_audit_missing_seed),
    ("mapping_audit.csv 误命中 action 改「保留」（judgment/action 不一致）",
     inject_audit_action_mismatch),
    ("mapping_audit.csv 误命中 reason 改占位表述（未保存）",
     inject_audit_placeholder_reason),
    ("mapping_audit.csv 误命中 reason 改过短表述（<20字）",
     inject_audit_short_reason),
    ("mapping_audit.csv 误命中 reason 无边界标记",
     inject_audit_no_boundary_reason),
    ("answer_review.csv review_batch 清空", inject_review_batch_empty),
    ("复算记录第4批清单改回模板占位", inject_batch_list_placeholder),
    ("mapping_audit.csv 判断反转保留记录清空反转理由",
     inject_reversal_no_reason),
    ("mapping_audit.csv 删除一条不适用台账记录（RK-0065）",
     inject_na_ledger_missing),
]


def main():
    failures = []
    with tempfile.TemporaryDirectory(prefix="rk-reverse-") as td:
        base = Path(td) / "base"
        shutil.copytree(ROOT, base,
                        ignore=shutil.ignore_patterns(".git", "__pycache__"))
        code, out = run_validate(base)
        print("基线（未注入）validate 退出码 %d（期望 0）" % code)
        if code != 0:
            print(out[-2000:])
            print("FAIL 基线未通过，反向测试无意义")
            return 1
        for i, (name, fn) in enumerate(CASES, 1):
            repo = Path(td) / ("case%d" % i)
            shutil.copytree(base, repo)
            fn(repo)
            code, out = run_validate(repo)
            ok = code != 0
            print("%d. %s → validate 退出码 %d（期望非 0）%s"
                  % (i, name, code, "检出" if ok else "未检出！"))
            if not ok:
                failures.append(name)
    if failures:
        print("FAIL 反向测试未检出：%s" % "；".join(failures))
        return 1
    print("PASS 反向测试 %d/%d 全部检出" % (len(CASES), len(CASES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
