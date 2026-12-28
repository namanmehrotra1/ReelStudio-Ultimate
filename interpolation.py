import subprocess,shutil
from fractions import Fraction
def prepare(e,clip,temp,index,final):
    src=e.media(clip['file'],True)
    v=next(x for x in e.probe(src)['streams'] if x['codec_type']=='video')
    rate=Fraction(v['avg_frame_rate'])
    d=float(clip['duration'])
    home=e.ROOT/'Tools'/'rife-ncnn-vulkan-20221029-windows'
    exe=home/'rife-ncnn-vulkan.exe'
    if not exe.exists() or rate<=0 or d*rate>100 or d*rate<3 or v.get('color_transfer') in ('smpte2084','arib-std-b67'): raise ValueError('Use optical flow for this source')
    if shutil.disk_usage(temp).free<max(2e9,v['width']*v['height']*d*float(rate)*12): raise ValueError('Limited scratch space')
    a=temp/f'src{index}'; b=temp/f'dst{index}'; a.mkdir(); b.mkdir()
    scale=[] if final else ['-vf','scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2']
    e.run(*e.F,'-ss',clip.get('start',0),'-t',d,*e.inp(src),'-an',*scale,'-compression_level',1,a/'%08d.png')
    n=len(list(a.glob('*.png')))
    p=subprocess.run([str(exe),'-i',str(a),'-o',str(b),'-m','rife-v4.6','-j','1:1:1','-n',str(n*2),'-f','%08d.png'],cwd=home,timeout=180 if final else 60,capture_output=True)
    frames=sorted(b.glob('*.png'))
    if p.returncode or len(frames)!=n*2 or any(f.stat().st_size==0 for f in frames): raise RuntimeError(p.stderr.decode(errors='replace')[-400:])
    return ['-framerate',str(rate*2),'-start_number',int(frames[0].stem),'-i',b/'%08d.png']
