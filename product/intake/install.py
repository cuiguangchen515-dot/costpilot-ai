"""Side-by-side local install. Never replace, merge or execute a previous installation."""
import hashlib,json,re,sys
from pathlib import Path
import tempfile

PIN='@SUMS@'
VERSION='1.6.0-preview.4+review.1'

def digest(b):return hashlib.sha256(b).hexdigest()

def check(root):
    table=(root/'SHA256SUMS').read_bytes()
    if digest(table)!=PIN:raise ValueError('安装清单与本版不一致。')
    paths=['SHA256SUMS']
    for line in table.decode().splitlines():
        h,k=line.split('  ',1)
        p=root/k
        if (not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root.resolve())
            or digest(p.read_bytes())!=h):raise ValueError('安装文件异常 · '+k)
        paths.append(k)
    if set(paths)!={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}:
        raise ValueError('有未列入清单的文件，请使用完整的新解压目录。')
    meta=json.loads((root/'VERSION.json').read_bytes())
    if meta['version']!=VERSION or meta['release'] is not False or meta['live'] is not False:
        raise ValueError('版本或状态异常。')
    return paths

def stage(source,folder):
    paths=check(source)
    root=folder.resolve(strict=True)
    target=root/('CostPilot-'+VERSION)
    if not root.is_dir() or target.exists() or target.is_symlink() or root.is_relative_to(source.resolve()):
        raise ValueError('请指定安装父目录。不能覆盖现有版本或安装到源目录内部。')
    for parent in (root,*root.parents):
        if (parent/'start.py').is_file() and (parent/'SHA256SUMS').is_file():
            raise ValueError('不能安装到旧程序内部，请选外层目录。')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        dest=Path(tmp)/'app'
        for name in paths:
            f=dest/name;f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes((source/name).read_bytes())
        check(dest)
        if target.exists():raise ValueError('目标已存在。')
        dest.rename(target)
    return target

if __name__=='__main__':
    source=Path(__file__).resolve().parent/'CostPilot'
    try:
        if len(sys.argv)==1:
            print('MATCH',VERSION,len(check(source))-1,'files | release=false')
        elif len(sys.argv)==2:
            print('已并排安装，旧目录未改动。新入口为',stage(source,Path(sys.argv[1]))/'Start.cmd')
        else:raise ValueError('python -I -S -B install.py [现有安装父目录]')
    except (OSError,ValueError,KeyError) as e:raise SystemExit(str(e))
