#!/usr/bin/env python3
"""CQuiz 格式模拟解析（无第三方依赖，Python 3.9+）。

用法：python3 about/scripts/cquiz_sim.py
按 CQuiz 插件题目块规则逐题模拟解析全库上午选择题：
题干 N. [ ]、4 空格缩进 4 个选项、唯一 [x] 标答、
单行 NOTE 含考点/详解与层级标签；并核对 README/开始刷题
cquiz 组卷块 @Set/@SetAll 入口可达、图片引用不断链、
exports all_questions.csv QID 集合与 QID 映射表一致。
只读解析 Markdown，不执行仓库内插件；格式层模拟不等于真机验收。
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
QRE = re.compile(r"^(\d+)\. \[ \] (.*)$")
ORE = re.compile(r"^ {4}(\d+)\. \[([ x])\] (.*)$")
IMGRE = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


def question_files():
    bank = ROOT / "题库"
    return (sorted(bank.glob("[0-9][0-9]_*.md"))
            + sorted((bank / "回忆版").glob("*.md"))
            + sorted(bank.glob("自编模拟_*.md")))


def main():
    errors, total = [], 0
    for path in question_files():
        rel = str(path.relative_to(ROOT))
        questions, cur = [], None
        for line in path.read_text(encoding="utf-8").splitlines():
            m = QRE.match(line)
            if m:
                if cur:
                    questions.append(cur)
                cur = {"no": int(m.group(1)), "stem": m.group(2),
                       "opts": [], "note": ""}
                continue
            if cur is None:
                continue
            m = ORE.match(line)
            if m:
                cur["opts"].append((int(m.group(1)), m.group(2) == "x"))
            elif line.startswith("> [!NOTE]"):
                cur["note"] = line
        if cur:
            questions.append(cur)
        for i, q in enumerate(questions, 1):
            total += 1
            tag = "%s#%d" % (rel, q["no"])
            if q["no"] != i:
                errors.append("%s 题号不连续（期望 %d）" % (tag, i))
            if not q["stem"].strip():
                errors.append("%s 题干为空" % tag)
            if [o[0] for o in q["opts"]] != [1, 2, 3, 4]:
                errors.append("%s 选项编号异常：%s" % (tag, q["opts"]))
            if sum(1 for o in q["opts"] if o[1]) != 1:
                errors.append("%s 标答数不为 1" % tag)
            for token in ("【考点】", "【详解】", "层级:L"):
                if token not in q["note"]:
                    errors.append("%s NOTE 缺 %s" % (tag, token))
    sets = 0
    for name in ("README.md", "开始刷题.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for block in re.findall(r"```cquiz\n(.*?)```", text, re.S):
            for m in re.finditer(r"@Set(?:All)?=\s*\(([^)]*)\)", block):
                for entry in m.group(1).split(","):
                    entry = entry.strip()
                    if not entry:
                        continue
                    sets += 1
                    if not (ROOT / (entry + ".md")).exists() \
                            and not (ROOT / entry).is_dir():
                        errors.append("%s cquiz 入口不存在：%s"
                                      % (name, entry))
    images = 0
    for md in ROOT.rglob("*.md"):
        if ".git" in md.parts:
            continue
        for ref in IMGRE.findall(md.read_text(encoding="utf-8",
                                               errors="ignore")):
            ref = ref.split()[0].strip("<>")
            if ref.startswith(("http://", "https://", "data:")):
                continue
            images += 1
            if not (md.parent / ref).resolve().exists():
                errors.append("%s 图片断链：%s"
                              % (md.relative_to(ROOT), ref))
    qid_text = (ROOT / "题库" / "QID映射表.md").read_text(encoding="utf-8")
    map_qids = re.findall(r"^\| (RK-\d{4}) \|", qid_text, re.M)
    csv_path = ROOT / "about" / "exports" / "all_questions.csv"
    with open(csv_path, encoding="utf-8", newline="") as fh:
        csv_qids = [r["qid"] for r in csv.DictReader(fh)]
    if sorted(csv_qids) != sorted(map_qids):
        errors.append("all_questions.csv QID 集合与 QID 映射表不一致")
    if len(map_qids) != total:
        errors.append("QID 映射 %d 条 != 模拟解析题量 %d"
                      % (len(map_qids), total))
    print("CQuiz 模拟解析：%d 题；组卷入口 %d 处；图片引用 %d 处"
          % (total, sets, images))
    if errors:
        print("FAIL %d 项：" % len(errors))
        for e in errors[:50]:
            print(" -", e)
        return 1
    print("PASS CQuiz 模拟 %d/%d" % (total, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
