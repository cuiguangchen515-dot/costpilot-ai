"""CostPilot AI-01 public CLI. Mock is the default, live access is opt-in."""
import sys
import json
import argparse
from pathlib import Path
from providers import TOOLS, Mock, Failure, strict
from dispatcher import Dispatcher
import core_tools as core
from acceptance import run

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('list_circuits')
    sub.add_parser('acceptance')
    ask=sub.add_parser('ask')
    ask.add_argument('text')
    ask.add_argument('--followup',action='append',default=[])
    ask.add_argument('--action',choices=TOOLS,default='validate')
    ask.add_argument('--prices',type=Path)
    ask.add_argument('--out',default='projects',type=Path)
    if not (core.HERE/'OFFLINE_ONLY').exists():
        live=sub.add_parser('live-acceptance')
        live.add_argument('--allow-paid-deepseek',action='store_true',required=True)
        live.add_argument('--rates',type=Path)
    args=parser.parse_args()
    if args.cmd=='acceptance':return 0 if run(Path('Muse_return_AI01')) else 1
    if args.cmd=='live-acceptance':
        rates=strict(args.rates.read_bytes()) if args.rates else None
        return 0 if run(Path('Muse_return_AI01_live'),True,rates) else 1
    if args.cmd=='list_circuits':r=core.list_circuits()
    else:
        d=Dispatcher(args.out,strict(args.prices.read_bytes()) if args.prices else None)
        history=[]
        for turn in [args.text,*args.followup]:
            decision=d.ask(Mock(),turn,args.action)
            history.append(decision)
            if decision['status']!='NEEDS_INPUT':break
        r=dict(provider='mock',turns=history,release=False)
    print(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False))
    return 0

if __name__=='__main__':
    try:rc=main()
    except FileExistsError:
        print('OUTPUT_EXISTS. Use a new working directory.');rc=2
    except Failure:
        print('DEEPSEEK_CONFIG_ERROR');rc=2
    except (ValueError,OSError,KeyError,TypeError,RuntimeError):
        print('BLOCKED. Check input, dependencies and integrity.');rc=2
    sys.exit(rc)
