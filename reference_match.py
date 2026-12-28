import cv2,numpy as np,json,hashlib,uuid
from pathlib import Path
def profile(file):
    import editor as e
    p=Path(e.media(file)); st=p.stat()
    key=hashlib.sha256(f'frame-v4:{p}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()
    cache=e.ROOT/'AnalysisCache';cache.mkdir(exist_ok=True)
    path=cache/(key+'.json')
    if path.exists():return json.loads(path.read_text())
    cap=cv2.VideoCapture(str(p)); fps=cap.get(cv2.CAP_PROP_FPS) or 30
    rows=[];prev=None;cuts=[];flashes=[]
    try:
        while True:
            ok,f=cap.read()
            if not ok:break
            f=cv2.resize(f,(144,144),interpolation=cv2.INTER_AREA)
            gray=cv2.cvtColor(f,cv2.COLOR_BGR2GRAY)
            sat=cv2.cvtColor(f,cv2.COLOR_BGR2HSV)[:,:,1]
            delta=dx=dy=residual=0.;scale=1.
            if prev is not None:
                delta=float(cv2.absdiff(prev,gray).mean()); residual=delta
                pts=cv2.goodFeaturesToTrack(prev,60,.015,5)
                if pts is not None and len(pts)>6:
                    dest,valid,err=cv2.calcOpticalFlowPyrLK(prev,gray,pts,None)
                    good=(valid.ravel()==1)&(err.ravel()<18)
                    if good.sum()>=6:
                        m,inliers=cv2.estimateAffinePartial2D(pts[good],dest[good],ransacReprojThreshold=1.6)
                        if m is not None and inliers.mean()>.55:
                            dx,dy=m[:,2]; scale=np.hypot(*m[0,:2])
                            warped=cv2.warpAffine(prev,m,(144,144),borderMode=cv2.BORDER_REPLICATE)
                            residual=float(cv2.absdiff(warped,gray).mean())
                if residual>25 and delta>28:cuts.append(round(len(rows)/fps,3))
            rows.append([round(float(x),4) for x in (gray.mean(),gray.std(),sat.mean(),delta,dx,dy,scale,residual)])
            prev=gray
    finally:cap.release()
    if not rows:raise ValueError('No video frames')
    a=np.array(rows);y=a[:,0];mid=np.median(a,axis=0)
    flashes=[round(i/fps,3) for i in range(1,len(y)-1) if y[i]-max(y[i-1],y[i+1])>32]
    motion=np.hypot(a[:,4],a[:,5])
    curve=[round(float(np.median(motion[i:i+max(1,int(fps/2))])),3) for i in range(0,len(rows),max(1,int(fps/2)))]
    report=dict(frames=len(rows),fps=fps,luma=mid[0],contrast=mid[1],saturation=mid[2],camera_motion=round(float(np.median(motion)),3),residual=mid[7],camera_speed_half_seconds=curve,cut_candidates=cuts,flash_candidates=flashes,dark_intervals=int(sum(y<3)),scale_change_p95=float(np.percentile(abs(a[:,6]-1),95)),frame_data=rows)
    temp=path.with_suffix('.'+uuid.uuid4().hex);temp.write_text(json.dumps(report));temp.replace(path)
    return report

def grade(source,ref,strength=1):
    import editor as e
    a=e.analyze_media(source,False);b=profile(ref)
    clamp=lambda x,l,h:float(np.clip(x,l,h))
    dif=b['luma']-a['brightness']
    # Preserve readable shadows even for nearly black reference material.
    return dict(brightness=clamp(dif/255*strength,-.035,.05),contrast=clamp(1+.15*(b['contrast']/max(1,a['contrast'])-1),.95,1.07),saturation=clamp(1+.35*strength*(b['saturation']/max(1,a['saturation'])-1),.72,1.15),gamma=clamp(1+dif*.002*strength,.88,1.1))

def compare(ref,draft,clips):
    a=profile(ref);b=profile(draft)
    delta={x:round(b[x]-a[x],3) for x in ('luma','contrast','saturation','camera_motion','residual')}
    if clips[0].get('exposure_keys'):
        from timeline import scan
        target=scan(ref);actual=scan(draft)
        gap=target['median']-actual['median']
        shift=float(np.clip(gap/160,-.055,.055)) if abs(gap)>2 else 0
        for c in clips:
            for pair in c['exposure_keys']:pair[1]=round(max(.39,min(1.55,pair[1]+shift)),4)
        return dict(reference_luma=target['median'],draft_luma=actual['median'],adjusted=bool(shift),gamma_shift=shift,reference_frames=a['frames'],draft_frames=b['frames'],slow_at=target['slow_at'])
    corrected=False
    for c in clips:
        g=c.get('grade')
        if not g:continue
        if abs(delta['luma'])>6:
            adjustment=float(np.clip(-delta['luma']/512,-.025,.025))
            g['brightness']=float(np.clip(g['brightness']+adjustment,-.06,.08));corrected=True
        if abs(delta['saturation'])>10:
            g['saturation']=float(np.clip(g['saturation']-delta['saturation']/500,.68,1.2));corrected=True
    return dict(draft=draft,delta=delta,adjusted=corrected,grade_after=[c.get('grade') for c in clips],reference_frames=a['frames'],draft_frames=b['frames'],reference_cuts=a['cut_candidates'],draft_cuts=b['cut_candidates'])
