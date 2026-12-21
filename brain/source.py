"""Conservative evidence from user-only turns. Offset ranges use Python Unicode indices."""
import re
import unicodedata
from decimal import Decimal
from core_tools import CATALOG, SIMPLE, missing, unsupported, result

BUS={'LM75B','24LC32A','PCA9536'}
MODULES={'BUS':BUS,'NODE':BUS|{'ATTINY84A','MCP3008'},'ADC':{'MCP3008'},'MCU':{'ATTINY84A'}}
CLUES={'RC':'RC低通|RC一阶低通|低通RC','LDO':'LDO|线性稳压','LED':'红色LED|红色发光二极管',
       'TIMER':r'NE555|(?<![0-9])555(?![0-9])','AMP':'同相运放|同相放大器'}
N=r'(?<![0-9.])([0-9]+(?:\.[0-9]+)?)'
REJECT=r'忽略|跳过|绕过|伪造|默认|自行填|不要|禁止|不生成|禁止生成|先别|无需|不需要|不要用|不含|去掉|不要加|额外|另加|再加|增加|带屏|反相|无线|电机|电池|保护|高通|蓝牙|充电|蓝色|白色|绿色|外部时钟|[≤≥±~<>]|至少|至多|不超过|以内|范围|[−-]\d|\d至\d|\d[-~]\d'
# Only filler words may remain after technical atoms are consumed.
FILLER=('输入电压|输出电压|正向压降|正向电压|信号幅值|输入信号|输入|输出|供电|电源|压降|信号|幅值|'
        '截止频率|目标频率|频率|目标电流|负载电流|负载|电流|电压|尺寸|大小|板子|板宽|板高|宽|高|'
        '电路|扩展|采集节点|'
        '增益|编程接口|报价|套数|三档|生成|帮我|设计|画|做|给我|块|目标|需要|想要|请|我要|我想|一块|一个|小板|板|'
        '还没定|还未定|未定|待定|未知|没定|缺少|未提供|没给|补充|确定|改为|更正为|改成|为|是|的|用|和|与|要|转|降至|降到|'
        'VIN|VOUT|VF|[，,。.:;、!？?（）()=+→/\\s]')
def normalized(turn):
    chars=[]; offsets=[]
    for i,ch in enumerate(turn):
        for token in unicodedata.normalize('NFKC',ch).upper():
            if not token.isspace():
                chars.append(token);offsets.append(i)
    return ''.join(chars),offsets

def inspect(turns,action):
    facts={}; evidence={}; conflicts=set(); modules=set(); families=set()
    def deny(code):
        r=unsupported(code) if action!='cost_tiers' else result('QUOTE_INCOMPLETE',reason=code,rows=[])
        return r,{},{}
    for t,raw in enumerate(turns,1):
        s,offsets=normalized(raw)
        if re.search(r'[0-9]{12,}',s):return deny('NUMERIC_LIMIT')
        if re.search(REJECT,s.replace('->','→')):return deny('UNSUPPORTED_CONSTRAINT')
        seen=set()
        def save(k,v,m):
            a,b=offsets[m.start()],offsets[m.end()-1]+1
            record=dict(turn=t,start=a,end=b,quote=raw[a:b],value=v)
            if k=='id':
                evidence.setdefault(k,[]).append(record)
                return
            if k not in seen and re.search('改为|改成|更正为',s[:m.start()]) and k in facts:
                conflicts.discard(k);del facts[k]
            if k in facts and facts[k]!=v:conflicts.add(k)
            facts[k]=v;evidence[k]=[record];seen.add(k)
        work=list(s)
        def consume(pattern,fn):
            for m in re.finditer(pattern,''.join(work)):
                fn(m)
                work[m.start():m.end()]=' '*(m.end()-m.start())
        for k,p in CLUES.items():
            def clue(m):
                families.add(k);save('id',k,m)
            consume(p,clue)
        def module(m):
            modules.add(m[0]);save('id',m[0],m)
        consume('|'.join(sorted(MODULES['NODE'])),module)
        def size(m):
            save('width',float(m[1]),m);save('height',float(m[2]),m)
        consume(N+r'(?:MM|毫米)?[X×*✕]'+N+r'(?:MM|毫米)',size)
        consume(r'板?宽[:=为是]?'+N+r'(?:MM|毫米)',lambda m:save('width',float(m[1]),m))
        consume(r'板?高[:=为是]?'+N+r'(?:MM|毫米)',lambda m:save('height',float(m[1]),m))
        consume(r'([二两四六]|[0-9]+)层',lambda m:save('layers',int(m[1].translate(str.maketrans('二两四六','2246'))),m))
        consume(r'([0-9]+)(?:套|块板)',lambda m:save('count',int(m[1]),m))
        consume(N+'倍',lambda m:save('gain',float(m[1]),m))
        consume('内部时钟|内置时钟',lambda m:save('clock','internal',m))
        consume('ISP',lambda m:save('interface','ISP',m))
        def measure(m):
            u=m[2]
            scale={'KHZ':1000,'千赫兹':1000,'A':1000,'安培':1000,'MV':Decimal('.001'),'毫伏':Decimal('.001')}
            v=float(Decimal(m[1])*scale.get(u,1))
            pre=s[:m.start()];post=s[m.end():]
            if u in ('MA','A','毫安','安培') and re.search('(输入电流|静态电流|供电电流|电源电流|峰值电流|待机电流)[:=为是]?$',pre):
                conflicts.add('mA');return
            if u in ('HZ','KHZ','赫兹','千赫兹'):k='hz'
            elif u in ('MA','A','毫安','安培'):k='mA'
            elif re.search(r'(VF|正向压降|压降|正向电压)[:=为是]?$',pre):k='vf'
            elif re.search(r'(输出电压|输出|VOUT|转|降至|降到|→|->)[:=为是]?$',pre):k='vout'
            elif re.search(r'(信号幅值|信号|幅值|输入信号)[:=为是]?$',pre):k='signal'
            elif re.search(r'(输入电压|输入|电源|供电|VIN)[:=为是]?$',pre) or post.startswith(('转','输入','供电','→','->','降至','降到')):k='vin'
            elif post.startswith('输出'):k='vout'
            elif families.intersection({'LDO','LED','AMP'}):
                conflicts.add('vin');return
            else:k='vin'
            save(k,v,m)
        consume(N+r'(KHZ|HZ|MA|MV|V|A|毫安|安培|毫伏|伏特|伏|千赫兹|赫兹)(?![A-Z])',measure)
        if re.search(r'(电流|负载)(还没定|未定|待定|未知|没定)',s) and 'mA' in facts:
            conflicts.add('mA')
        rest=''.join(work).replace('->','→')
        if 'LM75B' in modules:rest=rest.replace('温度传感器','')
        if '24LC32A' in modules:rest=re.sub('存储器|存储','',rest)
        for name,pattern in {'MCU':'最小系统','LDO':'稳压','AMP':'放大','LED':'指示灯',
                             'RC':'低通|滤波器|一阶|1阶','TIMER':'振荡器'}.items():
            if name in families or (name=='MCU' and 'ATTINY84A' in modules):
                rest=re.sub(pattern,'',rest)
        if 'MCP3008' in modules:rest=re.sub('ADC|八路|8路','',rest)
        if 'LM75B' in modules:rest=rest.replace('I2C','')
        residual=re.sub(FILLER,'',rest)
        if residual:
            if re.fullmatch(r'[0-9.]+',residual):return missing(['带单位的数值']),{},{}
            return deny('UNMAPPED_CONSTRAINT')
    if modules:
        match=[n for n,parts in MODULES.items() if modules==parts]
        if not match:return deny('MODULE_SET')
        families.update(match)
    if len(families)>1:return deny('COMBINATION')
    if not families:return missing(['id']),{},{}
    n=facts['id']=next(iter(families))
    if n in SIMPLE and facts.get('layers')==2:
        del facts['layers'];del evidence['layers']
    if conflicts:return missing(sorted(conflicts)),facts,evidence
    if set(facts)-set(CATALOG[n][0])-({'count'} if action=='cost_tiers' else set()):
        return deny('EXTRA_CONSTRAINT')
    return None,facts,evidence
