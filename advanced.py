import json, hashlib
from pathlib import Path
import numpy as np
import cv2
def analyze_media(file, deep=True):
    import editor as e
    from scenedetect import open_video, SceneManager, ContentDetector
    p=Path(e.media(file)); st=p.stat()
    key=hashlib.sha256(f'cv2-v1:{p}:{st.st_size}:{st.st_mtime_ns}:{deep}'.encode()).hexdigest()
    cache=e.ROOT/'AnalysisCache'; cache.mkdir(exist_ok=True); dest=cache/(key+'.json')
    if dest.exists(): return json.loads(dest.read_text())
    cap=cv2.VideoCapture(str(p)); fps=cap.get(cv2.CAP_PROP_FPS) or 30
    count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); stats=[]; prev=None; motion=[]
    for i in np.linspace(0,max(0,count-1),min(30,max(1,count)),dtype=int):
        cap.set(cv2.CAP_PROP_POS_FRAMES,int(i)); ok,frame=cap.read()
        if not ok: continue
        frame=cv2.resize(frame,(320,180)); hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV); gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        stats.append([float(gray.mean()),float(gray.std()),float(hsv[:,:,1].mean()),float(cv2.Laplacian(gray,cv2.CV_64F).var())])
        if prev is not None: motion.append(float(cv2.absdiff(gray,prev).mean()))
        prev=gray
    cap.release()
    if not stats: raise ValueError('No readable frames')
    scenes=[]
    if deep:
        video=open_video(str(p)); manager=SceneManager(); manager.add_detector(ContentDetector(threshold=27,min_scene_len=max(2,int(fps*.18))))
        manager.detect_scenes(video=video)
        scenes=[[a.get_seconds(),b.get_seconds()] for a,b in manager.get_scene_list(start_in_scene=True)]
    m=np.median(stats,axis=0).tolist()
    result=dict(file=file,scenes=scenes,brightness=m[0],contrast=m[1],saturation=m[2],sharpness=m[3],sample_motion=float(np.mean(motion)) if motion else 0,samples=len(stats))
    dest.write_text(json.dumps(result)); return result
def music(file):
    import editor as e
    p=Path(e.media(file)); st=p.stat(); key=hashlib.sha256(f'music-full-v2:{p}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()
    cache=e.ROOT/'AnalysisCache'; cache.mkdir(exist_ok=True); dest=cache/(key+'.json')
    if dest.exists(): return json.loads(dest.read_text())
    if e.probe(str(p))['seconds']<=90:
        previous=cache/(hashlib.sha256(f'music-v1:{p}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()+'.json')
        if previous.exists():return json.loads(previous.read_text())
    import librosa
    raw=e.run(*e.F,*e.inp(p),'-vn','-ac',1,'-ar',22050,'-f','f32le','pipe:1')
    y=np.frombuffer(raw,dtype=np.float32).copy(); sr=22050
    onset=librosa.onset.onset_strength(y=y,sr=sr)
    tempo,beats=librosa.beat.beat_track(onset_envelope=onset,sr=sr)
    result=dict(file=file,bpm=float(np.asarray(tempo).ravel()[0]),beats=librosa.frames_to_time(beats,sr=sr).tolist(),onsets=librosa.onset.onset_detect(onset_envelope=onset,sr=sr,units='time').tolist(),note='Estimated musical beat grid; verify against soundtrack.')
    dest.write_text(json.dumps(result)); return result
def match_grade(source,reference):
    a=analyze_media(source,False); b=analyze_media(reference,False)
    if abs(a['brightness']-b['brightness'])>45 or b['brightness']<15: return dict(brightness=0,contrast=1,saturation=1)
    clamp=lambda x,lo,hi:float(np.clip(x,lo,hi))
    return dict(brightness=clamp((b['brightness']-a['brightness'])/255,-.08,.08),contrast=clamp(b['contrast']/max(a['contrast'],1),.9,1.12),saturation=clamp(b['saturation']/max(a['saturation'],1),.85,1.15))

