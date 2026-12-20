"""Logical nets for the three known 5 V templates. Never edit an EDA document."""
from uuid import UUID, uuid5

from .planner import LIB, require

# Ports are explicitly declared per template. Do not join networks by name alone.
INPUT = {'3V3':'VIN', '1V8':'VIN', '555':'5V'}


def compose(project, shared_pages=None):
    """Build a second, cross-page view of the original nets. Page numbers start at 1."""
    sheets = project['schematics']
    members = [] if shared_pages is None else shared_pages
    require(isinstance(members, list) and all(type(n) is int and 1 <= n <= len(sheets)
                                            for n in members), '共用电源的图页编号超出范围')
    require(len(set(members)) == len(members), '图页编号重复')
    require(len(members) != 1, '请选择至少两页共用电源，或保持各页独立')
    members = sorted(members)
    meta = project['metadata']
    pins = meta['pins']
    seen, net_ids, devices, groups, modules = set(), set(), set(), {}, []
    scope = UUID(project['id'])
    for number, sheet in enumerate(sheets, 1):
        sid = sheet['id']
        require(sheet['page_index'] == number-1 and sheet['project_id'] == project['id'],
                '图页归属不符')
        page = meta['pages'][sid]
        key = page['profile']
        require(key in INPUT and page['nets'] == LIB[key]['nets'], '模块网络与样例不符')
        template = LIB[key]['parts']
        refs = {}
        for c in sheet['components']:
            ref = c['designator']
            require(c['id'] not in devices and c['schematic_id'] == sid and ref in template,
                    '器件归属不符')
            require(c['manufacturer_part'] == template[ref]['mpn'] and
                    c['supplier_part'] == template[ref]['supplier'], '器件身份不符')
            refs[c['id']] = ref
            devices.add(c['id'])
        require(len(refs)==len(template) and set(refs.values())==set(template), '模块器件不完整')
        aliases = {INPUT[key]:'EXT_5V', 'GND':'COMMON_GND'} if number in members else {}
        modules.append(dict(page=number, profile=key, sheetId=sid, input=INPUT[key],
                            output='VOUT' if key!='555' else None, shared=bool(aliases)))
        local_names, local_pins = set(), set()
        for net in sheet['nets']:
            local = net['name']
            require(net['schematic_id']==sid and net['id'] not in net_ids and
                    local not in local_names and net['pin_ids'], '重复、空白或异页网络')
            local_names.add(local)
            net_ids.add(net['id'])
            name = aliases.get(local, f'P{number}.{local}')
            group = groups.setdefault(name, dict(name=name, shared=local in aliases,
                id=uuid5(scope,'composed/'+name).hex, endpoints=[], pins=[]))
            group['endpoints'].append(dict(page=number, local=local, netId=net['id']))
            for pid in net['pin_ids']:
                pin = pins.get(pid)
                require(pin and pid not in seen and pin['id']==pid and pin['net_id']==net['id']
                        and pin['component_id'] in refs, '重复或异页引脚')
                label = refs[pin['component_id']]+'.'+pin['pin_number']
                require(label not in local_pins and page['nets'].get(label)==local, '引脚网络不符')
                group['pins'].append(dict(page=number, ref=f'P{number}.{label}', id=pid))
                local_pins.add(label)
                seen.add(pid)
        require(local_pins==set(page['nets']), '模块缺少引脚')
    require(seen==set(pins), '发现未分配引脚')
    require(len(groups)==len(net_ids)-2*max(0,len(members)-1), '组合网络计数不符')
    return dict(scope='LOGICAL_PREVIEW_ONLY', sharedPages=members,
                id=uuid5(scope,'s36/'+','.join(map(str,members))).hex,
                modules=modules, nets=list(groups.values()), localNetCount=len(net_ids),
                pinCount=len(seen), nominalExternalV=5 if members else None)
