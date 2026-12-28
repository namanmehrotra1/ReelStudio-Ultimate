from pathlib import Path
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import editor as e,timeline
from unittest.mock import patch
def test():
    with tempfile.TemporaryDirectory(dir=e.ROOT) as tmp:
        root=Path(tmp)
        for d in ('Edited','Reference','Raw','Jobs','AnalysisCache'): (root/d).mkdir()
        with patch.object(e,'ROOT',root),patch.object(e,'OUT',root/'Edited'):
            f='Raw/test.mp4'
            e.run(*e.F,'-f','lavfi','-i','testsrc2=s=128x72:r=30:d=101','-c:v','libx264','-preset','ultrafast',root/f)
            tracks=dict(frames=[[i/30,.5,'',None] for i in range(3030)],fps=30)
            for n in [10,15,20,35,100]:
                ref=f'Reference/{n}.mp4'
                e.run(*e.F,*e.inp(root/f),'-t',n,'-c','copy',root/ref)
                with patch.object(e,'track_subjects',return_value=tracks):
                    result=e.edit_reel(reference=ref,files=[f],final=False)
                duration=timeline.seconds(result['file'])
                print(n,duration,result['attempt'],flush=True)
                assert abs(duration-n)<1/30 and result['attempt']==0
            try:timeline.runtime(ref,['Reference/10.mp4'],30)
            except ValueError as exc:print('PASS short raw',exc)
            else:raise AssertionError()
if __name__=='__main__':test()
