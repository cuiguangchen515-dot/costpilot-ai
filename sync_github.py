"""Publish only this verified snapshot to a new review branch, never directly to main."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
URL='https://github.com/cuiguangchen515-dot/costpilot-ai.git'
BASE='a51188a0b3290c0cc1f68ff124eaca28c8b05ada'
BRANCH='review/verified-s98-s99'


def cmd(cwd,*args):
    subprocess.run(list(args),cwd=cwd,check=True)


def git(cwd,*args):
    return subprocess.check_output(['git',*args],cwd=cwd).decode('utf8').strip()


def copy_snapshot(repo):
    target=repo/'verified'/'s99'
    target.mkdir(parents=True,exist_ok=False)
    paths=[]
    for line in (ROOT/'SHA256SUMS.txt').read_text('utf8').splitlines():
        sha,name=line.split('  ',1)
        path=ROOT/name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT) or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('MANIFEST')
        dest=target/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,dest)
        paths.append(dest.relative_to(repo).as_posix())
    shutil.copyfile(ROOT/'SHA256SUMS.txt',target/'SHA256SUMS.txt')
    paths.append('verified/s99/SHA256SUMS.txt')
    cmd(target,sys.executable,'-B','run.py','verify')
    cmd(target,sys.executable,'-B','run.py','offline')
    for i in range(0,len(paths),40):
        cmd(repo,'git','add','--',*paths[i:i+40])
    staged=set(git(repo,'diff','--cached','--name-only').splitlines())
    if staged!=set(paths):
        raise ValueError('UNEXPECTED_STAGED_SET')
    cmd(repo,'git','diff','--cached','--stat','--stat-count=6')


def public_check(repo):
    cmd(repo,sys.executable,'-B','tools/public_check.py','--history','--pdf')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--push',action='store_true',help='publish review branch after all checks')
    args=ap.parse_args()
    cmd(ROOT,sys.executable,'-B','run.py','verify')
    with tempfile.TemporaryDirectory() as tmp:
        repo=Path(tmp)/'repo'
        cmd(ROOT,'git','-c','core.autocrlf=false','clone','--single-branch','--branch','main',URL,str(repo))
        if git(repo,'rev-parse','HEAD')!=BASE:
            raise SystemExit('BASE_CHANGED: review updated main first')
        cmd(repo,'git','config','core.autocrlf','false')
        cmd(repo,'git','switch','-c',BRANCH)
        copy_snapshot(repo)
        public_check(repo)
        email=git(repo,'config','user.email')
        if not email.endswith('@users.noreply.github.com'):
            raise SystemExit('GitHub noreply email required for local publishing')
        cmd(repo,'git','commit','-m',
            'Add reviewed S9.8 snapshot and S9.9 offline native PCB checks')
        public_check(repo)
        if not args.push:
            print('DRY_RUN_OK no remote changes')
            return
        ref='refs/heads/'+BRANCH
        if git(repo,'ls-remote','--heads','origin',ref):
            raise SystemExit('BRANCH_EXISTS')
        cmd(repo,'git','push','origin','HEAD:'+ref)
        if git(repo,'ls-remote','--heads','origin',ref).split()[0]!=git(repo,'rev-parse','HEAD'):
            raise SystemExit('PUSH_NOT_CONFIRMED')
        print('PUSH_VERIFIED',git(repo,'rev-parse','HEAD'))


if __name__=='__main__':
    main()
