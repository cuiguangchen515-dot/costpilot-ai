"""Offline CP42 evidence replay and timeline preflight. Never authorizes a release."""
import argparse, hashlib, io, json, math, re, zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pymupdf

CN = timezone(timedelta(hours=8))
SUPPLEMENT = '6842fb9a5d4d2f8dd9090735523430034b0874e1db5a4a266c5a597dea9149ce'
RETURN = 'e18b9166e65f7642ab07c44249a4446e9ee8442d5439ea3ed4dd5c13f3361a45'
BOARD = '225ba9c7a212e27756385f5a53bf7dc77ca139f62f21d56abccdc80af554a05a'
EXPECTED = dict(GND=4094.3, IN1=418.3, IN2=418.3, IN3=418.3, OUT1=501, OUT2=501, TAP3=501)
PROJECT = 'CP42_FVL_H_G'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def pdf(data):
    with pymupdf.open(stream=data, filetype='pdf') as doc:
        raw = doc.metadata['creationDate'].replace("'", "")
        stamp = datetime.strptime(raw, 'D:%Y%m%d%H%M%S%z').astimezone(CN)
        body = ''.join(''.join(page.get_text().split()) for page in doc)
        return body, stamp


def local(stamp):
    return datetime.strptime(stamp, '%Y-%m-%d%H:%M:%S').replace(tzinfo=CN)


def panel(text, saved, lengths):
    times = re.findall(r'检查时间(\d{4}-\d\d-\d\d\d\d:\d\d:\d\d)', text)
    require(len(times) == 1, '缺少唯一的面板检查时间')
    stamp = local(times[0])
    require(stamp <= saved, '检查晚于 PDF 留档，核实设备时区')
    require(all(x in text for x in ('CP42', '网络(7)', '飞线(0)', '全部(0)',
            'DRC检查完成，未发现问题', '检查项126项')), '核实工程、网络、飞线、126 项及问题数')
    for net, length in lengths.items():
        match = re.search(r'(?<![A-Z0-9])' + net + r'\(([\d.]+)mil\)', text)
        require(match and float(match[1]) == round(length, 1), '走线长度不匹配或不可见 ' + net)
    return stamp


def sequence(first, closed, reopened, second):
    if not first < closed < reopened:
        return 'INVALID_CLOSE_REOPEN_ORDER'
    if second <= reopened:
        return 'MISSING_FRESH_POST_REOPEN_DRC'
    return 'ORDER_OK_PENDING_VISUAL_REVIEW'


def board_lengths(path):
    require(digest(path.read_bytes()) == RETURN, '原回传包摘要不符')
    with zipfile.ZipFile(path) as archive:
        data = archive.read('costpilot-s42-return/native/after.epro2')
    require(digest(data) == BOARD, '回存件不符')
    with zipfile.ZipFile(io.BytesIO(data)) as board:
        lines = board.read(PROJECT + '.epru').decode().splitlines()
    lengths = Counter()
    pcb = False
    for row in lines:
        if not row.startswith(('{"type":"DOCHEAD"', '{"type":"LINE"')):
            continue
        head, body = row.split('||', 1)
        obj = json.loads(body.rstrip('|'))
        if json.loads(head)['type'] == 'DOCHEAD':
            pcb = obj['docType'] == 'PCB'
        elif pcb and obj.get('netName'):
            lengths[obj['netName']] += math.hypot(obj['startX'] - obj['endX'], obj['startY'] - obj['endY'])
    require({n:round(v, 1) for n,v in lengths.items()} == EXPECTED, '工程走线长度与基线不符')
    return {n:round(v, 7) for n,v in sorted(lengths.items())}


def replay(path, prior):
    from PIL import Image
    require(digest(path.read_bytes()) == SUPPLEMENT, '补证包摘要不符')
    lengths = board_lengths(prior)
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, 'CRC')
        hashes = {n:digest(z.read(n)) for n in z.namelist() if n != 'SHA256SUMS'}
        require(len(hashes) == 9 and len(z.namelist()) == 10, '补证项数不符')
        require(sorted(z.read('SHA256SUMS').decode().splitlines()) ==
                sorted(f'{v}  {n}' for n,v in hashes.items()), '清单不符')
        pages = {n[:-4]:pdf(z.read(n)) for n in hashes if n.endswith('.pdf')}
        sizes = {}
        for n in ['schematic.png', 'pcb.png']:
            with Image.open(io.BytesIO(z.read(n))) as img:
                sizes[n] = img.size
                img.verify()
    for n, token in [('closed', '开始页器件类型'), ('reopened', 'RevS42'), ('schematic_drc', '完成设计规则检查')]:
        require(PROJECT in pages[n][0] and token in pages[n][0], n)
    require('CP39_FVL_H_G' in pages['previous391'][0], '旧工程不符')
    result = re.search(r'([\d:-]{18})\[信息\]:完成设计规则检查。致命错误：0,错误：0，警告：0，信息：0。', pages['schematic_drc'][0])
    require(result, '未见原理图全零结论')
    checked = {n:panel(*pages[n], lengths) for n in ('drc1', 'drc2')}
    checked['schematic_drc'] = local(result[1])
    timeline = sequence(checked['drc1'], pages['closed'][1], pages['reopened'][1], checked['drc2'])
    return dict(project=PROJECT, release=False, verifiedSavings=None, quote='INCOMPLETE',
                supplement_sha256=SUPPLEMENT, return_sha256=RETURN, after_sha256=BOARD,
                files=hashes, pixels=sizes, lengths_mil=lengths,
                captured={n:t.isoformat() for n,(_,t) in pages.items()},
                checked={n:t.isoformat() for n,t in checked.items()},
                pcb_each=dict(items=126, problems=0, airwires=0, nets=7),
                sequence=timeline, workbench_hash_expanded='MISSING')


def preflight(paths):
    require(len(paths) in (1, 4), '提供一份复检 PDF，或依次提供首检、关闭、重开和复检 PDF')
    if len(paths) == 1:
        first, c, r = [local('2026-12-27' + t) for t in ('11:07:41', '11:08:09', '11:08:44')]
    else:
        before, closed, reopened = [pdf(p.read_bytes()) for p in paths[:3]]
        first = panel(*before, EXPECTED)
        c, r = closed[1], reopened[1]
        require(PROJECT in closed[0] and '开始页器件类型' in closed[0], '核实关闭页')
        require(PROJECT in reopened[0] and 'RevS42' in reopened[0], '核实重开页')
    second = panel(*pdf(paths[-1].read_bytes()), EXPECTED)
    status = sequence(first, c, r, second)
    print(first, c, r, second, status)
    return 0 if status == 'ORDER_OK_PENDING_VISUAL_REVIEW' else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true')
    parser.add_argument('paths', type=Path, nargs='+')
    args = parser.parse_args()
    try:
        if args.preflight:
            raise SystemExit(preflight(args.paths))
        require(len(args.paths) == 2, '提供补证 ZIP 和原回传 ZIP')
        print(json.dumps(replay(*args.paths), indent=2, ensure_ascii=False))
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, RuntimeError) as exc:
        parser.exit(2, f'REVIEW_REQUIRED {exc}\n')
