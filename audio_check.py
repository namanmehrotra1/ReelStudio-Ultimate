import editor as e,numpy as np,json
from pathlib import Path
from scipy.signal import correlate
def check(master):
    recipe=json.loads(Path(e.media(master)).with_suffix('.json').read_text())
    c=recipe['clips'][0]
    def pcm(file,start=0):
        return np.frombuffer(e.run(*e.F,'-ss',start,*e.inp(e.media(file)),'-t',11.7,'-vn','-ar',12000,'-ac',1,'-f','f32le','pipe:1'),dtype=np.float32)
    mix=pcm(master)
    results={}
    for key,data in [('original',pcm(c['file'],c['start'])),('reference',pcm(recipe['audio'][0]['file']))]:
        n=min(len(mix),len(data))
        x=correlate(mix[:n],data[:n],mode='full')[n-1201:n+1200]
        results[key]=dict(peak=float(x.max()/(np.linalg.norm(mix[:n])*np.linalg.norm(data[:n]))),lag_ms=float((x.argmax()-1200)/12),rms=float(np.std(data)))
    print(results)
    print([(p.name,p.stat().st_size) for p in e.ROOT.glob('Tools/*zip')])
    return results
