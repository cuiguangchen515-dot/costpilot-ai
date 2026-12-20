"""Read-only preview APIs. No editor, storage, model service or shell calls."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict, StrictInt
from ..engines.schematic.planner import LIB, compile_book, reflow

router=APIRouter(prefix='/schematic',tags=['schematic'])


class Preview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    requests:list[str]=Field(min_length=1,max_length=8)
    compact:bool=True
    optimize:bool=False
    shared_pages:list[StrictInt]=Field(default_factory=list,max_length=8)


@router.get('/examples')
def examples():
    return {k:LIB[k]['request'] for k in ['3V3','1V8','555']}


@router.post('/preview')
def preview(body:Preview):
    if any(not x.strip() or len(x)>180 for x in body.requests):
        raise HTTPException(422,'每行须为 1 至 180 个字符')
    try:
        return (reflow if body.optimize else compile_book)(body.requests,body.compact,body.shared_pages)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
