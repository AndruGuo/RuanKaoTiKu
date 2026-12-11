#!/usr/bin/env python3
import re, sys, os, json
BASE='/tmp/obs/RuanKaoTiKu/题库'
def audit(fn):
    lines=open(os.path.join(BASE,fn),encoding='utf-8').read().split('\n')
    qs=[]; cur=None
    for i,l in enumerate(lines,1):
        m=re.match(r'^(\d+)\. \[( |x)\] (.*)',l)
        if m:
            cur={'num':int(m.group(1)),'stem':m.group(3),'ans':None,'opts':[]}
            qs.append(cur)
            continue
        m=re.match(r'^\s+\d\. \[( |x)\] (.*)',l)
        if m and cur:
            cur['opts'].append(m.group(2))
            if m.group(1)=='x': cur['ans']=len(cur['opts'])
    rep={}
    m=re.search(r'共 (\d+) 题',lines[2] if len(lines)>2 else '')
    rep['header_count']=int(m.group(1)) if m else None
    rep['actual']=len(qs)
    nums=[q['num'] for q in qs]
    rep['nums_ok']= nums==list(range(1,len(qs)+1))
    issues=[]
    for q in qs:
        if len(q['opts'])!=4: issues.append((q['num'],'opts=%d'%len(q['opts'])))
        if q['ans'] is None: issues.append((q['num'],'no-x'))
        lens=[len(o) for o in q['opts']]
        mx=max(lens)
        longest=[i+1 for i,x in enumerate(lens) if x==mx]
        if longest==[q['ans']]: issues.append((q['num'],'ans=唯一最长 lens=%s'%lens))
    rep['issues']=issues
    dist={1:0,2:0,3:0,4:0}
    for q in qs: dist[q['ans']]+=1
    rep['dist']=dist
    text='\n'.join(lines)
    imgs=re.findall(r'!\[\]\((图/[^)]+)\)',text)
    rep['missing_imgs']=[p for p in imgs if not os.path.exists(os.path.join(BASE,p))]
    rep['note_count']=len(re.findall(r'> \[!NOTE\]',text))
    print(json.dumps(rep,ensure_ascii=False))
for f in sys.argv[1:]:
    print('====',f); audit(f)
