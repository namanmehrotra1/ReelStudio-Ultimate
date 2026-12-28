import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import studio,editor as e
from unittest.mock import patch
with tempfile.TemporaryDirectory(dir=e.ROOT) as root:
    r=Path(root)
    for d in ['Raw','Reference','Edited','AnalysisCache','Jobs']: (r/d).mkdir()
    with patch.object(studio,'ROOT',r),patch.object(e,'ROOT',r),patch.object(e,'OUT',r/'Edited'):
        for folder in ['Raw','Reference']:
            e.run(*e.F,'-f','lavfi','-i','testsrc2=s=320x180:r=30:d=1.2','-c:v','libx264',r/folder/'test.mp4')
        a=studio.run()
        b=studio.run()
        for key in ['file','instagram_file']:
            assert a[key]!=b[key]
            for data in [a,b]:print(studio.output_path(data,key))
        assert not (r/'Jobs'/'PendingExport.json').exists()
        assert json.loads((r/'Jobs'/'LastEdit.json').read_text())['file']==b['file']
        print('PASS independent dual exports and verified last file')
