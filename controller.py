import hashlib,json,copy
from pathlib import Path

def verify(result,social=False,sound=False):
    import editor as e
    q=e.inspect_output(result['instagram_file' if social else 'file'])
    info=q['metadata']
    bad=not q['decode_ok'] or abs(info['seconds']-result['seconds'])>.18 or not all(any(t['codec_type']==k for t in info['streams']) for k in ('audio','video'))
    for line in q['findings']:
        if 'black_start:' in line or 'freeze_start:' in line: bad=True
        if sound and 'max_volume:' in line and float(line.split('max_volume:')[1].split()[0])<-65: bad=True
    q['passed']=not bad
    return q

def execute_recipe(job,clips,audio=None,reference=None,final=True,fps=30,progress=None):
    notify=progress or (lambda message:None)
    import editor as e
    from workflow import checkpoint,resume
    clips=copy.deepcopy(clips); audio=audio or []
    files=[c['file'] for c in clips]+[a['file'] for a in audio]+([reference] if reference else [])
    identities=[]
    for f in files:
        p=Path(e.media(f)); st=p.stat(); identities.append([str(p),st.st_size,st.st_mtime_ns])
    key=job+':'+hashlib.sha256(json.dumps([identities,clips,audio,reference,fps,'ultimate2'],sort_keys=True).encode()).hexdigest()
    state=resume(key)
    sound=any(a.get('gain',1)>0 for a in audio)
    if final and 'final' in state:
        r=state['final']
        try:
            if all(verify(r,s,sound)['passed'] for s in [False,True]): return r
        except Exception: pass
    if reference:
        for c in clips:
            if 'grade' not in c: c['grade']=e.match_grade(c['file'],reference)
    for attempt in range(2):
        recipe=dict(clips=clips,audio=audio,attempt=attempt,fps=fps)
        reuse=state.get('recipe')==recipe and state.get('draft',{}).get('attempt')==attempt
        checkpoint(key,'recipe',recipe)
        try:
            notify('Checking draft...' if reuse else 'Rendering draft from originals...')
            draft=state['draft'] if reuse and (e.ROOT/state['draft']['file']).is_file() else e.render(clips,audio=audio,final=False,fps=fps,encoder='auto')
            draft['attempt']=attempt
            checkpoint(key,'draft',draft)
            q=verify(draft,sound=sound)
            checkpoint(key,'inspection',q)
            if q['passed']: break
            raise RuntimeError('Draft failed quality checks: '+str(q['findings'])[:400])
        except Exception as exc:
            checkpoint(key,'failure',dict(attempt=attempt,error=str(exc)[:600]))
            if attempt: raise
            for c in clips:
                c.update(transition='cut',interpolate=False,fit='contain',look='natural')
                c.pop('grade',None);c.pop('exposure_keys',None)
            if job.startswith('auto-'):
                for i,c in enumerate(clips):
                    if i and c.get('overlap_source'): c['duration']-=c['overlap_source']
    if reference and clips[0].get('match_reference'):
        from reference_match import compare
        notify('Comparing draft with reference and refining color...')
        comparison=compare(reference,draft['file'],clips)
        checkpoint(key,'comparison',comparison)
        draft['comparison']=comparison
    if not final: return draft
    r=state.get('master',{}) if reuse else {}
    if not r or not (e.ROOT/r['file']).is_file() or not r.get('instagram_file') or not (e.ROOT/r['instagram_file']).is_file():
        notify("Rendering master and Instagram copy. This can take several minutes...")
        r=e.render(clips,audio=audio,final=True,fps=fps)
        checkpoint(key,'master',r)
    if not r.get('instagram_file'): raise RuntimeError(r.get('instagram_error','Missing Instagram output'))
    notify("Checking both exported files...")
    checks=[verify(r,s,sound) for s in [False,True]]
    checkpoint(key,'checks',checks)
    if not all(q['passed'] for q in checks): raise RuntimeError('Export validation failed: '+str(checks)[:800])
    r.update(draft=draft['file'],corrected=bool(attempt),job_key=key)
    checkpoint(key,'final',r)
    return r
