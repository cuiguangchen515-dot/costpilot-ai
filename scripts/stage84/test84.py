from audit84 import *
import shutil
def tests(root):
    rejected=0
    for name in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/name;shutil.copytree(root/'proof'/name,p)
            checkcase(p)
            def test(file,mutate):
                nonlocal rejected
                src=file.read_text();alt=mutate(src);check(alt!=src,'EMPTY_MUTATION')
                file.write_text(alt)
                try:checkcase(p)
                except ValueError:rejected+=1
                else:raise AssertionError('FALSE_ACCEPT '+str(file))
                finally:file.write_text(src)
            test(p/'routes.json',lambda s:json.dumps({**json.loads(s),'layers':1}))
            test(p/'nets.xml',lambda s:s.replace('<node ref="','<node ref="BAD',1))
            test(p/'cam/review.drl',lambda s:s.replace('C0.520','C0.300'))
            test(p/'cam/review-F_Cu.gbr',lambda s:s.replace('%TO.N,','%TO.N,WRONG',1))
            test(p/'drc.json',lambda s:json.dumps({**json.loads(s),'unconnected_items':[1]}))
            if name[-1]!='2':
                test(p/'cam/review-In1_Cu.gbr',lambda s:s.replace('/GND','/WRONG'))
                if name.endswith('6'):test(p/'cam/review-In2_Cu.gbr',lambda s:s.replace('%TO.N,','%TO.N,ERR'))
        print(name,'blocked')
    check(rejected==44,'REJECT_COUNT')
    print('44/44 mutations rejected')
if __name__=='__main__':tests(Path(sys.argv[1]))
