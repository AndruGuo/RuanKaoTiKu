#!/usr/bin/env python3
"""validate.py 反向测试：故意注入错误，确认校验确实报错。

用法：python3 about/scripts/reverse_test.py
在临时目录复制仓库（不含 .git），逐项注入错误后运行副本内的
validate.py，每项都应 FAIL（退出码非 0）；全部检出才 PASS。
不修改原仓库。无第三方依赖，Python 3.9+。
"""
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
    assert "2783" in t
    p.write_text(t.replace("上午选择题 2783 题", "上午选择题 2782 题", 1),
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


CASES = [
    ("README 总题量 2783→2782", inject_readme_total),
    ("all_questions.csv 改一题答案（行数不变）", inject_csv_answer),
    ("duplicate_review.csv 注入额外字段", inject_csv_extra_field),
    ("syllabus_mapping.csv QID 改为不存在的 RK-9999", inject_mapping_qid),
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
