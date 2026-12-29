"""Read indexed EPRJ3 boards only. Never follow project references outside sch/pcb."""
from pathlib import Path
import hashlib
from folder98 import need, read, regular, parse, docs, rows, single, summarize


def scan99(index, pcb_name=None):
    idx = Path(index).absolute()
    need(idx.suffix.lower() == '.eprj3', 'EXTENSION')
    for parent in reversed(idx.parents):
        regular(parent)
    base = idx.parent
    raw = read(idx)
    meta = parse(raw.decode('utf-8-sig'))
    need(meta.get('format') == 'folder', 'FORMAT')
    p = meta['profile']
    for key in ('boards', 'pcbs', 'sheets', 'schematics'):
        records = p[key]
        need(type(records) is dict and 0 < len(records) <= 128, 'PROFILE')
        need(all(isinstance(u, str) and u.strip() and v['uuid'] == u for u, v in records.items()), 'INDEX_ID')
    need(pcb_name or len(p['pcbs']) == 1, 'SELECT_PCB_FILENAME')
    digest = hashlib.sha256(raw)
    sheets, boards = {}, {}
    total = 0
    for category, suffix, kind, target in (
        ('pcb', '.epcb2', 'PCB', boards), ('sch', '.esch2', 'SCH_PAGE', sheets)
    ):
        root = regular(base / category)
        need(root.is_dir(), 'MISSING_DIRECTORY')
        files = []
        for entry in root.iterdir():
            if regular(entry).is_dir():
                need(category == 'sch', 'NESTED_PCB')
                for child in entry.iterdir():
                    need(not regular(child).is_dir(), 'NESTED_SHEET')
                    if child.suffix.lower() == suffix:
                        files.append(child)
            elif entry.suffix.lower() == suffix:
                files.append(entry)
        need(len(files) == len(p['pcbs' if kind == 'PCB' else 'sheets']), 'FILE_SET')
        for file in sorted(files):
            total += file.stat().st_size
            need(total <= 96_000_000, 'SIZE')
            content = read(file)
            digest.update(hashlib.sha256(file.relative_to(base).as_posix().encode()).digest())
            digest.update(hashlib.sha256(content).digest())
            data = docs(content)
            t, uid = single(k for k in data if k[0] in ('PCB', 'SCH_PAGE'))
            need(t == kind and uid not in target, 'DOCUMENT_ID')
            page = data[t, uid]
            _, info = single(rows(page, 'META'))
            if t == 'PCB':
                board = p['pcbs'][uid]['board']
                need(board == info['board'] and (board == '' or board in p['boards']), 'PCB_INDEX')
            else:
                parent = p['sheets'][uid]['schematic_uuid']
                need(parent == info['schematic'] and parent in p['schematics'], 'SHEET_INDEX')
                board = p['schematics'][parent]['board']
                need(not board or board in p['boards'], 'SCHEMATIC_BOARD')
            target[uid] = (file.name, board, page)
    need(set(boards) == set(p['pcbs']) and set(sheets) == set(p['sheets']), 'INDEX_INCOMPLETE')
    uid = single(u for u, (name, _, _) in boards.items() if not pcb_name or name == pcb_name)
    _, board, pcb = boards[uid]
    need(board, 'UNLINKED_PCB')
    selected = [page for _, b, page in sheets.values() if b == board]
    need(selected, 'NO_LINKED_SHEETS')
    counts, sig, state = summarize(selected, pcb)
    counts.update(indexPcbs=len(boards), excludedSheets=len(sheets)-len(selected))
    return dict(state=state, report=counts, signature=sig, uid=uid, digest=digest.digest(), pcb=pcb)
