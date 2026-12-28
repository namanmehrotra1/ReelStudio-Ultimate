import json,math,hashlib,uuid
from pathlib import Path
import numpy as np

def seconds(file):
    import editor as e
    p=e.media(file)
    meta=json.loads(e.run('ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=duration','-of','json',*e.inp(p)))
    return float(meta['streams'][0].get('duration') or e.probe(p)['seconds'])

def runtime(ref,files,fps,requested=None):
    target=seconds(ref)
    if requested is not None:
        import editor as e
        target=min(target,e.num(requested,.1,86400))
    target=round(target*fps)/fps
    available=sum(seconds(f) for f in dict.fromkeys(files))
    if available+.5/fps<target:raise ValueError(f'Reference needs {target:.2f}s of video. Raw has {available:.2f}s. Add {target-available:.2f}s more to avoid repeating or stretching footage.')
    return target

def scan(file):
    import editor as e
    p=Path(e.media(file));st=p.stat()
    cache=e.ROOT/'AnalysisCache';cache.mkdir(exist_ok=True)
    dest=cache/(hashlib.sha256(f'visible4:{p}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()+'.json')
    if dest.exists():return json.loads(dest.read_text())
    raw=e.run(*e.F,*e.inp(p),'-an','-vf','fps=8,scale=128:160,format=gray','-f','rawvideo','pipe:1')
    img=np.frombuffer(raw,np.uint8).reshape(-1,160,128)
    if not len(img):raise ValueError('Reference has no readable video')
    sample=img[::max(1,len(img)//80)]
    mask=np.percentile(sample,95,axis=0)>6
    y=np.where(mask.mean(1)>.03)[0];x=np.where(mask.mean(0)>.03)[0]
    crop=[0,160,0,128]
    if len(y)>28 and len(x)>24:
        if min(y[0],159-y[-1])>3:crop[:2]=[int(y[0]),int(y[-1])+1]
        if min(x[0],127-x[-1])>3:crop[2:]=[int(x[0]),int(x[-1])+1]
    a,b,c,d=crop;pic=img[:,a:b,c:d]
    luma=pic.mean((1,2))
    diff=np.abs(np.diff(pic.astype(np.int16),axis=0)).mean((1,2))
    cuts=[(int(i)+1)/8 for i in np.where(diff>max(22,np.median(diff)*7))[0]] if len(diff) else []
    # Track broad exposure changes separately from high-frequency motion.
    light=[round(float(np.median(luma[i:i+4])),3) for i in range(0,len(luma),4)]
    motion=[round(float(np.median(diff[i:i+4])),4) for i in range(0,len(diff),4)]
    result=dict(crop=crop,light=light,motion=motion,median=float(np.median(luma)),possible_edges=cuts,slow_at=None)
    if len(motion)>=12 and not cuts:
        for i in range(6,len(motion)-5):
            before=np.median(motion[i-6:i]);after=np.median(motion[i:i+6])
            if motion[i]<before*.55 and before>.25 and .02<after<before*.43 and np.median(motion[i:])<before*.5:
                result['slow_at']=i/2;break
    tmp=dest.with_suffix('.'+uuid.uuid4().hex);tmp.write_text(json.dumps(result));tmp.replace(dest)
    return result

def effect_curve(report,start,end,source,strength):
    mid=report['median'];values=report['light']
    if source<1 or mid<2:return []
    # Predict a highlight-preserving gamma from visible-picture exposure.
    base=float(np.clip(math.log(max(8,min(230,source))/255)/math.log(min(225,max(10,mid))/255),.57,1.4))
    base=1+(base-1)*min(1,strength)
    result=[]
    for i in range(max(0,int(start*2)-1),min(len(values),int(end*2)+2)):
        t=max(0,i*.5+.25-start)
        target=float(np.clip(base*(1+.33*(values[i]/mid-1)),.41,1.5))
        if result and t==result[-1][0]:result.pop()
        result.append([round(t,4),round(target,4)])
    if len(result)>32:
        result=[result[i] for i in np.linspace(0,len(result)-1,32,dtype=int)]
    return result

def filter_curve(c):
    import editor as e
    pts=c.get('exposure_keys',[])
    if not pts:return ''
    pts=[(e.num(t),e.num(v,.35,1.6)) for t,v in pts]
    expr=str(pts[0][1])
    for (t,a),(u,b) in zip(pts,pts[1:]):
        if u>t and abs(b-a)>.0005:expr+=f'+({b-a:.5f})*clip((t-{t})/{u-t:.5f},0,1)'
    return ",eq=gamma='"+expr+"':eval=frame"

def match(clips,ref,points,tracks,fps,decision,report):
    import editor as e
    slow=report.get('slow_at')
    # A sustained drop in visible motion is a pacing cue, not proof of exact source speed.
    if len(clips)==1 and slow and slow>1 and points[-1]-slow>1.5:
        c=clips[0];duration=points[-1];end=round(slow*fps)/fps
        timeline=[0,end-1,end,duration];parts=[];at=c['start']
        for a,b,(x,y) in zip(timeline,timeline[1:],[(1,1),(1,.62),(.62,.62)]):
            length=(b-a)*((y-x)/math.log(y/x) if x!=y else x)
            parts.append(dict(c,start=at,duration=length,speed=x,speed_end=y,interpolate=False))
            at+=length
        clips[:]=parts
    clock=0
    for c in clips:
        x=c['speed'];y=c['speed_end']
        length=c['duration']*(math.log(y/x)/(y-x) if x!=y else 1/x)
        src=e.analyze_media(c['file'],False)
        c['exposure_keys']=effect_curve(report,clock,clock+length,src['brightness'],decision.get('strength',1))
        if c['exposure_keys']:
            c['grade'].update(brightness=0,contrast=1,gamma=1)
        c['timeline_start']=round(clock,5);clock+=length
    return clock
