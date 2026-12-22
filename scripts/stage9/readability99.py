"""Readability of the 3 fixed demonstration boards. No application or web server."""
import sys
import json
from pathlib import Path


def no_external(event,args):
    if event.startswith(('socket.','subprocess.','os.spawn','os.exec','os.system','os.startfile')):
        raise PermissionError('Offline geometry only')


def review(root,destination):
    sys.path.insert(0,str(root/'brain'))
    import core_tools as c
    import quality
    import lettering
    import bus_layout
    tasks=json.loads((root/'brain'/'demands.json').read_bytes())[2:5]
    destination.mkdir()
    reports={}
    for task,profile in zip(tasks,['LED','BUS4','NODE6']):
        q=task['parameters']
        c.check(q['id']+str(q.get('layers',''))==profile,'PROFILE')
        source=destination/('CP99_'+profile+'_BASE.epro2')
        counts=c._materialize(q,source)
        original=c.docs(source)
        pins=c.pin_map(c.bridge.pcb_of(original))
        old=quality.evaluate(original)
        title='CP99_'+profile+'_REVIEW'
        extra={}
        if profile=='BUS4':
            candidate,changes,extra=bus_layout.make(source,destination,title,4)
            extra.pop('views',None)
        else:
            candidate,changes=lettering.make(source,destination,title)
        new=quality.assess(candidate)
        readback=c.audit(candidate,pins)
        c.check(all(counts[k]==readback[k] for k in ('parts','pins','nets','channels','pours')),'COUNTS')
        c.check(not new['issues'] and new['decision']=='GEOMETRY_OK' and new['score']>old['score'],'GEOMETRY')
        c.check(c.docs(source)==original,'ORIGINAL')
        reports[profile]=dict(before=old,after=new,original=source.name,sourceSha256=c.bridge.sha(source),
                        file=candidate.name,changes=changes,layout=extra,pinMap=pins,counts=readback,
                        nativeDRC='NOT_RUN',release=False)
        print(profile,old['score'],new['score'],len(pins),flush=True)
        (destination/(profile+'.json')).write_bytes(json.dumps(reports[profile],indent=2).encode())
    return reports


if __name__=='__main__':
    sys.addaudithook(no_external)
    review(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
