from pathlib import Path
import sys,json,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from unittest.mock import patch,MagicMock
import studio
print('Configured eligible free models:',len(studio.free_models()))
for code in [200,401,403,429,500]:
 response=MagicMock();response.status=code
 response.read.return_value=json.dumps(dict(choices=[dict(message=dict(content='{"strength":0.95,"original":0.8,"music":0.6}'))],model='test/free:free',usage=dict(prompt_tokens=30,completion_tokens=14))).encode()
 with patch.object(studio.http.client,'HTTPConnection') as conn:
  conn.return_value.getresponse.return_value=response
  decision={};stats=[]
  style,engine=studio.route('test',{},notify=stats.append,decision=decision)
  assert style=='faithful'
  if code==200:assert decision['original']==.8 and 'Total 44' in stats[0]
  else:assert not decision and str(code) in engine
  if code==429:assert conn.call_count==2
with patch.object(studio,'ask',side_effect=lambda *_:time.sleep(.2)):
 assert 'Timeout' in studio.route('test',{},deadline=.01)[1]
with patch.object(studio,'ask',return_value=(None,'Invalid model output | Tokens unavailable')):
 assert 'Invalid model output' in studio.route('test',{})[1]
print('PASS gateway and fallback')
import subprocess
subprocess.run([sys.executable,'-I','studio.py','--smoke'],timeout=40,check=True)
print('PASS GUI')
