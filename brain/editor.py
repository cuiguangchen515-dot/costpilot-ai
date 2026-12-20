"""A per-session stack. No path, project bytes or component data supplied by the browser."""
import base64
import secrets
import tempfile

import core_tools as core
from engineering import Snapshot, build, inspect

SHAPES = {'inspect':set(), 'preview':{'version','text'}, 'apply':{'version','ticket'}, 'undo':{'version'}}


def stop(reason):
    return core.result('BLOCKED',reason=reason)


class Editor:
    def __init__(self,family,file,content):
        self.family = family
        self.stack = [Snapshot(file,content)]
        self.plans = []
        self.version = 0
        self.pending = None

    def view(self, stack, plans, version, status):
        snapshot = stack[-1]
        with tempfile.TemporaryDirectory() as folder:
            graph = inspect(core.docs(snapshot.write(folder)),self.family)
        return core.result(status,version=version,history=list(plans),graph=graph,
                           file=snapshot.file,sha256=snapshot.digest,nativeDRC='NOT_RUN',
                           quote='QUOTE_INCOMPLETE' if plans else 'BASE',
                           archive=base64.b64encode(snapshot.data).decode('ascii'))

    def run(self,d):
        op = d['op']
        if op=='inspect':
            return self.view(self.stack,self.plans,self.version,'INSPECTED')
        if type(d['version'])!=int or d['version']!=self.version:
            return stop('STALE_EDIT')
        if op=='preview':
            self.pending = None
            if len(self.plans)>=10:
                return stop('EDIT_LIMIT')
            title = 'CP95_'+self.family+'_'+secrets.token_hex(6)
            reply,target = build(self.stack[-1],self.family,d['text'],title)
            if target:
                reply['ticket'] = secrets.token_hex(24)
                self.pending = (reply['ticket'],title,d['text'],target.digest)
            return reply
        pending,self.pending = self.pending,None
        if op=='apply':
            if not pending or d['ticket']!=pending[0]:
                return stop('PREVIEW_REQUIRED')
            _,title,text,digest = pending
            reply,target = build(self.stack[-1],self.family,text,title)
            if not target or target.digest!=digest:
                return stop('EDIT_MISMATCH')
            stack,plans = self.stack+[target],self.plans+[reply['plan']]
            status = 'APPLIED'
        elif op=='undo':
            if not self.plans:
                return stop('NOTHING_TO_UNDO')
            stack,plans = self.stack[:-1],self.plans[:-1]
            status = 'ROLLED_BACK'
        else:
            return stop('BAD_REQUEST')
        # Commit only after successful serialization, audit and graph construction.
        result = self.view(stack,plans,self.version+1,status)
        self.stack,self.plans,self.version = stack,plans,self.version+1
        return result
