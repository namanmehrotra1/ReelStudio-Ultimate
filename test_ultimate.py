import sys,json,subprocess,tempfile,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import editor as e,ranking,autocut
def main():
    commands=[dict(id=1,method='initialize'),dict(id=2,method='tools/list'),dict(id=3,method='tools/call',params=dict(name='resume_job',arguments=dict(job='health-check')))]
    r=subprocess.run([sys.executable,'-I',str(e.ROOT/'editor.py')],input=''.join(json.dumps(q)+'\n' for q in commands),capture_output=True,text=True,timeout=30,check=True)
    responses=list(map(json.loads,r.stdout.splitlines()))
    assert 'edit_reel' in [t['name'] for t in responses[1]['result']['tools']] and not responses[2]['result'].get('isError')
    print('PASS MCP',len(e.spec))
    def fake(method,path,token,data=None):
        if not data: return dict(data=[dict(id=m) for m in ['or/a/model-7b:free','or/a/model-70b:free','or/a/paid']])
        if data['model'].endswith('70b:free'): raise ValueError(429)
        return dict(choices=[dict(message=dict(content='1'))])
    with patch.dict(os.environ,ANTHROPIC_AUTH_TOKEN='mock'),patch.object(ranking,'request',fake):
        assert ranking.choose(4,[.85,.84])==(1,'or/a/model-7b:free')
        assert ranking.choose(2,[.8,.1])[0]==0
    print('PASS mock free routing, throttling and invalid decision fallback')
    from subjects import session
    session()
    with tempfile.TemporaryDirectory(dir=e.ROOT) as tmp:
        e.ROOT=Path(tmp); e.OUT=e.ROOT/'Edited'
        for d in ['Raw','Edited','Reference','AnalysisCache']: (e.ROOT/d).mkdir()
        def make(name,size,bright):
            e.run(*e.F,'-f','lavfi','-i',f'testsrc2=s={size}:r=30:d=3','-f','lavfi','-i','sine=frequency=880:duration=3','-vf','eq=brightness='+str(bright),'-c:v','libx264','-c:a','aac',e.ROOT/name)
        f='Raw/test.mp4'; ref='Reference/test.mp4'
        make(f,'180x320',0); make(ref,'180x320',.09); make('Raw/square.mp4','240x240',0)
        grade=e.match_grade(f,ref); assert grade['brightness']>.01,grade
        print('PASS grade',grade)
        c=dict(file=f,duration=.75)
        assert e.source_canvas([c],'4k')==(180,320)
        assert e.source_canvas([dict(file='Raw/square.mp4')],'4k')==(240,240)
        q=e.render([c,dict(file='Raw/square.mp4',duration=.8,transition='whip_left',transition_duration=.1,fit='contain',speed=.75,speed_end=1.2,interpolate=True)],audio=[dict(file=ref,gain=.4)])
        assert q['interpolation']==['ffmpeg-minterpolate'] and e.inspect_output(q['file'])['decode_ok'],q
        print('PASS portrait square mixed ramp optical flow ducking',q)
        a=e.execute_recipe('retry',[dict(c,grade=dict(contrast=7))],reference=ref,final=True)
        assert a['corrected'] and a['instagram_file']
        print('PASS forced draft correction')
        with patch.object(e,'render',side_effect=AssertionError('unexpected render')):
            assert a==e.execute_recipe('retry',[dict(c,grade=dict(contrast=7))],reference=ref)
        print('PASS completed job recovery')
        orig=e.render
        def stop(*args,**kw):
            if kw.get('final'): raise KeyboardInterrupt()
            return orig(*args,**kw)
        with patch.object(e,'render',stop):
            try: e.execute_recipe('interrupt',[c])
            except KeyboardInterrupt: pass
        def only_final(*args,**kw):
            assert kw.get('final')
            return orig(*args,**kw)
        with patch.object(e,'render',only_final): assert e.execute_recipe('interrupt',[c])['instagram_file']
        print('PASS interrupted draft resume')
        e.run(*e.F,'-f','lavfi','-i','testsrc2=s=180x320:r=30:d=3','-vf',"negate=enable='between(t,0.7,1.39)+between(t,2.1,2.79)'",'-c:v','libx264',e.ROOT/'Reference/fast.mp4')
        z=e.edit_reel('Reference/fast.mp4',[f],seconds=2.7,final=True)
        print('FAST',z)
        assert z['shots']>=3 and z['level']>=3 and not z['corrected']
        print('PASS automatic fast edit')
        from tracking import local_anchors
        with patch.object(e,'detect_subjects',side_effect=RuntimeError('offline')):
            anchors,models=local_anchors(e,f,3)
            assert models==['YuNet'] and len(anchors)==3
        print('PASS local detector failover')
if __name__=='__main__': main()
