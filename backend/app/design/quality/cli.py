"""Offline entry point: python -m app.design.quality.cli <mode> input.json output.json."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from .net_contract import compile_contract, compare_closed_loop, ContractError
from .schematic_wiring import plan_wiring
from .pcb_style import review_pcb_style


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['wire-plan','net-compare','pcb-style'])
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.input.resolve()==args.output.resolve():
        parser.error('input and output must differ')
    try:
        data=json.loads(args.input.read_text(encoding='utf-8'))
        if args.mode=='wire-plan': result=plan_wiring(**data)
        elif args.mode=='net-compare':
            contract=compile_contract(data['plan'],data['all_pins'])
            result=compare_closed_loop(contract,**data['snapshots'])
        else:result=review_pcb_style(**data)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        result={'status':'BLOCKED','reason':str(exc)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0 if result['status'] in ('PASS','PLAN_READY') else 2

if __name__=='__main__':raise SystemExit(main())
