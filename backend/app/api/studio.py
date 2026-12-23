"""Local FastAPI facade for the portable S9 adapter."""
import sys
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'brain'))
from studio import handle, local, fail, handle_reopen

router=APIRouter(tags=['studio'])

@router.post('/studio/reopen')
@router.post('/studio')
async def studio_api(request:Request):
    if not local(request.headers):
        return JSONResponse(fail('LOCAL_ONLY'),status_code=403)
    importing=request.url.path.endswith('/reopen')
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>(1080000 if importing else 16384):return JSONResponse(fail('TOO_LARGE'),status_code=413)
        raw.extend(chunk)
    result=await run_in_threadpool(handle_reopen if importing else handle,bytes(raw))
    return JSONResponse(result,headers={'Cache-Control':'no-store'})
