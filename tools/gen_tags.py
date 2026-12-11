#!/usr/bin/env python3
"""RuanKaoTiKu 全库【标签】自动生成器。

从每题 NOTE 的【考点】字段归一出知识点、从题干行尾难度符号归一难度、
按文件归属定来源，在 NOTE 行尾追加：
    ｜【标签】 知识点:<考点归一> ｜ 难度:易|中|难 ｜ 来源:真题|回忆版|AI新编|模拟

难度口径（与题库题干行尾符号一致）：
    💪 = 难，⚔ = 中，无符号 = 易。
来源归属：
    题库/回忆版/*.md          -> 回忆版
    16/17/18/19/20/21/24/25/26 -> AI新编（新编/特训/样板/网络题源变体）
    22 / 27 / 28               -> 模拟
    01~15 知识域卷             -> 真题

用法：python3 tools/gen_tags.py [仓库路径]     # 默认取脚本上级目录
已带【标签】的题自动跳过（可重复执行，幂等）。
"""
import re, glob, sys, os

repo = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(repo)

AI_NEW = {'29','16','17','18','19','20','21','24','25','26'}
MOCK = {'22','27','28'}

def source_of(path):
    p = path.replace('\\', '/')
    if p.startswith('题库/回忆版/'):
        return '回忆版'
    m = re.match(r'题库/(\d+)_', p)
    if not m:
        return '真题'
    n = m.group(1)
    if n in MOCK: return '模拟'
    if n in AI_NEW: return 'AI新编'
    return '真题'

def normalize_kp(kp):
    kp = re.sub(r'（[^）]*）', '', kp)          # 去括注（真题出处等）
    kp = re.sub(r'^(辨析|理解|记忆|概念|计算)[:：]\s*', '', kp)
    kp = re.split(r'｜|；|，易混', kp)[0]
    kp = kp.rstrip(' 　。；，')
    return kp[:40] if kp else '未标注考点'

changed_files = 0; total = 0; tagged = 0; skipped = 0
files = sorted(glob.glob('题库/[0-9][0-9]_*.md')) + sorted(glob.glob('题库/回忆版/*.md'))
for f in files:
    txt = open(f, encoding='utf-8').read()
    out = []; modified = False
    cur_diff = '易'
    for line in txt.split('\n'):
        qm = re.match(r'^\d+\. \[ \] ', line)
        if qm:
            cur_diff = '难' if '💪' in line else ('中' if '⚔' in line else '易')
        elif '> [!NOTE]' in line:
            total += 1
            if '【标签】' in line:
                skipped += 1
            else:
                kp = re.search(r'【考点】([^｜]*)', line)
                kp = normalize_kp(kp.group(1)) if kp else '未标注考点'
                tag = f'｜【标签】 知识点:{kp} ｜ 难度:{cur_diff} ｜ 来源:{source_of(f)}'
                line = line.rstrip() + tag
                tagged += 1; modified = True
        out.append(line)
    if modified:
        open(f, 'w', encoding='utf-8').write('\n'.join(out))
        changed_files += 1

print(f'共 {total} 题：本次写入标签 {tagged}，已有跳过 {skipped}；改动 {changed_files} 个文件')
