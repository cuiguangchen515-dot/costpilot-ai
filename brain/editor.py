"""A per-session stack. No path, project bytes or component data supplied by the browser."""
import base64
import secrets
import tempfile

import core_tools as core
import lettering, quality, bus_layout
from engineering import Snapshot, build, inspect

SHAPES = {'study':{'version','sha256','target'}, 'restore':{'version','sha256','index','target'}, 'organize':{'version','sha256'}, 'optimize':{'version','sha256'}, 'compose':{'version','sha256'}, 'layout':{'version','sha256'}, 'lettering':{'version','sha256'}, 'inspect':set(), 'preview':{'version','text'}, 'apply':{'version','ticket'}, 'undo':{'version'}}


def stop(reason):
    return core.result('BLOCKED',reason=reason)


class Editor:
    def __init__(self,family,file,content):
        self.family = family
        self.stack = [Snapshot(file,content)]
        self.plans = []
        self.version = 0
        self.saved = [(self.stack,self.plans,'初始工程')]
        self.pending = None

    def view(self, stack, plans, version, status):
        snapshot = stack[-1]
        with tempfile.TemporaryDirectory() as folder:
            path = snapshot.write(folder)
            import materials99
            doc=core.docs(path)
            graph=inspect(doc,self.family)
            graph['materials']=materials99.inspect(doc,self.family)
            if self.family in ('ADC','NODE'):
                import sheet18
                from studio import geometry
                graph['diagram']=sheet18.view(doc)
                graph['geometry']=geometry(path)
            report = quality.assess(path)
        return core.result(status,quality=report,timeline=[dict(index=i,sha256=st[-1].digest,
                           file=st[-1].file,command=label) for i,(st,_,label) in enumerate(self.saved)],version=version,history=list(plans),graph=graph,
                           file=snapshot.file,sha256=snapshot.digest,nativeDRC='NOT_RUN',
                           quote='QUOTE_INCOMPLETE' if plans else 'BASE',
                           archive=base64.b64encode(snapshot.data).decode('ascii'))

    def run(self,d):
        op = d['op']
        if op=='inspect':
            return self.view(self.stack,self.plans,self.version,'INSPECTED')
        if type(d['version'])!=int or d['version']!=self.version:
            return stop('STALE_EDIT')
        if op in ('study','lettering','layout','optimize','compose','organize'):
            current=self.stack[-1]
            if d['sha256']!=current.digest:
                return stop('STALE_EDIT')
            with tempfile.TemporaryDirectory() as folder:
                src=current.write(folder)
                title='CP96_'+self.family+'_'+secrets.token_hex(6)
                try:
                    extra={}
                    if op=='study':
                        from acquisition18 import make
                        profile=self.stack[0].file.split('_')[1]
                        if profile not in ('ADC4','ADC6','NODE4','NODE6') or d['target'] not in (self.family,'NODE'):
                            return stop('STUDY_UNSUPPORTED')
                        path,changes,extra=make(src,folder,self.family,int(profile[-1]),d['target'],secrets.token_hex(5))
                        from studio import geometry
                        import sheet18
                        extra['study']['diagram']=sheet18.view(core.docs(path))
                        extra['study']['geometry']=geometry(path)
                    elif op=='organize':
                        from zones14 import make
                        if self.family!='BUS':return stop('ZONES_UNSUPPORTED')
                        path,changes,extra=make(src,folder,secrets.token_hex(5))
                    elif op in ('optimize','compose'):
                        import optimize12
                        key=current.file.split('_')[1]
                        layers=int(key[-1]) if key in ('BUS4','BUS6','ADC4','ADC6','NODE4','NODE6') else None
                        if op=='compose' and (not layers or self.family not in ('BUS','ADC')):
                            return stop('COMBINATION_UNSUPPORTED')
                        prefix='CP11_NODE'+str(layers) if op=='compose' else 'CP10_'+self.family+str(layers or '')
                        make=optimize12.compose if op=='compose' else optimize12.make
                        path,changes,extra=make(src,folder,prefix+'_'+secrets.token_hex(5),self.family,layers)
                    elif op=='layout':
                        if self.family!='BUS':return stop('LAYOUT_UNSUPPORTED')
                        key=current.file.split('_')[1]
                        if key not in ('BUS4','BUS6'):return stop('LAYOUT_UNSUPPORTED')
                        title='CP97_'+key+'_'+secrets.token_hex(6)
                        path,changes,extra['layout']=bus_layout.make(src,folder,title,int(key[-1]))
                    else:
                        path,changes=lettering.make(src,folder,title)
                except (ValueError,KeyError,IndexError):
                    return stop('NO_SAFE_PATCH')
                return core.result('CANDIDATE',quality=quality.assess(path),source=current.digest,
                                   sha256=core.bridge.sha(path),file=path.name,changes=changes,**extra,
                                   nativeDRC='NOT_RUN',archive=base64.b64encode(path.read_bytes()).decode('ascii'))
        if op=='preview':
            self.pending = None
            if len(self.plans)>=10 or len(self.saved)>=31:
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
            label=reply['plan']['command']
        elif op=='undo':
            if not self.plans:
                return stop('NOTHING_TO_UNDO')
            stack,plans = self.stack[:-1],self.plans[:-1]
            status = 'ROLLED_BACK'
            label='撤销至 '+stack[-1].file
        elif op=='restore':
            i=d['index']
            if type(i)!=int or not 0<=i<len(self.saved) or d['sha256']!=self.stack[-1].digest:
                return stop('STALE_EDIT')
            stack,plans,_=self.saved[i]
            if d['target']!=stack[-1].digest or d['sha256']==d['target']:
                return stop('INVALID_RESTORE')
            label='恢复版本 '+str(i)
            status='RESTORED'
        else:
            return stop('BAD_REQUEST')
        if len(self.saved)>=41:return stop('EDIT_LIMIT')
        # Commit only after successful serialization, audit and graph construction.
        result = self.view(stack,plans,self.version+1,status)
        self.saved.append((stack,plans,label))
        result['timeline'].append(dict(index=len(self.saved)-1,sha256=stack[-1].digest,file=stack[-1].file,command=label))
        self.stack,self.plans,self.version = stack,plans,self.version+1
        return result
