import math
from fractions import Fraction

def edit_brief(reference=None):
    import editor as e
    from autocut import resolve_sources
    ref,files=resolve_sources(reference,None)
    p=e.editing_plan(ref)
    from timeline import seconds
    duration=seconds(ref)
    return dict(source_count=len(files),level=p['level'],seconds=duration,scenes=sum(a<duration for a,b in p['visual']['scenes']),bpm=p['audio'].get('bpm'),beats=[round(t,3) for t in p['audio'].get('beats',[]) if t<duration],styles=['cinematic','energetic','faithful'])

def grid(plan,duration,fps,style):
    beats=plan['audio'].get('beats',[])
    n=max(2,min(12,round(duration/(1.35 if style=='energetic' else 1.8))))
    points=[0]
    for i in range(1,n):
        target=duration*i/n
        near=min(beats,key=lambda t:abs(target-t),default=target)
        t=near if abs(near-target)<.41 else target
        if t-points[-1]>.68 and duration-t>.68: points.append(round(t*fps)/fps)
    return points+[duration]

def montage(tracks,plan,duration,fps,style):
    from autocut import select
    import editor as e
    cuts=grid(plan,duration,fps,style)
    longest=max(len(t['frames'])/t['fps'] for t in tracks.values())
    if max(b-a for a,b in zip(cuts,cuts[1:]))>longest: return None
    capacity=sum(len(t['frames'])/t['fps'] for t in tracks.values())
    spare=capacity>duration*1.45
    used=[]; route=[]; clips=[]
    for i,(a,b) in enumerate(zip(cuts,cuts[1:])):
        fx={1:'whip_left',4:'blur',7:'whip_right'}.get(i,'cut')
        if not spare or b-a+.2>longest: fx='cut'
        overlap=round(.133*fps)/fps if fx!='cut' else 0
        x,y=([(1.45,1),(1,1),(1,1.55),(1,1),(1.65,1),(1,1.28),(1,1)][i%7] if spare else (1,1))
        factor=(y-x)/math.log(y/x) if x!=y else x
        if (b-a+overlap)*factor>longest: x=y=factor=1
        length=(b-a+overlap)*factor
        f,start,method=select(tracks,length,used,1)
        used.append((f,start,start+length)); route.append(method)
        clips.append(dict(file=f,start=start,duration=length,speed=x,speed_end=y,transition=fx,transition_duration=overlap or .1,overlap_source=overlap*factor,fit='contain',gain=.85,look='cinematic',grade=dict(brightness=.013,contrast=1.02,saturation=1.09,gamma=1.045)))
    # Assign earlier moments to earlier beats when there is one take, retaining each beat's duration.
    if len(tracks)==1:
        f,t=next(iter(tracks.items())); rows=t['frames']; rate=t['fps']
        good=[r[0] for r in rows if r[3] and max(r[3][2:])<.99 and min(r[3][:2])>.01]
        if good:
            excess=good[-1]-good[0]-sum(c['duration'] for c in clips)
            if excess>=0:
                cursor=good[0]
                for c in clips:
                    c['start']=round(cursor*rate)/rate
                    cursor+=c['duration']+excess/(len(clips)-1)
    return clips,route
