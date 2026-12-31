"""Read a private Muse ZIP in place. Do not export screenshots or trust declared DRC counts."""
from pathlib import Path
import base64, json, sys, zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'CostPilot/brain'))
import custom_board as cb
from intake_files import need

def check(folder,file):
    need(file.stat().st_size<=32_000_000,'回传文件超过限制')
    results={}
    with zipfile.ZipFile(file) as archive:
        need(len(archive.infolist())<=128,'回传条目过多')
        for case in ('V33','Nine'):
            info=json.loads((folder/(case+'.result.json')).read_bytes())['board']
            spec=json.loads((folder/(case+'.json')).read_bytes())
            pin=cb.digest(spec)
            title='CP_GEN_'+pin[:12].upper()
            need(pin==info['digest'] and info['filename']==title+'.epro2' and
                 cb.de.sha((folder/info['filename']).read_bytes())==info['sha256'],'本地案例不匹配')
            def get(ext,limit):
                hits=[i for i in archive.infolist() if title in Path(i.filename).name and i.filename.lower().endswith(ext)]
                need(len(hits)==1 and 0<hits[0].file_size<=limit,title+ext+' 缺失、重名或大小异常')
                return base64.b64encode(archive.read(hits[0])).decode('ascii')
            r=cb.run(dict(action='native',spec=spec,native=get('.epro2',1500000),enet=get('.enet',1000000)))
            need(r['digest']==pin and r['native']['status']=='MATCH','版本或网表不一致')
            results[case]=dict(project=title,readback=r['native'],sourceSHA256=info['sha256'])
    return dict(boards=results,nativeScreenshots='NOT_EVALUATED',release=False,verifiedSavings=None)

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('check_joint_return.py PATH_TO_MUSE_ZIP')
    try:
        print(json.dumps(check(HERE/'Cases',Path(sys.argv[1])),indent=2))
    except Exception as e:
        print('BLOCKED',type(e).__name__,str(e)[:220],file=sys.stderr)
        sys.exit(1)
