from pathlib import Path
import json, hashlib
def plan(reference):
    import editor as e
    a=e.analyze_reference(reference); level=a['complexity_level']
    from advanced import analyze_media, music
    visual=analyze_media(reference,deep=True)
    rate=max(0,len(visual['scenes'])-1)/max(a['analyzed_seconds'],.1)
    level=max(level, 4 if rate>=1.5 else 3 if rate>=.7 else 2 if rate>=.25 else 1)
    audio=music(reference) if any(t['codec_type']=='audio' for t in a['metadata']['streams']) else {}
    return dict(reference=reference,level=level,visual=visual,audio=audio,policy=dict(frame_batches=a['sample_batches'],scene_detection=True,optical_flow_candidates=level>=3,subject_inspection=level>=2,refinement_limit=[1,2,3,4][level-1],model_preference=['fast_tool_capable','balanced_vision','strong_vision_reasoning','strong_vision_reasoning'][level-1],encoder='cpu',crf=16),note='Automatic selection uses local tracking and optional free model ranking. Enable interpolation only for verified slow-motion need.')
def checkpoint(job,stage,data):
    import editor as e
    if stage not in ('analysis','recipe','draft','inspection','final','master','failure','checks','comparison'): raise ValueError('Invalid stage')
    root=e.ROOT/'Jobs'; root.mkdir(exist_ok=True)
    path=root/(hashlib.sha256(job.encode()).hexdigest()+'.json')
    state=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    state[stage]=data
    import uuid; tmp=path.with_suffix('.'+uuid.uuid4().hex); tmp.write_text(json.dumps(state),encoding='utf-8'); tmp.replace(path)
    return state
def resume(job):
    import editor as e
    path=e.ROOT/'Jobs'/(hashlib.sha256(job.encode()).hexdigest()+'.json')
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

