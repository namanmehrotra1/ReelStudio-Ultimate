import json,math,hashlib,os
from fractions import Fraction
from pathlib import Path
import numpy as np

def boundaries(plan,seconds,fps):
    beats=plan['audio'].get('beats',[])
    points=[0]
    for start,end in plan['visual']['scenes'][1:]:
        beat=min(beats,key=lambda b:abs(b-start),default=start)
        t=beat if abs(start-beat)<.115 else start
        t=round(t*fps)/fps
        if t-points[-1]>=.35 and seconds-t>=.35: points.append(t)
    return points+[seconds]

def select(tracks,length,used,level):
    choices=[]
    for file,track in tracks.items():
        rows=track['frames']; fps=track['fps']; n=math.ceil(length*fps-1e-7)
        if n>len(rows): continue
        scores=np.array([r[1]-(.45 if r[3] and (max(r[3][2:])>.99 or min(r[3][:2])<.01) else 0) for r in rows])
        for f,a,b in used:
            if file==f: scores[int(a*fps):math.ceil(b*fps)]-=1
        sums=np.cumsum(np.r_[0.,scores])
        best=int(np.argmax(sums[n:]-sums[:-n]))
        choices.append(((sums[best+n]-sums[best])/n,file,best/fps))
    if not choices: raise ValueError('No source long enough for this shot')
    choices.sort(reverse=True)
    from ranking import choose
    index,model=choose(level,[round(float(c[0]),3) for c in choices[:6]])
    return (*choices[index][1:],model)

def resolve_sources(reference,files):
    import editor as e
    from workflow import checkpoint
    def videos(folder):
        found=[]
        for p in sorted(e.folder(folder).iterdir(),key=lambda x:x.stat().st_mtime_ns,reverse=True):
            if p.suffix.lower() not in {'.mp4','.mov','.mkv','.webm','.m4v'}: continue
            f=folder+'/'+p.name
            if any(s['codec_type']=='video' for s in e.probe(e.media(f))['streams']): found.append(f)
        return found
    refs=[reference] if reference else videos('Reference')
    files=files or videos('Raw')
    if not refs or not files: raise ValueError('Add a video to Reference and Raw')
    ref=refs[0]
    if not ref.startswith('Reference/'): raise ValueError('Use Reference/ video')
    return ref,files

def edit_reel(reference=None,files=None,final=True,seconds=None,soundtrack=None,style='faithful',export_id='',progress=None,decision=None):
    import editor as e
    from workflow import checkpoint
    from creative import montage
    if style not in ('cinematic','energetic','faithful'): raise ValueError('Unknown edit style')
    ref,files=resolve_sources(reference,files)
    plan=e.editing_plan(ref); level=plan['level']
    tracks={f:e.track_subjects(f,[12,16,22,30][level-1]) for f in files}
    fps=60 if all(t['fps']>=55 for t in tracks.values()) else 30
    import timeline
    duration=timeline.runtime(ref,files,fps,seconds)
    points=boundaries(plan,duration,fps)
    decision=decision or {}
    if style=='faithful':
        from reference_match import profile,grade
        if progress:progress('Analyzing camera motion, exposure and transitions...')
        metrics=profile(ref)
        plan['reference_metrics']={k:v for k,v in metrics.items() if k!='frame_data'}
        points=[0]+[round(a*fps)/fps for a,b in plan['visual']['scenes'][1:] if .15<a<duration-.15]+[duration]
    longest=max(len(t['frames'])/t['fps'] for t in tracks.values())
    creative=montage(tracks,plan,duration,fps,style) if style!='faithful' and len(points)<=3 and duration>=3 else None
    if creative:
        clips,route=creative
    else:
        clips=[]; used=[]; route=[]
    
        for a,b in zip(points,points[1:]):
            count=max(1,math.ceil((b-a)/max(.1,longest)-1e-7))
            for j in range(count):
                out=(round((b-a)*fps*(j+1)/count)-round((b-a)*fps*j/count))/fps
                transition='cut'; extra=0
                if style!='faithful' and clips and level>=3 and len(clips)%3==1 and out>=.5 and out+.2<longest:
                    transition='whip_left' if level==4 else 'dissolve'; extra=round(.1*fps)/fps
                ramp=style!='faithful' and level>=3 and len(clips)%3==2 and out>=.5
                speed,end=(.8,1.2) if ramp else (1,1)
                factor=(end-speed)/math.log(end/speed) if ramp else 1
                length=(out+extra)*factor
                file,start,model=select(tracks,length,used,1 if style=="faithful" else level)
                used.append((file,start,start+length)); route.append(model)
                clips.append(dict(file=file,start=start,duration=length,gain=.75,fit='contain',speed=speed,speed_end=end,look='cinematic' if level>1 and style!='faithful' else 'natural',transition=transition,transition_duration=extra or .1,overlap_source=extra*factor,interpolate=ramp and tracks[file]['fps']*.8<fps))
    if style=='faithful':
        for c in clips:
            c['grade']=grade(c['file'],ref,decision.get('strength',1))
            c['gain']=decision.get('original',.85)
            c['match_reference']=True
        report=timeline.scan(ref)
        plan['visible_picture']=report
        timeline.match(clips,ref,points,tracks,fps,decision,report)
        plan['target_seconds']=duration
    audio=[dict(file=soundtrack or ref,gain=decision.get('music',.65))] if soundtrack or plan['audio'] else []
    job='auto-'+hashlib.sha256(json.dumps([ref,clips,audio],sort_keys=True).encode()).hexdigest()[:16]
    if export_id: job+='-'+export_id
    checkpoint(job,'analysis',dict(plan=plan,route=route,files=files,detectors=[t.get('models',[]) for t in tracks.values()]))
    checkpoint(job,'recipe',dict(clips=clips,audio=audio))
    result=e.execute_recipe(job,clips,audio,ref,final,fps,progress)
    checkpoint(job,'final' if final else 'draft',result)
    return dict(job=job,style=style,level=level,shots=len(points)-1 if style=="faithful" else len(clips),routing=route,**result)
