"""Run a local edit without Claude or a network connection."""
import sys,json,os,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import editor as e
def main():
    import msvcrt
    os.environ.pop('ANTHROPIC_AUTH_TOKEN',None)
    lock=(e.ROOT/'Jobs'/'local.lock')
    lock.parent.mkdir(exist_ok=True)
    with lock.open('a+b') as f:
        f.seek(0)
        try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError: raise RuntimeError('A local edit is already running.')
        start=time.monotonic()
        print('Analyzing the newest reference and all Raw videos. The first analysis can take several minutes.',flush=True)
        print('Keep this window open during draft checks, master export and Instagram export.',flush=True)
        result=e.edit_reel(soundtrack='Raw/Reference-Soundtrack.m4a' if '--existing-audio' in sys.argv else None,final='--draft' not in sys.argv)
        tmp=e.ROOT/'Jobs'/(uuid.uuid4().hex+'.tmp')
        tmp.write_text(json.dumps(result,indent=2))
        tmp.replace(e.ROOT/'Jobs'/'LastEdit.json')
        print('Verified in %.1f seconds'%(time.monotonic()-start))
        for key in ['file','instagram_file']:
            if key in result: print(e.ROOT/result[key])
if __name__=='__main__': main()
