import os,sys,json,time,threading,queue,subprocess,http.client,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import editor as e

def check_key(token):
    conn=http.client.HTTPConnection('127.0.0.1',20128,timeout=4)
    try:
        conn.request('GET','/v1/models',headers={'Authorization':'Bearer '+token})
        resp=conn.getresponse()
        if resp.status!=200: return {401:'Key rejected',403:'Access denied',429:'Rate limited'}.get(resp.status,'Gateway error')+f' (HTTP {resp.status})'
        data=json.loads(resp.read(2000000)).get('data')
        if not isinstance(data,list):return 'Unexpected gateway response'
        available=any(x.get('id')=='reelstudio-auto' for x in data if isinstance(x,dict))
        return 'Connected | Key accepted | '+('reelstudio-auto listed' if available else 'Route unconfirmed')+' | Inference untested'
    except TimeoutError:return 'Connection timed out'
    except OSError:return 'OmniRoute offline or unreachable'
    except Exception:return 'Invalid models response'
    finally:conn.close()

def parse_reply(data):
    usage=data.get('usage') or {}
    i=usage.get('input_tokens',usage.get('prompt_tokens'))
    o=usage.get('output_tokens',usage.get('completion_tokens'))
    total=usage.get('total_tokens',i+o if isinstance(i,int) and isinstance(o,int) else None)
    stats='Tokens | Input {}   Output {}   Total {}'.format(*[v if isinstance(v,int) else 'unavailable' for v in [i,o,total]])
    value=' '.join(x.get('text','') for x in data.get('content',[]) if isinstance(x,dict))
    if not value and data.get('choices'): value=data['choices'][0].get('message',{}).get('content','')
    return str(value).strip().lower().strip(' .\"'),stats

def free_models():
    import sqlite3,re
    dbpath=Path(os.getenv('APPDATA',''))/'omniroute'/'storage.sqlite'
    db=sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True,timeout=1)
    try:
        if not db.execute("SELECT 1 FROM provider_connections WHERE provider='openrouter' AND is_active=1").fetchone():return []
        models=json.loads(db.execute("SELECT data FROM combos WHERE name='reelstudio-auto'").fetchone()[0])['models']
        names=[m if isinstance(m,str) else m.get('model','') for m in models]
        return sorted([m for m in names if re.fullmatch(r'openrouter/[\w.~-]+/[\w.:-]+:free',m)],key=lambda m:('gemma' not in m,'liquid' not in m))
    finally:db.close()

def ask(token,brief):
    import re
    models=free_models()
    if not models:return None,'No verified free route | Tokens unavailable'
    prompt='Choose edit settings to match measured reference while preserving shadow detail and original ambient sound. Reply only with JSON containing three numbers: strength from 0.5 to 1.2 for grade intensity, original from 0.7 to 1.0 for original gain, music from 0.45 to 0.75 for soundtrack gain. '+json.dumps(brief)
    started=time.monotonic()
    for index,model in enumerate(models[:2]):
        conn=http.client.HTTPConnection('127.0.0.1',20128,timeout=6)
        try:
            body=dict(model=model,max_tokens=128,temperature=0,messages=[dict(role='user',content=prompt)])
            conn.request('POST','/v1/chat/completions',json.dumps(body),{'Content-Type':'application/json','Authorization':'Bearer '+token})
            resp=conn.getresponse()
            if resp.status in (404,429,503) and not index and len(models)>1 and time.monotonic()-started<2:continue
            if resp.status!=200:return None,'HTTP '+str(resp.status)+' | Tokens unavailable'
            data=json.loads(resp.read(65536))
            value,stats=parse_reply(data)
            actual=data.get('model','')
            if not isinstance(actual,str) or not re.fullmatch(r'[\w./:~-]{1,120}',actual):actual='unreported'
            provider=data.get('provider','unreported')
            if not isinstance(provider,str) or not re.fullmatch(r'[\w .-]{1,45}',provider):provider='unreported'
            stats+=' | OpenRouter via OmniRoute | Provider '+provider+' | Model '+actual
            try:
                obj=json.loads(value[value.index('{'):value.rindex('}')+1])
                bounds={'strength':(.5,1.2),'original':(.7,1),'music':(.45,.75)}
                if not all(type(obj[k]) in (int,float) and lo<=obj[k]<=hi for k,(lo,hi) in bounds.items()):raise ValueError()
                return {k:obj[k] for k in bounds},stats
            except Exception:return None,'Invalid model output | '+stats
        finally:conn.close()

def route(token,brief,deadline=8,notify=print,decision=None):
    if not token:return 'faithful','Local (no gateway key)'
    q=queue.Queue();start=time.monotonic()
    def call():
        try:q.put(ask(token,brief))
        except TimeoutError:q.put((None,'Timeout | Tokens unavailable'))
        except OSError:q.put((None,'Gateway unreachable | Tokens unavailable'))
        except Exception:q.put((None,'Gateway data unavailable | Tokens unavailable'))
    threading.Thread(target=call,daemon=True).start()
    try:reply,stats=q.get(timeout=deadline)
    except queue.Empty:reply,stats=None,'Timeout | Tokens unavailable'
    notify('Usage: '+stats+' | '+str(round((time.monotonic()-start)*1000))+' ms')
    if isinstance(reply,dict):
        if decision is not None:decision.update(reply)
        return 'faithful','OmniRoute / free model'
    return 'faithful','Local ('+stats.split(' | ')[0]+')'

def run(token='',preview=False,notify=print,mode='Auto'):
    import msvcrt
    jobs=ROOT/'Jobs'; jobs.mkdir(exist_ok=True)
    with (jobs/'local.lock').open('a+b') as f:
        f.seek(0)
        try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError: raise RuntimeError('An edit is already running.')
        from autocut import resolve_sources
        ref,files=resolve_sources(None,None)
        notify('Analyzing reference timing and music...')
        brief=e.edit_brief(ref)
        from reference_match import profile
        metrics=profile(ref)
        brief.update({k:metrics[k] for k in ['luma','contrast','saturation','camera_motion','scale_change_p95']})
        source=e.analyze_media(files[0],False)
        brief['source']={k:source[k] for k in ('brightness','contrast','saturation')}
        decision={}
        notify('Reference video: %.2f seconds' % brief['seconds'])
        stamps=[(x,Path(e.media(x)).stat().st_mtime_ns) for x in [ref]+files]
        path=jobs/'StudioPlan.json'
        try: old=json.loads(path.read_text())
        except (OSError,ValueError): old={}
        signature=json.dumps(['reference-v5',stamps])
        if mode in ('Cinematic','Energetic','Faithful'):
            style,engine=mode.lower(),'Manual style / local render'
        elif old.get('signature')==signature and old.get('style') in ('cinematic','energetic','faithful') and old.get('engine','').startswith('OmniRoute') and token:
            style,engine=old['style'],'Cached OmniRoute plan';decision=old['decision']
        else:
            notify('Choosing the pacing with OmniRoute or local fallback...')
            style,engine=route(token,brief,notify=notify,decision=decision)
            tmp=path.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(signature=signature,style=style,engine=engine,decision=decision)))
            tmp.replace(path)
        notify(engine+' | '+style+' | Tracking, editing and checking video...')
        pending=jobs/'PendingExport.json'
        try: previous=json.loads(pending.read_text())
        except (OSError,ValueError): previous={}
        export_id=''
        if not preview:
            if previous.get('signature')==signature and previous.get('style')==style and previous.get('id'):
                export_id=previous['id']
                notify('Resuming interrupted export from the last verified stage...')
            else:
                export_id=uuid.uuid4().hex
                tmp=pending.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(signature=signature,style=style,id=export_id)))
                tmp.replace(pending)
        def stage(message): notify(engine+' | '+style+' | '+message)
        result=e.edit_reel(reference=ref,files=files,final=not preview,style=style,export_id=export_id,progress=stage,decision=decision)
        for name in (['file'] if preview else ['file','instagram_file']):
            output_path(result,name)
        result['engine']=engine;result['decision']=decision
        tmp=jobs/(uuid.uuid4().hex+'.tmp')
        tmp.write_text(json.dumps(result,indent=2)); tmp.replace(jobs/('LastDraft.json' if preview else 'LastEdit.json'))
        if not preview: pending.unlink(missing_ok=True)
        return result

def output_path(result,key):
    value=result[key]
    if not value.startswith('Edited/') or not value.lower().endswith('.mp4'): raise ValueError('Expected Edited video')
    path=Path(e.media(value))
    if not path.stat().st_size: raise ValueError('Empty video')
    return path

def reveal(path):
    subprocess.Popen(['explorer.exe','/select,',str(path)])

def main():
    import tkinter as tk
    from tkinter import ttk
    token=os.environ.pop('ANTHROPIC_AUTH_TOKEN','') if os.environ.get('ANTHROPIC_BASE_URL','').rstrip('/')=='http://127.0.0.1:20128' else ''
    os.environ.pop('ANTHROPIC_AUTH_TOKEN',None)
    win=tk.Tk();win.title('ReelStudio Ultimate');win.geometry('760x700');win.minsize(690,620)
    box=ttk.Frame(win,padding=24);box.pack(fill='both',expand=True)
    ttk.Label(box,text='ReelStudio Ultimate',font=('Segoe UI',20,'bold')).pack(anchor='w')
    ttk.Label(box,text='OmniRoute first   /   Automatic local fallback   /   Match reference duration').pack(anchor='w',pady=(4,14))
    bar=ttk.Frame(box);bar.pack(fill='x')
    for folder in ['Raw','Reference','Edited']:
        ttk.Button(bar,text='Open '+folder,command=lambda d=folder:os.startfile(str(ROOT/d))).pack(side='left',padx=(0,8))
    ttk.Label(box,text='OmniRoute key   (hidden, session only, leave blank for local)').pack(anchor='w',pady=(16,3))
    secretvar=tk.StringVar(value=token)
    row=ttk.Frame(box);row.pack(fill='x')
    key=ttk.Entry(row,show='*',textvariable=secretvar);key.pack(side='left',expand=True,fill='x')
    connection=tk.StringVar();usage=tk.StringVar(value='Tokens | No model request yet')
    elapsed=tk.StringVar(value='Elapsed 00:00')
    pending_check=[None];generation=[0];responses=queue.Queue();started=[None]
    def changed(*args,explicit=False):
        generation[0]+=1;rev=generation[0]
        if pending_check[0]: win.after_cancel(pending_check[0]);pending_check[0]=None
        value=secretvar.get().strip()
        if not value:connection.set('Local | No key entered');return
        connection.set('Checking OmniRoute...')
        def submit():
            pending_check[0]=None
            threading.Thread(target=lambda:responses.put((rev,check_key(value))),daemon=True).start()
        pending_check[0]=win.after(0 if explicit else 900,submit)
    ttk.Button(row,text='Test connection',command=lambda:changed(explicit=True)).pack(side='right')
    def test_route():
        if busy[0]:return
        secret=secretvar.get().strip()
        if not secret: connection.set('Enter a key to test the free route');return
        rev=generation[0];connection.set('Testing free model with synthetic data...')
        probe_button.configure(state='disabled')
        def probe():
            messages=[]
            _,engine=route(secret,dict(scenes=1,luma=60,saturation=45,source=dict(brightness=80,saturation=75)),notify=messages.append)
            responses.put((rev,engine+' | '+('Model response verified' if engine.startswith('OmniRoute') else 'No usable response'),messages[0][7:] if messages else 'Tokens unavailable'))
        threading.Thread(target=probe,daemon=True).start()
    probe_button=ttk.Button(row,text='Test free model',command=test_route)
    probe_button.pack(side='right')
    secretvar.trace_add('write',changed)
    changed()
    for v in [connection,usage,elapsed]:ttk.Label(box,textvariable=v,wraplength=670).pack(anchor='w',pady=2)
    ttk.Label(box,text='Uses all Raw videos and the newest Reference. Only numeric timing and style data goes to the gateway.',wraplength=580).pack(anchor='w',pady=8)
    modes=ttk.Frame(box);modes.pack(fill='x',pady=4)
    ttk.Label(modes,text='Edit style').pack(side='left')
    mode=ttk.Combobox(modes,values=['Auto','Cinematic','Energetic','Faithful'],state='readonly',width=14)
    mode.current(0);mode.pack(side='left',padx=10)
    ttk.Label(modes,text='Auto uses free routes only. Progress shows completed stages.').pack(side='left')
    status=tk.StringVar(value='Ready. Export includes draft checks and the Instagram copy.')
    events=queue.Queue(); busy=[False]
    buttons=ttk.Frame(box);buttons.pack(fill='x',pady=6)
    progress=ttk.Progressbar(box,mode='indeterminate')
    def start(preview):
        if busy[0] or probe_button.instate(['disabled']): return
        started[0]=time.monotonic();usage.set('Tokens | No model request for this run yet');choice=mode.get();busy[0]=True;secret=key.get().strip();progress.configure(mode='determinate',maximum=6,value=0)
        for b in actions: b.configure(state='disabled')
        def work():
            try: events.put(run(secret,preview,events.put,choice))
            except Exception as exc: events.put('Error: '+str(exc)[:220])
        threading.Thread(target=work,daemon=True).start()
    def chat():
        if not key.get().strip(): status.set('Enter your OmniRoute key for Claude chat. Editing also works without a key.');return
        env=os.environ.copy();env.pop('ANTHROPIC_API_KEY',None)
        env.update(ANTHROPIC_AUTH_TOKEN=key.get().strip(),ANTHROPIC_BASE_URL='http://127.0.0.1:20128',ANTHROPIC_MODEL='reelstudio-auto',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
        subprocess.Popen(['claude.exe','--model','reelstudio-auto'],cwd=ROOT,env=env,creationflags=subprocess.CREATE_NEW_CONSOLE)
    actions=[ttk.Button(buttons,text='New export',command=lambda:start(False)),ttk.Button(buttons,text='Draft only',command=lambda:start(True)),ttk.Button(buttons,text='Claude chat (separate quota)',command=chat)]
    for b in actions:b.pack(side='left',padx=(0,8))
    progress.pack(fill='x',pady=8)
    ttk.Label(box,textvariable=status,wraplength=580).pack(anchor='w')
    latest={}
    links=ttk.LabelFrame(box,text='Latest video',padding=8)
    links.pack(fill='x',pady=10)
    def open_result(key,folder=False):
        try:
            path=output_path(latest,key)
            if folder: reveal(path)
            else: os.startfile(str(path))
        except Exception: status.set('Video unavailable. Check Open Edited or create a new export.')
    play=ttk.Button(links,text='Play master',command=lambda:open_result('file'))
    social=ttk.Button(links,text='Play Instagram',command=lambda:open_result('instagram_file'))
    show=ttk.Button(links,text='Show in Explorer',command=lambda:open_result('file',True))
    for b in [play,social,show]:b.pack(side='left',padx=(0,8));b.configure(state='disabled')
    def display(data,new=False):
        latest.clear();latest.update(data)
        master=output_path(data,'file')
        preview='instagram_file' not in data
        play.configure(state='normal',text='Play draft' if preview else 'Play master')
        show.configure(state='normal')
        social.configure(state='disabled' if preview else 'normal')
        if not preview: output_path(data,'instagram_file')
        label=('Draft available' if preview else 'New export saved') if new else 'Last saved export'
        status.set(f"{label} | {data.get('shots','?')} shots | {data.get('style','')} | {data.get('engine','')}\n{master}")
        if new:
            progress.configure(mode='determinate',maximum=6,value=6)
            reveal(master)
    try: display(json.loads((ROOT/'Jobs'/'LastEdit.json').read_text()))
    except Exception: pass
    def tick():
        while not responses.empty():
            rev,message,*stats=responses.get()
            if stats:probe_button.configure(state='normal')
            if rev==generation[0]:
                connection.set(message)
                if stats and not busy[0]:usage.set(stats[0])
        if started[0] is not None:
            mins,secs=divmod(int(time.monotonic()-started[0]),60)
            elapsed.set(f'Elapsed {mins:02}:{secs:02}')
        while not events.empty():
            msg=events.get()
            if isinstance(msg,str) and msg.startswith('Usage: '):usage.set(msg[7:]);continue
            if isinstance(msg,dict) or msg.startswith('Error:'):
                started[0]=None
                if usage.get().endswith('yet'): usage.set('Tokens | 0 new model requests for this run')
                busy[0]=False;progress.stop()
                for b in actions:b.configure(state='normal')
            if isinstance(msg,dict):
                try: display(msg,True)
                except Exception: status.set('Cannot open output. Check Open Edited.')
            else:
                status.set(msg)
                for step,phrase in enumerate(['Tracking','Analyzing camera','Rendering draft','Comparing draft','Rendering master','Checking both'],1):
                    if phrase in msg:progress.configure(value=step-1);break
        win.after(250,tick)
    def close():
        if busy[0]: status.set('Export running. Keep this window open until verification finishes.')
        else: win.destroy()
    win.protocol('WM_DELETE_WINDOW',close)
    if '--smoke' in sys.argv:win.withdraw();win.after(400,win.destroy)
    tick();win.mainloop()
if __name__=='__main__':main()
