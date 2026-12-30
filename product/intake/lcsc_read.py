"""Optional read-only helper. No project or BOM is read. No redirect, write tool, checkout or purchase."""
import os,json,re,sys,urllib.request,urllib.error
from datetime import datetime,timezone,timedelta
from pathlib import Path

URL='https://agent.szlcsc.com/mcp'
VERSION='2025-06-18'
LIMIT=4_000_000
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def check(ok,reason):
    if not ok:raise ValueError(reason)

def transport(headers,request):
    data=json.dumps(request,ensure_ascii=False).encode()
    req=urllib.request.Request(URL,data=data,headers=headers,method='POST')
    with urllib.request.build_opener(NoRedirect).open(req,timeout=25) as r:
        session=r.headers.get('Mcp-Session-Id')
        if request.get('id') is None:return session,None
        if r.headers.get_content_type()=='text/event-stream':
            count=0;event=[]
            while count<LIMIT:
                line=r.readline(LIMIT+1-count)
                if not line:break
                count+=len(line)
                check(count<=LIMIT,'响应超限。')
                if line.startswith(b'data:'):event.append(line[5:].strip())
                if not line.strip() and event:
                    msg=json.loads(b'\n'.join(event));event=[]
                    if msg.get('id')==request['id']:return session,msg
            raise ValueError('未取得商城响应。')
        raw=r.read(LIMIT+1)
        check(len(raw)<=LIMIT,'响应超限。')
        return session,json.loads(raw)

def connect(token,send=transport):
    check(re.fullmatch(r'[\x21-\x7e]{1,8192}',token),'请在本机配置商城授权环境变量 LCSC_MCP_TOKEN。不要把凭据发给他人。')
    headers={'Content-Type':'application/json','Accept':'application/json, text/event-stream','Authorization':'Bearer '+token}
    seq=0
    def call(method,params):
        nonlocal seq
        seq+=1;req=dict(jsonrpc='2.0',method=method,params=params)
        if method!='notifications/initialized':req['id']=seq
        session,msg=send(headers,req)
        if session:
            check(re.fullmatch(r'[\x21-\x7e]{1,512}',session),'会话标识无效。')
            headers['Mcp-Session-Id']=session
        if 'id' not in req:return
        check(type(msg)==dict and msg.get('id')==seq and 'result' in msg and 'error' not in msg,'商城未返回可核查的数据。')
        return msg['result']
    info=call('initialize',dict(protocolVersion=VERSION,capabilities={},clientInfo=dict(name='CostPilot-read',version='1.0')))
    check(info['protocolVersion']==VERSION,'协议版本不同，改用商城授权客户端查询。')
    headers['MCP-Protocol-Version']=VERSION
    call('notifications/initialized',{})
    allowed={}
    for t in call('tools/list',{})['tools']:
        name=t['name']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',name):continue
        if not re.search('price|stock|inventory|product|search|detail|goods',name,re.I):continue
        if re.search('order|cart|add|write|upload|submit|buy|create|delete|update|pay|save|bom',name,re.I):continue
        if t.get('annotations',{}).get('readOnlyHint') is not True:continue
        allowed[name]=t['inputSchema']
    return call,allowed

def capture(call,allowed,tool,key,code,qtyKey=None,qty=None):
    check(tool in allowed,'请选择商城声明为只读的查询工具。')
    schema=allowed[tool];props=schema['properties']
    check(re.fullmatch(r'C[1-9]\d{2,10}',code) and key in props and props[key].get('type')=='string','只允许查询单个 C 编号。')
    args={key:code}
    if qtyKey:
        check(qtyKey!=key and qtyKey in props and props[qtyKey]['type'] in ('integer','number') and
            type(qty)==int and 1<=qty<=10000000,'采购数量参数错误。')
        args[qtyKey]=qty
    check(set(schema.get('required',[]))<=set(args),'商城还需其他参数，使用官方客户端查询。')
    result=call('tools/call',dict(name=tool,arguments=args))
    check(not result.get('isError') and code in json.dumps(result,ensure_ascii=False),'无匹配编号的结果，不作为报价凭证。')
    return dict(endpoint=URL,queriedAt=datetime.now(timezone(timedelta(hours=8))).isoformat(),tool=tool,
        arguments=args,result=result,verified=False)

def main(args):
    check(len(args) in (0,3,5),'lcsc_read.py [只读工具名 编号字段 C编号 [数量字段 数量]]')
    call,allowed=connect(os.getenv('LCSC_MCP_TOKEN',''))
    if not args:
        print(json.dumps(allowed,ensure_ascii=True,indent=2))
        check(allowed,'未发现明确声明为只读的商品查询。请使用立创商城授权客户端。')
        return
    if len(args)==5:args[-1]=int(args[-1])
    record=capture(call,allowed,*args)
    dest=Path(args[2]+'_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.json')
    with dest.open('x',encoding='utf8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
    print('已保存查询原件，仍需确认含税口径、库存、起订、交期和阶梯。',dest)
if __name__=='__main__':
    try:main(sys.argv[1:])
    except urllib.error.HTTPError as e:raise SystemExit('商城接口 HTTP '+str(e.code)+'，未取得报价。')
    except (OSError,KeyError,TypeError,AttributeError,ValueError) as e:
        raise SystemExit(str(e) if type(e)==ValueError else '无法核对商城响应或保存原件。未确认报价。')
