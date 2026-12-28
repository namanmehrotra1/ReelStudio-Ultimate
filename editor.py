"""Local stdio MCP for short-form edits. Python 3.10+, FFmpeg full build."""
import array,base64,json,math,os,re,shutil,subprocess,sys,tempfile,uuid
from pathlib import Path
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
if ROOT.name=="Upgrade-Staging": ROOT=ROOT.parent
sys.path.insert(0,str(ROOT))
if __name__=='__main__': sys.modules['editor']=sys.modules[__name__]
OUT=ROOT/'Edited'
EXT={'.mp4','.mov','.mkv','.webm','.m4v','.wav','.aac','.m4a','.mp3','.flac','.ogg'}
def folder(name):
    p=ROOT/name
    if p.resolve()!=p or not p.is_dir(): raise ValueError('Expected ordinary folder '+name)
    return p
def media(name,raw=False):
    parts=name.split('/')
    if len(parts)!=2 or parts[0] not in (['Raw'] if raw else ['Raw','Reference','Edited']) or re.search(r'[\\:]',name): raise ValueError('Use Raw/file.ext or Reference/file.ext or Edited/file.ext')
    path=folder(parts[0])/parts[1]
    if path.resolve()!=path or not path.is_file() or path.suffix.lower() not in EXT: raise ValueError(name)
    return str(path)
def run(*args,cwd=ROOT):
    p=subprocess.run(list(map(str,args)),cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,timeout=7200)
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[-1300:])
    return p.stdout
def inp(path): return ['-protocol_whitelist','file,pipe','-i',path]
F=['ffmpeg','-nostdin','-v','error','-n']
def probe(path):
    st=Path(path).stat()
    return _probe_cached(path,st.st_size,st.st_mtime_ns)
@lru_cache(maxsize=128)
def _probe_cached(path,size,mtime):
    d=json.loads(run('ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,color_transfer:stream_side_data=rotation','-of','json',*inp(path)))
    return dict(seconds=float(d['format'].get('duration',0)),streams=d['streams'])
def inventory():
    result={}
    for d in ('Raw','Reference','Edited'):
        for p in sorted(folder(d).iterdir()):
            if p.suffix.lower() in EXT:
                key=d+'/'+p.name
                try: result[key]=probe(media(key))
                except Exception as e: result[key]=str(e)
    return result
def num(x,lo=0,hi=86400):
    x=float(x)
    if not lo<=x<=hi: raise ValueError(f'Expected {lo} to {hi}')
    return x
def frames(file,times):
    if not 1<=len(times)<=10: raise ValueError('1 to 10 frames')
    def extract(t):
        b=run(*F,'-ss',num(t),*inp(media(file)),'-frames:v',1,'-vf','scale=420:600:force_original_aspect_ratio=decrease','-c:v','mjpeg','-f','image2pipe','pipe:1')
        result=[dict(type='text',text=f'{file} at {t}s'+('' if b else ' unavailable'))]
        if b: result.append(dict(type='image',mimeType='image/jpeg',data=base64.b64encode(b).decode()))
        return result
    with ThreadPoolExecutor(max_workers=2) as pool:
        return [item for group in pool.map(extract,times) for item in group]
def timing(file,start=0,seconds=30):
    path=media(file)
    st=Path(path).stat()
    return _timing_cached(file,start,seconds,st.st_size,st.st_mtime_ns)
@lru_cache(maxsize=64)
def _timing_cached(file,start,seconds,size,mtime):
    path=media(file)
    cmd=F+['-ss',num(start),*inp(path),'-t',num(seconds,.1,90)]
    types=[s['codec_type'] for s in probe(path)['streams']]
    result={}
    if 'audio' in types:
        a=array.array('h',run(*cmd,'-vn','-ar',8000,'-ac',1,'-f','s16le','pipe:1'))
        env=[math.sqrt(sum(x*x for x in a[i:i+160])/160) for i in range(0,len(a),160)]
        hits=[]
        for i in range(4,len(env)):
            strength=env[i]-sum(env[i-4:i])/4
            if strength>max(80,max(env,default=0)*.06) and (not hits or i-hits[-1]>8): hits.append(i)
        result['possible_audio_attacks']=[round(float(start)+i*.02,3) for i in hits]
        onset=[0.0]*len(env)
        for i in range(4,len(env)): onset[i]=max(0,env[i]-sum(env[i-4:i])/4)
        if len(onset)>=400 and sum(onset)>0:
            scores=[(sum(onset[i]*onset[i-lag] for i in range(lag,len(onset)))/(len(onset)-lag),lag) for lag in range(17,51)]
            score,lag=max(scores)
            if score>0:
                result['estimated_bpm']=round(3000/lag,1)
                result['tempo_note']='Approximate onset autocorrelation; verify against music, half/double tempo possible.'
    if 'video' in types:
        b=run(*cmd,'-an','-vf','fps=10,scale=32:18,format=gray','-f','rawvideo','pipe:1')
        result['possible_cuts_or_flashes']=[round(float(start)+i/5760,2) for i in range(576,len(b),576) if sum(abs(x-y) for x,y in zip(b[i-576:i],b[i:i+576]))>576*28]
    return result
def source_canvas(clips,resolution):
    v=next(s for s in probe(media(clips[0]['file'],raw=True))['streams'] if s['codec_type']=='video')
    w,h=v['width'],v['height']
    rotation=next((x.get('rotation',0) for x in v.get('side_data_list',[]) if 'rotation' in x),0)
    if round(float(rotation)/90)%2: w,h=h,w
    short={'draft':540,'1080p':1080,'1440p':1440,'4k':2160}[resolution]
    scale=min(1,short/min(w,h))
    return max(2,round(w*scale/2)*2),max(2,round(h*scale/2)*2)

def render(clips,audio=None,captions=None,final=False,fps=30,resolution=None,crf=None,bitrate_mbps=None,encoder="cpu"):
    folder('Edited')
    if fps not in (30,60) or not 1<=len(clips)<=180: raise ValueError('30 or 60 fps, 1 to 180 segments')
    resolution=resolution or ('4k' if final else 'draft')
    W,H=source_canvas(clips,resolution)
    if final and crf is None and bitrate_mbps is None: crf=16; encoder='cpu'
    quality=int(num(crf if crf is not None else (16 if final else 23),12,28))
    encoding=['-b:v',str(num(bitrate_mbps,5,120))+'M'] if bitrate_mbps is not None else ['-crf',quality]
    tag=('final' if final else 'draft')+'_'+uuid.uuid4().hex[:10]
    args=F.copy()
    g=[]
    total=0
    lengths=[]
    candidates=[]
    for i,c in enumerate(clips):
        p=media(c['file'],True)
        info=probe(p)
        s=num(c.get('start',0))
        d=num(c['duration'],.03,86400)
        speed=num(c.get('speed',1),.5,2)
        if s+d>info['seconds']+.04: raise ValueError('Shot extends past end of '+p)
        hdr=any(t.get('color_transfer') in ('smpte2084','arib-std-b67') for t in info['streams'])
        tone='zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=2,zscale=t=bt709:m=bt709:r=tv,format=yuv420p,' if hdr else ''
        end=num(c.get('speed_end',speed),.5,2)
        delta=end-speed
        ramp=abs(delta)>1e-6
        length=d*math.log(end/speed)/delta if ramp else d/speed
        length=max(1,round(length*fps))/fps
        lengths.append(length)
        pts=f'{d/delta}/TB*log(1+{delta/(d*speed)}*(PTS-STARTPTS)*TB)' if ramp else f'(PTS-STARTPTS)/{speed}'
        total+=length
        if total>86400: raise ValueError('Timeline too long')
        args+=['-threads',2,'-ss',s,'-t',d,*inp(p)]
        if c.get('fit')=='contain':
            resize=f'scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2'
        else:
            z=num(c.get('zoom',1),1,2)
            x=num(c.get('focus',.5),0,1)
            resize=f'scale={2*round(W*z/2)}:{2*round(H*z/2)}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-ow)*{x}:(ih-oh)/2'
        look={'natural':'null','punch':'eq=contrast=1.07:saturation=1.13','mono':'hue=s=0','cinematic':'eq=contrast=1.08:saturation=0.92:gamma=1.03','warm':'colorbalance=rs=.025:bs=-.025','cool':'colorbalance=rs=-.02:bs=.03'}[c.get('look','natural')]
        grade=c.get('grade') or {}
        look+=f",eq=brightness={num(grade.get('brightness',0),-.15,.15)}:contrast={num(grade.get('contrast',1),.7,1.4)}:saturation={num(grade.get('saturation',1),0,1.6)}:gamma={num(grade.get('gamma',1),.7,1.4)}"
        from timeline import filter_curve
        look+=filter_curve(c)
        motion=f'minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir,' if c.get('interpolate',False) else ''
        resize=resize.replace(':force_original_aspect_ratio',':flags=lanczos:force_original_aspect_ratio')
        g.append(f'[{i}:v:0]{tone}settb=AVTB,setpts={pts},{resize},{motion}null,setsar=1,fps={fps},format=yuv420p,{look},tpad=stop_mode=clone:stop_duration=0.1,trim=duration={length},settb=1/{fps},setpts=PTS-STARTPTS[v{i}]')
        if motion: candidates.append((i,len(g)-1,motion))
        gain=num(c.get('gain',1),0,3)
        audio_speed=max(.5,min(2,d/length)) if ramp else speed
        src=f'[{i}:a:0]asetpts=PTS-STARTPTS,atempo={audio_speed},volume={gain},apad' if any(t['codec_type']=='audio' for t in info['streams']) else 'anullsrc=r=48000:cl=stereo'
        if ramp and src.startswith('[') and length>=.4:
            parts=min(12,max(2,int(length/.25)))
            g.append(f'[{i}:a:0]asetpts=PTS-STARTPTS,asplit={parts}'+''.join(f'[s{i}_{k}]' for k in range(parts)))
            for k in range(parts):
                x=d*k/parts; y=d*(k+1)/parts
                target=d/delta*math.log((speed+delta*(k+1)/parts)/(speed+delta*k/parts))
                tempo=max(.5,min(2,(y-x)/target))
                g.append(f'[s{i}_{k}]atrim=start={x}:end={y},asetpts=PTS-STARTPTS,atempo={tempo},apad,atrim=duration={target},asetpts=PTS-STARTPTS[t{i}_{k}]')
            src=''.join(f'[t{i}_{k}]' for k in range(parts))+f'concat=n={parts}:v=0:a=1,volume={gain},apad'
        g.append(f'{src},atrim=duration={length},aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]')
    effects={'fade':'fade','whip_left':'smoothleft','whip_right':'smoothright','slide_left':'slideleft','slide_right':'slideright','zoom':'zoomin','flash':'fadewhite','blur':'hblur','dissolve':'dissolve','dip_black':'fadeblack'}
    v,a='[v0]','[a0]'
    total=lengths[0]
    previous_overlap=0
    for i in range(1,len(clips)):
        effect=clips[i].get('transition','cut')
        nv,na=f'[joinv{i}]',f'[joina{i}]'
        overlap=0
        if effect=='cut':
            g.append(f'{v}{a}[v{i}][a{i}]concat=n=2:v=1:a=1{nv}{na}')
        else:
            if effect not in effects: raise ValueError('Unknown transition '+effect)
            overlap=max(1,round(num(clips[i].get('transition_duration',.25),.05,2)*fps))/fps
            if overlap>=min(lengths[i-1]-previous_overlap,lengths[i]): raise ValueError('Transition too long for adjacent shots')
            g.append(f'{v}fps={fps},settb=1/{fps},setpts=PTS-STARTPTS[xv{i}]')
            g.append(f'[xv{i}][v{i}]xfade=transition={effects[effect]}:duration={overlap}:offset={total-overlap}{nv}')
            g.append(f'{a}[a{i}]acrossfade=d={overlap}:c1=tri:c2=tri{na}')
        total+=lengths[i]-overlap
        previous_overlap=overlap
        v,a=nv,na
    g.extend([v+'null[base]',a+'anull[sound]'])
    mix='[sound]'
    for k,a in enumerate(audio or []):
        at=num(a.get('at',0),0,total)
        delay=round(at*1000)
        gain=num(a.get('gain',.25),0,3)
        args+=['-ss',num(a.get('start',0)),'-t',num(a.get('duration',total),.01,86400),*inp(media(a['file'],not a['file'].startswith('Reference/')))]
        g.append(f'[{len(clips)+k}:a:0]asetpts=PTS-STARTPTS,aresample=48000,volume={gain},adelay={delay}:all=1[m{k}]')
        mix+=f'[m{k}]'
    if len(audio or [])==1:
        g.extend(['[sound]asplit=2[original][key]','[m0][key]sidechaincompress=threshold=0.08:ratio=3:attack=35:release=250[ducked]'])
        mix='[original][ducked]'
    g.append(mix+f'amix=inputs={1+len(audio or [])}:duration=first:normalize=0,alimiter=limit=0.94:level=false:latency=true,afade=t=out:st={max(0,total-.18)}:d=0.18[outa]')
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        temp=Path(tmp)
        font=''
        if os.name=='nt' and captions:
            shutil.copyfile(Path(os.environ['WINDIR'])/'Fonts'/'arialbd.ttf',temp/'bold.ttf')
            font='fontfile=bold.ttf:'
        v='[base]'
        for k,c in enumerate(captions or []):
            (temp/f't{k}.txt').write_text(c['text'],encoding='utf8')
            a=num(c['at'],0,total)
            b=a+num(c['duration'],.05,180)
            y=num(c.get('y',.65),.05,.85)
            g.append(v+f"drawtext={font}textfile=t{k}.txt:expansion=none:fontsize={W//20}:fontcolor=white:bordercolor=black:borderw={W//250}:x=(w-tw)/2:y=h*{y}:enable='between(t,{a},{b})'[t{k}]")
            v=f'[t{k}]'
        g.append(v+'null[outv]')
        methods=[]
        extra=len(clips)+len(audio or [])
        for i,line,motion in candidates:
            try:
                from interpolation import prepare
                inputs=prepare(sys.modules[__name__],clips[i],temp,i,final)
                args+=inputs
                g[line]=g[line].replace(f'[{i}:v:0]',f'[{extra}:v:0]').replace(motion,'').replace('setpts=', 'settb=AVTB,setpts=',1)
                extra+=1
                methods.append('rife-v4.6')
            except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired):
                methods.append('ffmpeg-minterpolate')
        (temp/'graph.txt').write_text(';'.join(g),encoding='ascii')
        if encoder not in ('cpu','qsv','auto'): raise ValueError('Unknown encoder')
        common=args+['-filter_complex_threads',1,'-/filter_complex','graph.txt','-map','[outv]','-map','[outa]']
        tail=['-t',str(round(total*fps)/fps),'-c:a','aac','-b:a','320k' if final else '192k','-movflags','+faststart','video.mp4']
        cpu=['-c:v','libx264','-preset','medium' if final else 'veryfast',*encoding,'-pix_fmt','yuv420p','-profile:v','high']
        used='cpu'
        if encoder in ('qsv','auto') and (crf is None or bitrate_mbps is not None):
            try:
                q=['-b:v',str(bitrate_mbps)+'M'] if bitrate_mbps is not None else ['-global_quality',str(quality)]
                run(*common,'-c:v','h264_qsv','-preset','fast',*q,'-pix_fmt','nv12',*tail,cwd=temp)
                used='qsv'
            except Exception:
                (temp/'video.mp4').unlink(missing_ok=True)
        if used=='cpu': run(*common,*cpu,*tail,cwd=temp)
        target=OUT/(tag+'.mp4')
        info=probe(temp/'video.mp4')
        video=next(t for t in info['streams'] if t['codec_type']=='video')
        if (video['width'],video['height'])!=(W,H) or abs(info['seconds']-total)>max(.25,2/fps) or not any(t['codec_type']=='audio' for t in info['streams']): raise RuntimeError('Output validation failed')
        info['validation']='dimensions, duration and audio stream passed'
        info['encoder']=used; info['interpolation']=methods
        with (OUT/(tag+'.json')).open('x',encoding='utf8') as f: json.dump(dict(clips=clips,audio=audio,captions=captions,final=final,fps=fps,resolution=resolution,crf=crf,bitrate_mbps=bitrate_mbps,encoder=encoder),f,indent=2)
        if target.exists(): raise FileExistsError(tag)
        (temp/'video.mp4').rename(target)
        if final and resolution=='4k':
            social=OUT/(tag+'_instagram.mp4')
            sw,sh=source_canvas(clips,'1080p')
            try:
                run(*F,*inp(target),'-vf',f'scale={sw}:{sh}:flags=lanczos,setsar=1','-c:v','libx264','-preset','slow','-crf',16,'-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',social)
                sv=next(t for t in probe(social)['streams'] if t['codec_type']=='video')
                if (sv['width'],sv['height'])!=(sw,sh): raise RuntimeError('Social dimensions mismatch')
                info['instagram_file']='Edited/'+social.name
            except Exception as e:
                social.unlink(missing_ok=True)
                info['instagram_error']=str(e)

    return dict(file='Edited/'+target.name,**info)
def obj(keys,required=()):
    return dict(type='object',properties=keys,required=list(required),additionalProperties=False)
def arr(x): return dict(type='array',items=x)
S,N={'type':'string'},{'type':'number'}
clip=obj(dict(file=S,start=N,duration=N,speed=N,speed_end=N,transition={'type':'string','enum':['cut','fade','whip_left','whip_right','slide_left','slide_right','zoom','flash','blur','dissolve','dip_black']},transition_duration=N,gain=N,zoom=N,focus=N,fit=S,look=S,grade=obj(dict(brightness=N,contrast=N,saturation=N,gamma=N)),interpolate={'type':'boolean'}),['file','duration'])
track=obj(dict(file=S,start=N,duration=N,at=N,gain=N),['file'])
caption=obj(dict(text=S,at=N,duration=N,y=N),['text','at','duration'])
spec={
'inventory':('List direct media files and stream details in the three folders.',obj({})),
'frames':('Return up to ten JPEG samples at given seconds to Claude.',obj(dict(file=S,times=arr(N)),['file','times'])),
'timing':('Estimate audio transients and visual changes. Up to 90 seconds. Not exact beats.',obj(dict(file=S,start=N,seconds=N),['file'])),
'render':('Render Raw/ files only, 1-180 segments up to 180s. Seconds. Clip duration BEFORE speed 0.5-2. Optional speed_end makes a continuous linear source-speed ramp; ramped audio uses segmented tempo approximation; exact within-ramp synchronization is not guaranteed. Transition on incoming clip, transition_duration in output seconds; overlaps shorten timeline. Linear gain 0-3. Fit cover (focus 0 left to 1 right, zoom 1-2) or contain. Look natural, punch, mono, cinematic, warm or cool. Optional grade brightness/contrast/saturation/gamma; interpolate enables slow optical motion interpolation. HDR tagged sources tone mapped to SDR. Resolution draft/1080p/1440p/4k, final defaults 4k. Canvas follows first source display orientation, not reference. CRF 12-28 or bitrate_mbps 5-120. Audio start=source offset, at=timeline offset. Caption y fraction. Draft default or final=true. fps 30 or 60.',obj(dict(clips=arr(clip),audio=arr(track),captions=arr(caption),final={'type':'boolean'},fps={'type':'integer'},resolution={'type':'string','enum':['draft','1080p','1440p','4k']},crf=N,bitrate_mbps=N,encoder={"type":"string","enum":["cpu","qsv","auto"]}),['clips']))}
def analyze_reference(file):
    from adaptive import analyze
    return analyze(file)
spec['analyze_reference']=('Local adaptive complexity analysis with cached timing and suggested frame batches. No cloud upload.',obj(dict(file=S),['file']))
def inspect_output(file):
    path=media(file)
    result=subprocess.run(['ffmpeg','-nostdin','-v','info','-xerror','-i',path,'-vf','blackdetect=d=0.15:pix_th=0.10,freezedetect=n=-50dB:d=0.5','-af','silencedetect=n=-50dB:d=0.5,volumedetect','-f','null','-'],capture_output=True,timeout=1800)
    log=result.stderr.decode(errors='replace')
    return dict(file=file,decode_ok=result.returncode==0,metadata=probe(path),findings=[x.strip() for x in log.splitlines() if any(k in x for k in ('black_start:','freeze_start:','silence_start:','max_volume:','mean_volume:'))])
spec['inspect_output']=('Full decode and detect black, frozen, silent intervals and peak volume locally.',obj(dict(file=S),['file']))
from workflow import plan as editing_plan, checkpoint as save_checkpoint, resume as resume_job
spec['editing_plan']=('Choose analysis and editing policy from reference complexity.',obj(dict(reference=S),['reference']))
spec['save_checkpoint']=('Persist completed job stage for recovery.',obj(dict(job=S,stage=S,data={'type':'object'}),['job','stage','data']))
spec['resume_job']=('Read saved job stages.',obj(dict(job=S),['job']))
from advanced import analyze_media, music as analyze_music, match_grade
spec['analyze_media']=('Local OpenCV statistics and PySceneDetect shot boundaries.',obj(dict(file=S,deep={'type':'boolean'}),['file']))
spec['analyze_music']=('Local Librosa beat and onset analysis.',obj(dict(file=S),['file']))
spec['match_grade']=('Restrained reference-inspired FFmpeg grade parameters.',obj(dict(source=S,reference=S),['source','reference']))
from controller import execute_recipe
spec['execute_recipe']=('Render and inspect draft, retry technical failures with safe settings, export and validate both files, checkpoint by input identity.',obj(dict(job=S,clips={'type':'array','items':{'type':'object'}},audio={'type':'array','items':{'type':'object'}},reference=S,final={'type':'boolean'}),['job','clips']))
from subjects import detect_subjects
spec['detect_subjects']=('Local YOLOX sampled person and vehicle detection with normalized boxes.',obj(dict(file=S,samples={'type':'integer'}),['file']))
from tracking import track_subjects
spec['track_subjects']=('Local YOLOX anchors and per-frame optical flow for subject-aware selection.',obj(dict(file=S,samples={'type':'integer'}),['file']))
from creative import edit_brief
spec['edit_brief']=('Get numeric reference pacing and available source count without sending media or source names.',obj(dict(reference=S)))
from autocut import edit_reel
spec['edit_reel']=('Automatically edit Raw footage to a Reference video with original sound plus reference music, draft QA and optional dual exports. Match the reference video duration by default. Faithful default preserves reference timing. Cinematic builds a montage even from one take. Energetic increases cut density. Faithful retains long takes.',obj(dict(reference=S,files=arr(S),final={'type':'boolean'},seconds=N,soundtrack=S,style={'type':'string','enum':['cinematic','energetic','faithful']})))
def serve():
    for line in sys.stdin.buffer:
        q={}
        try:
            q=json.loads(line)
            if 'id' not in q: continue
            m=q['method']
            if m=='initialize': r=dict(protocolVersion='2025-06-18',capabilities={'tools':{}},serverInfo=dict(name='reel-studio',version='2.0.0'))
            elif m=='ping': r={}
            elif m=='tools/list': r=dict(tools=[dict(name=k,description=d,inputSchema=s) for k,(d,s) in spec.items()])
            elif m=='tools/call':
                p=q['params']
                name=p['name']
                if name not in spec: raise ValueError(name)
                data=globals()[name](**p.get('arguments',{}))
                r=dict(content=data if name=='frames' else [dict(type='text',text=json.dumps(data))])
            else: raise KeyError(m)
            reply={'result':r}
        except Exception as e:
            reply={'result':dict(isError=True,content=[dict(type='text',text=str(e))])} if q.get('method')=='tools/call' else {'error':dict(code=-32601,message=str(e))}
        print(json.dumps(dict(jsonrpc='2.0',id=q.get('id'),**reply)),flush=True)
if __name__=='__main__': serve()
