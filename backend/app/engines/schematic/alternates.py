"""Review same-MPN alternatives from the existing project snapshot. No substitutions."""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / 'planning/catalog/eda_library_snapshot.json'


def geometry(device, field, keys):
    entries = device.get(field) or []
    result = {}
    for item in entries:
        number = item.get('number')
        if not number or number in result or any(item.get(k) is None for k in keys):
            return None
        result[number] = tuple(item[k] for k in keys)
    return result or None


def screen(base, other):
    reasons = []
    if not base.get('manufacturer') or not other.get('manufacturer'):
        reasons.append('厂商信息不全')
    elif base['manufacturer'] != other['manufacturer']:
        reasons.append('厂商不同')
    if not other.get('properties', {}).get('Datasheet'):
        reasons.append('候选缺数据手册链接')
    if not other.get('description'):
        reasons.append('候选规格缺失')
    if other.get('role') != base.get('role'):
        reasons.append('器件类型不同')
    if not base.get('footprint_uuid') or base['footprint_uuid'] != other.get('footprint_uuid'):
        reasons.append('封装标识不同或缺失')
    for field, keys, label in [
        ('pins', ('x', 'y', 'side', 'length'), '符号引脚'),
        ('pads', ('x', 'y', 'width', 'height', 'shape', 'plated'), '封装焊盘'),
    ]:
        a, b = (geometry(d, field, keys) for d in (base, other))
        if not a or not b:
            reasons.append(label+'资料不完整')
        elif a != b:
            reasons.append(label+'编号或几何不同')
    for device in (base, other):
        if device.get('mapping', {}).get('numbers_equal') is not True:
            reasons.append('引脚与焊盘编号对应关系未确认')
            break
    if other.get('part_class') != base.get('part_class'):
        reasons.append('物料分类不同，需复核费用')
    return dict(supplier=other['supplier_part'], category=other.get('part_class'),
                status='BLOCKED' if reasons else 'REVIEW_ONLY', reasons=reasons)


def screening(bom, snapshot=None):
    if snapshot is None:
        snapshot = json.loads(CATALOG.read_text(encoding='utf8'))
    devices = snapshot['devices']
    results = []
    for row in bom:
        same = [v for v in devices if v.get('supplier')=='LCSC' and
                v.get('manufacturer_part')==row['mpn'] and v.get('supplier_part')]
        current = [v for v in same if v['supplier_part']==row['supplier']]
        if len(current)!=1:
            continue
        candidates = [screen(current[0],v) for v in same if v['supplier_part']!=row['supplier']]
        results.append(dict(supplier=row['supplier'], category=current[0].get('part_class'),
                            candidates=candidates))
    return dict(capturedAt=snapshot['captured_at'], matched=results)
