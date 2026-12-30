"""Run in the expanded handoff. Never generate images, counts or dates."""
from pathlib import Path
import base64, json, sys

def collect(root,variant):
    if variant not in ('Balanced','LowCost'):
        raise ValueError('请选择 Balanced 或 LowCost。')
    sys.path.insert(0,str(root/'CostPilot/brain'))
    import delivery as de
    folder=root/'Evidence'/variant
    plan,=(root/'Reference'/variant).glob('*.plan.json')
    q=json.loads(plan.read_bytes())
    de.select(q)
    files={}
    limit=12_000_000
    for name in ['record.json',*de.evidence_form(q)['screenshots']]:
        p=folder/name
        if p.is_symlink() or not p.is_file() or p.resolve().parent!=folder.resolve():
            raise ValueError('缺少原件或路径异常 · '+name)
        with p.open('rb') as f:
            data=f.read(limit+1)
        limit-=len(data)
        if limit<0:raise ValueError('材料解压后需在 12 MB 以内。')
        files[name]=data
    raw=de.zip_files(files)
    if len(raw)>10_000_000:raise ValueError('证据 ZIP 超过 10 MB，请保留原图并另行人工复核。')
    proof=de.evidence(base64.b64encode(raw).decode(),q)
    if proof['status']!='PENDING_HUMAN':raise ValueError('记录不完整。')
    out=folder.parent/(variant+'-'+de.sha(raw)[:12]+'.zip')
    if not out.exists():
        with out.open('xb') as f:f.write(raw)
    if out.is_symlink() or out.read_bytes()!=raw:raise ValueError('同名包已存在且内容不符。')
    return out

if __name__=='__main__':
    try:
        if len(sys.argv)!=2:raise ValueError('python -I -S -B -X utf8 collect_evidence.py Balanced 或 LowCost')
        print('材料待人工核对，未授予通过状态。',collect(Path(__file__).resolve().parent,sys.argv[1]))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError) as e:
        raise SystemExit(str(e))
