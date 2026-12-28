import cv2,numpy as np
from functools import lru_cache
@lru_cache(maxsize=1)
def session():
    import editor as e, onnxruntime as ort
    opt=ort.SessionOptions(); opt.intra_op_num_threads=2
    return ort.InferenceSession(str(e.ROOT/'Models'/'yolox.onnx'),sess_options=opt,providers=['CPUExecutionProvider'])
def detect_subjects(file,samples=8):
    import editor as e
    sess=session(); cap=cv2.VideoCapture(e.media(file)); fps=cap.get(cv2.CAP_PROP_FPS) or 30; count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    grid=np.concatenate([np.stack(np.meshgrid(np.arange(640//s),np.arange(640//s)),axis=-1).reshape(-1,2) for s in (8,16,32)])
    stride=np.concatenate([np.full((640//s)**2,s) for s in (8,16,32)])
    result=[]
    for i in np.linspace(0,max(0,count-1),min(30,max(1,int(samples))),dtype=int):
        cap.set(cv2.CAP_PROP_POS_FRAMES,int(i)); ok,f=cap.read()
        if not ok: continue
        h,w=f.shape[:2]; r=min(640/w,640/h); img=np.full((640,640,3),114,np.uint8); img[:int(h*r),:int(w*r)]=cv2.resize(f,(int(w*r),int(h*r)))
        pred=sess.run(None,{'images':img.transpose(2,0,1)[None].astype(np.float32)})[0][0]
        xy=(pred[:,:2]+grid)*stride[:,None]; wh=np.exp(np.clip(pred[:,2:4],-10,10))*stride[:,None]; boxes=np.concatenate([xy-wh/2,wh],axis=1)/r
        scores=pred[:,4,None]*pred[:,5:]; cls=scores.argmax(1); conf=scores.max(1); det=[]
        for k,name in [(0,'person'),(1,'bicycle'),(2,'car'),(3,'motorcycle'),(5,'bus'),(7,'truck')]:
            ids=np.where((cls==k)&(conf>=.35))[0]
            if not len(ids): continue
            keep=cv2.dnn.NMSBoxes(boxes[ids].tolist(),conf[ids].tolist(),.35,.45)
            for j in np.asarray(keep).reshape(-1):
                ix=ids[int(j)]; x,y,bw,bh=boxes[ix]; det.append(dict(label=name,confidence=float(conf[ix]),box=[float(np.clip(x/w,0,1)),float(np.clip(y/h,0,1)),float(np.clip((x+bw)/w,0,1)),float(np.clip((y+bh)/h,0,1))]))
        result.append(dict(time=float(i/fps),detections=det))
    cap.release(); return dict(file=file,samples=result,note='Independent sampled detections, not continuous tracking.')

