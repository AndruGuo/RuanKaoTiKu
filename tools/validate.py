#!/usr/bin/env python3
"""RuanKaoTiKu 题库质量门禁。

用法（在仓库任意位置）:
    python3 tools/validate.py            # 校验当前仓库
    python3 tools/validate.py /path/to/RuanKaoTiKu   # 指定仓库路径（默认取脚本所在目录的上级）

校验内容：
  - 各题库文件题号连续、每题 4 个选项且恰有 1 个 [x]
  - 每题 NOTE 中含【考点】与【详解】
  - 文件头部「共 N 题」与实际题数一致
  - README 目录表中的题量与各文件实际题数一致
  - 疑似缺图题、乱码检查（告警级）
  - 输出答案分布与「答案=唯一最长选项」比例（随机基准约 25%）

退出码：0 = PASS，1 = FAIL（有错误项）。
"""
import re, glob, sys, os

repo = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(repo)
errs, warns = [], []
files = sorted(glob.glob('题库/[0-9][0-9]_*.md')) + sorted(glob.glob('题库/回忆版/*.md'))
dist = {'A':0,'B':0,'C':0,'D':0}; total = 0
longest_ans = 0; longest_cnt = 0
for f in files:
    txt = open(f, encoding='utf-8').read()
    if '\ufffd' in txt: errs.append(f'{f}: 乱码')
    blocks = [b for b in re.split(r'\n(?=\d+\. \[)', txt) if re.match(r'\d+\. \[', b)]
    nums = [int(re.match(r'(\d+)\.', b).group(1)) for b in blocks]
    if nums != list(range(1, len(nums)+1)):
        brk = [n for i,n in enumerate(nums) if i and n != nums[i-1]+1]
        errs.append(f'{f}: 题号不连续 {brk[:5]}')
    for b in blocks:
        total += 1
        opts = re.findall(r'^\s+([1-4])\. \[(x| )\] (.*)$', b, re.M)
        if len(opts) != 4: errs.append(f'{f}: 选项数异常 @ {b[:25]}')
        xs = [o for o in opts if o[1]=='x']
        if len(xs) != 1: errs.append(f'{f}: [x]数量{len(xs)} @ {b[:25]}')
        if xs: dist['ABCD'[int(xs[0][0])-1]] += 1
        if not re.search(r'> \[!NOTE\].*【考点】.*【详解】', b): errs.append(f'{f}: NOTE缺失/格式 @ {b[:25]}')
        if re.search(r'如下图|如下表|程序如下', b.split('\n')[0]) and '（原卷配图' not in b and '文字复原' not in b and '如下步骤' not in b:
            warns.append(f'{f}: 疑似缺图题 @ {b[:30]}')
        if len(opts)==4:
            xs=[i for i,o in enumerate(opts) if o[1]=='x']
            if xs:
                lens=[len(o[2].strip()) for o in opts]
                ci=xs[0]
                if lens[ci]==max(lens) and lens.count(max(lens))==1:
                    longest_ans+=1
                longest_cnt+=1
    m = re.search(r'共(\d+)题', txt[:2000])
    if m and int(m.group(1)) != len(blocks): errs.append(f'{f}: 头部题数{m.group(1)}≠实际{len(blocks)}')

# README 目录表题量对账
rd = open('README.md', encoding='utf-8').read()
for f in files:
    name = os.path.basename(f)
    m = re.search(r'\[%s\]\(题库/[^)]+\)\s*\|[^|]+\| (\d+) ' % re.escape(name), rd)
    if m:
        actual = len([b for b in re.split(r'\n(?=\d+\. \[)', open(f,encoding='utf-8').read()) if re.match(r'\d+\. \[', b)])
        if int(m.group(1)) != actual: errs.append(f'README {name}: 写{m.group(1)} 实际{actual}')

print(f'总题数: {total}（含回忆版）')
print(f'答案分布: A {dist["A"]} / B {dist["B"]} / C {dist["C"]} / D {dist["D"]}')
for e in errs: print('❌', e)
for w in warns: print('⚠️', w)
print('答案=唯一最长选项比例:', f'{longest_ans}/{longest_cnt} = {longest_ans/max(longest_cnt,1)*100:.1f}%（随机基准≈25%）')
print('门禁结果:', 'PASS ✅' if not errs else f'FAIL ❌ ({len(errs)} 处)')
sys.exit(1 if errs else 0)
