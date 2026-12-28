import cv2,numpy as np,json,hashlib,uuid
from pathlib import Path
def track_subjects(file,samples=12):
    import editor as e
    p=Path(e.media(file,True)); st=p.stat()
    samples=min(30,max(2,int(samples)))
    cache=e.ROOT/'AnalysisCache'/(hashlib.sha256(f'hybrid3:{p}:{st.st_mtime_ns}:{st.st_size}:{samples}'.encode()).hexdigest()+'.json')
    if cache.exists(): return json.loads(cache.read_text())
    anchors,models=local_anchors(e,file,samples)
    cap=cv2.VideoCapture(str(p)); fps=cap.get(cv2.CAP_PROP_FPS) or 30
    byframe={round(a['time']*fps):a['detections'] for a in anchors}
    rows=[]; prev=box=None; conf=0; i=0; label=''
    try:
        while True:
            ok,f=cap.read()
            if not ok: break
            gray=cv2.cvtColor(cv2.resize(f,(384,216)),cv2.COLOR_BGR2GRAY)
            drift=0
            if box is not None:
                mask=np.zeros_like(gray)
                x,y,r,b=np.rint(box*[384,216,384,216]).astype(int)
                mask[y:b,x:r]=255
                pts=cv2.goodFeaturesToTrack(prev,60,.01,5,mask=mask)
                conf*=.994
                if pts is not None:
                    dest,status,err=cv2.calcOpticalFlowPyrLK(prev,gray,pts,None)
                    delta=(dest-pts).reshape(-1,2)[(status.ravel()==1)&(err.ravel()<22)]
                    if len(delta)>=4:
                        dx,dy=np.median(delta,axis=0)
                        drift=float(np.hypot(dx,dy))
                        box=np.clip(box+np.tile([dx/384,dy/216],2),0,1)
                    else: conf*=.6
                else: conf*=.6
                if conf<.16: box=None
            if byframe.get(i):
                def score(d):
                    a,b,c,h=d['box']
                    return d['confidence']+(c-a)*(h-b)+.2*(d['label']==label)+.2*(d['label'] in ('motorcycle','person'))-(np.mean(abs(box-d['box'])) if box is not None else 0)
                best=max(byframe[i],key=score)
                box=np.array(best['box']); conf=best['confidence']; label=best['label']
            sharp=cv2.Laplacian(gray,cv2.CV_32F).var()
            quality=float(min(1,sharp/150)*.23+.14*(18<gray.mean()<235)+(.55*conf if box is not None else 0)+.08*min(drift/2,1))
            rows.append([round(i/fps,4),round(quality,4),label if box is not None else '',box.round(4).tolist() if box is not None else None])
            prev=gray; i+=1
    finally: cap.release()
    if not rows: raise ValueError('No readable frames')
    result=dict(file=file,fps=fps,columns=['second','score','label','box'],frames=rows,models=models,anchors=len(anchors))
    tmp=cache.with_suffix('.'+uuid.uuid4().hex); tmp.write_text(json.dumps(result)); tmp.replace(cache)
    return result

def local_anchors(e,file,samples):
    try:
        anchors=e.detect_subjects(file,samples)['samples']
        models=['YOLOX']
    except Exception:
        anchors=[]; models=[]
    if samples<20 and any(a['detections'] for a in anchors): return anchors,models
    path=__import__('pathlib').Path(__file__).resolve().parent/'Models'/'yunet.onnx'
    if not path.exists(): return anchors,models
    cap=cv2.VideoCapture(e.media(file,True))
    try:
        fps=cap.get(cv2.CAP_PROP_FPS) or 30
        count=max(1,int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        if not anchors: anchors=[dict(time=float(i/fps),detections=[]) for i in np.linspace(0,count-1,samples,dtype=int)]
        detector=cv2.FaceDetectorYN_create(str(path),'',(320,320),.8,.3,50)
        for a in anchors:
            if any(d['label']=='person' and d['confidence']>.6 for d in a['detections']): continue
            cap.set(cv2.CAP_PROP_POS_FRAMES,round(a['time']*fps))
            ok,f=cap.read()
            if not ok: continue
            h,w=f.shape[:2]; k=480/max(h,w)
            w,h=max(32,int(w*k)),max(32,int(h*k))
            detector.setInputSize((w,h))
            _,faces=detector.detect(cv2.resize(f,(w,h)))
            if 'YuNet' not in models: models.append('YuNet')
            if faces is None: continue
            for face in faces:
                x,y,b,d=face[:4]
                a['detections'].append(dict(label='face',confidence=float(face[-1])*.72,box=np.clip([x/w,y/h,(x+b)/w,(y+d)/h],0,1).tolist()))
    except (cv2.error,AttributeError): pass
    finally: cap.release()
    return anchors,models
