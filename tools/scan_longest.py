#!/usr/bin/env python3
"""扫描最长选项回潮：正确项是严格唯一最长选项的题。"""
import re, sys, glob, os, json

BASE = os.path.join(os.path.dirname(__file__), "..", "题库")

Q_RE = re.compile(r"^(\d+)\. \[ \] (.*)")
OPT_RE = re.compile(r"^    (\d+)\. \[([ x])\] (.*)")
NOTE_RE = re.compile(r"^> \[!NOTE\]")

def scan_file(path):
    res = []
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    i = 0
    while i < len(lines):
        m = Q_RE.match(lines[i].rstrip("\n"))
        if not m:
            i += 1
            continue
        num, stem = m.group(1), m.group(2)
        i += 1
        opts = []
        while i < len(lines):
            om = OPT_RE.match(lines[i].rstrip("\n"))
            if not om:
                break
            opts.append((int(om.group(1)), om.group(2) == "x", om.group(3)))
            i += 1
        # skip note line
        note = ""
        if i < len(lines) and NOTE_RE.match(lines[i]):
            note = lines[i].rstrip("\n")
            i += 1
        if len(opts) >= 2 and any(c for _, c, _ in opts):
            lens = [(n, len(t), c, t) for n, c, t in opts]
            maxlen = max(l for _, l, _, _ in lens)
            longest = [x for x in lens if x[1] == maxlen]
            correct_long = [x for x in longest if x[2]]
            # strictly unique longest AND it is correct
            if len(longest) == 1 and correct_long:
                res.append({
                    "num": num, "stem": stem,
                    "correct": correct_long[0][3],
                    "clen": correct_long[0][1],
                    "others": [{"n": x[0], "len": x[1], "t": x[3]} for x in lens if not x[2]],
                })
    return res

def main():
    files = sorted(glob.glob(os.path.join(BASE, "*.md")))
    total = 0
    out = {}
    for fp in files:
        name = os.path.basename(fp)
        r = scan_file(fp)
        if r:
            out[name] = r
            total += len(r)
    print(json.dumps({"total": total, "by_file": {k: len(v) for k, v in out.items()}}, ensure_ascii=False))
    with open(os.path.join(os.path.dirname(__file__), "findings.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
