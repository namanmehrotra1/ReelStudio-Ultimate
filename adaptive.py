import json, statistics, hashlib
from pathlib import Path
def analyze(file):
    import editor as e
    path=e.media(file); st=Path(path).stat()
    key=hashlib.sha256(f'full-v2:{path}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()
    cache=e.ROOT/'AnalysisCache'; cache.mkdir(exist_ok=True)
    dest=cache/(key+'.json')
    if dest.exists(): return json.loads(dest.read_text())
    meta=e.probe(path); duration=meta['seconds']
    raw=e.run(*e.F,*e.inp(path),'-t',duration,'-an','-vf','fps=12,scale=64:36,format=gray','-f','rawvideo','pipe:1')
    n=2304; frames=[raw[i:i+n] for i in range(0,len(raw)-n+1,n)]
    diffs=[sum(abs(x-y) for x,y in zip(a,b))/n for a,b in zip(frames,frames[1:])]
    median=statistics.median(diffs) if diffs else 0
    events=[round((i+1)/12,3) for i,d in enumerate(diffs) if d>max(22,median*3)]
    cuts=[]
    for t in events:
        if not cuts or t-cuts[-1]>.25: cuts.append(t)
    rate=len(cuts)/max(duration,.1); motion=sum(diffs)/max(len(diffs),1)
    score=min(100,round(rate*45+motion*2.5))
    level=1 if score<20 else 2 if score<40 else 3 if score<65 else 4
    budget=[6,12,20,30][level-1]
    times={round(duration*(i+.5)/budget,3) for i in range(budget)}
    for t in cuts:
        for offset in (-.12,0,.12): times.add(round(max(0,min(duration-.04,t+offset)),3))
    times=sorted(times)
    if len(times)>40: times=[times[round(i*(len(times)-1)/39)] for i in range(40)]
    result=dict(file=file,metadata=meta,analyzed_seconds=duration,complexity_level=level,score=score,visual_change_candidates=cuts,mean_frame_difference=round(motion,2),sample_batches=[times[i:i+5] for i in range(0,len(times),5)],timing=e.timing(file,0,min(90,duration)),limitations='Heuristic visual changes, not verified cuts or effects; camera motion can raise score. Inspect samples before choosing effects.')
    dest.write_text(json.dumps(result),encoding='utf-8')
    return result

