"""Reproduce the reviewed S42 evidence chain. Accept only the reviewed input bytes."""
from datetime import datetime
import json
from pathlib import Path
import sys
import zipfile

import audit_s42_evidence as audit

FINAL = '987109ef32e9fe4dc1a945333d49518f49a4fc92057682526fd82c0fcfa335f9'


def title(data, expected):
    with audit.pymupdf.open(stream=data, filetype='pdf') as doc:
        value = doc.metadata['title'].split(' | ')
    audit.require(value == [audit.PROJECT, expected, '嘉立创EDA(专业版) - V4.1.128'], '工程或版本不符')


def close(supplement, original, final):
    data = final.read_bytes()
    audit.require(audit.digest(data) == FINAL, '仅接受已目视复核的 drc_after.pdf')
    title(data, audit.PROJECT)
    history = audit.replay(supplement, original)
    with zipfile.ZipFile(supplement) as z:
        for name, expected in [('drc1', audit.PROJECT), ('closed', '开始页'),
                               ('reopened', audit.PROJECT + '.' + audit.PROJECT)]:
            title(z.read(name + '.pdf'), expected)
    text, saved = audit.pdf(data)
    second = audit.panel(text, saved, history['lengths_mil'])
    first = datetime.fromisoformat(history['checked']['drc1'])
    closed, reopened = [datetime.fromisoformat(history['captured'][n]) for n in ('closed', 'reopened')]
    audit.require(audit.sequence(first, closed, reopened, second) == 'ORDER_OK_PENDING_VISUAL_REVIEW',
                  '关闭重开顺序不符')
    return dict(project=audit.PROJECT, eda='4.1.128', nativeDoubleDRC='PASS',
                originalSHA256=audit.RETURN, supplementSHA256=audit.SUPPLEMENT,
                afterProjectSHA256=audit.BOARD, finalPDFSHA256=FINAL,
                chronology=dict(firstCheck=first.isoformat(), closedCapture=closed.isoformat(),
                                reopenedCapture=reopened.isoformat(), secondCheck=second.isoformat(),
                                finalCapture=saved.isoformat()),
                excludedOldPanel=history['checked']['drc2'], perRound=history['pcb_each'],
                lengthMatchCount=len(history['lengths_mil']), evidence='reviewed static captures',
                continuousSessionIndependentlyProven=False, workbenchExpandedHash='MISSING',
                mechanicalFit='UNVERIFIED', boardQuote='INCOMPLETE', verifiedSavings=None, release=False)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('Usage: close_s42.py Muse_S42_evidence.zip Muse_return_S42.zip drc_after.pdf')
    print(json.dumps(close(*map(Path, sys.argv[1:])), indent=2))
