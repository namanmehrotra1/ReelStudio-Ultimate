import os,json,http.client,re,time
cool={}
def request(method,path,token,body=None):
    c=http.client.HTTPConnection('127.0.0.1',20128,timeout=6)
    try:
        c.request(method,'/v1/'+path,json.dumps(body) if body else None,{'Authorization':'Bearer '+token,'Content-Type':'application/json'})
        r=c.getresponse()
        if r.status!=200: raise ValueError(r.status)
        return json.loads(r.read(2000000))
    finally: c.close()
def choose(level,scores):
    default=(0,'local-yolox-lk')
    token=os.getenv('ANTHROPIC_AUTH_TOKEN')
    if not token or len(scores)<2 or level==1 or cool.get('gateway',0)>time.monotonic(): return default
    try:
        models=[m['id'] for m in request('GET','models',token)['data'] if re.fullmatch(r'(?:or|openrouter)/[\w.-]+/[\w.-]+:free',m['id'])]
        def size(m): return float((re.findall(r'([0-9.]+)b\b',m.lower()) or ['0'])[0].strip('.'))
        models=sorted(models,key=size,reverse=level>=3)
    except Exception:
        cool['gateway']=time.monotonic()+120
        return default
    for m in [x for x in models if cool.get(x,0)<time.monotonic()][:2]:
        try:
            data=request('POST','chat/completions',token,dict(model=m,messages=[dict(role='user',content='Return only zero-based index of strongest usable shot by visibility and quality scores '+json.dumps(scores))],max_tokens=10,temperature=0))
            i=int(data['choices'][0]['message']['content'])
            if 0<=i<len(scores) and scores[i]>=scores[0]-.035: return i,m
        except Exception: pass
        cool[m]=time.monotonic()+180
    return default
