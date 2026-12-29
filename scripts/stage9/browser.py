"""Offline UI acceptance. Requires Playwright with Chromium. Never clicks DeepSeek."""
import argparse, hashlib, json, os, zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright

def need(ok,label):
    if not ok:raise RuntimeError(label)

def run(p,url,folder):
    home=Path(__file__).resolve().parents[2]
    cases=json.loads((home/'brain/demands.json').read_bytes())
    marks=[]
    p.set_default_timeout(10000)
    p.on('pageerror',lambda exc:marks.append(type(exc).__name__))
    p.goto(url)
    def button(name):return p.get_by_role('button',name=name,exact=True)
    def send(text,status):
        p.get_by_label('设计需求').fill(text)
        button('发送').click()
        p.locator('.cp-turn code').filter(has_text=status).last.wait_for()
    def reset():
        button('新对话').click()
        p.get_by_text('你想设计什么电路？',exact=True).wait_for()
        need(p.get_by_label('运行模式').input_value()=='mock','mode')
    def download(name,f):
        with p.expect_download() as dl:button(name).click()
        dl.value.save_as(f)
    def board_report(tag,status):
        data=folder/(tag+'.json')
        download('导出记录',data)
        r=json.loads(data.read_bytes())
        need(r['mode']=='mock' and r['release'] is False and r['nativeDRC']=='NOT_RUN','boundary')
        need(r['turns'][-1]['status']==status and 'session' not in data.read_text('utf-8'),'turn')
        if 'project' in r:
            need(status=='VALID' and 'archive' not in r['project'],'project')
            f=folder/r['project']['file']
            download('下载评审工程 .epro2',f)
            need(hashlib.sha256(f.read_bytes()).hexdigest()==r['project']['sha256'],'archive hash')
            with zipfile.ZipFile(f) as z:need(z.testzip() is None,'crc')
            need(r['project']['trace']==[dict(tool='validate',status='VALID'),dict(tool='generate',status='GENERATED')],'order')
        return r
    def fit():
        need(p.locator('.cp-board').count()==1 and p.locator('.cp-grade').count()<=1,'stale board')
        need(p.evaluate('document.documentElement.scrollWidth<=innerWidth'),'overflow')
    def make():
        button('确认参数并生成工程').click()
        button('下载评审工程 .epro2').wait_for()
    p.get_by_text('你想设计什么电路？',exact=True).wait_for()
    button('能力清单').click()
    need(p.locator('.cp-tags button').count()==9,'families')
    button('关闭 ×').click()
    for idx,t in enumerate(cases):
        if idx:reset()
        state='VALID' if t['status']=='GENERATED' else t['status']
        send(t['text'],state)
        if state=='VALID':make()
        else:need(button('确认参数并生成工程').is_disabled(),'block')
        r=board_report(t['case'],state)
        need(('project' in r)==(state=='VALID'),'file presence')
        if state=='VALID':need(r['project']['parameters']==t['parameters'],'params')
        if state=='NEEDS_INPUT':need(sorted(r['turns'][0]['missing'])==sorted(t['missing']),'missing')
        if t['case'] in ('02','03','04','05'):
            tag={'02':'RC','03':'LED','04':'BUS4','05':'NODE6'}[t['case']]
            proof=folder.parent/'quality'
            proof.mkdir(exist_ok=True)
            panel=p.locator('.cp-grade')
            panel.wait_for()
            if tag!='RC':
                button('预览文字修正副本').click()
                button('下载文字修正副本').wait_for(timeout=30000)
                download('下载文字修正副本',proof/(tag+'.epro2'))
            download('导出评分记录',proof/(tag+'.json'))
            score=json.loads((proof/(tag+'.json')).read_bytes())
            need(score['original']==r['project']['quality'],'score')
            if tag!='RC':
                after=score['candidate']
                need(after['source']==score['original']['sha256'],'candidate source')
                need(after['quality']['decision']==('BLOCKED' if tag=='BUS4' else 'GEOMETRY_OK'),'threshold')
                need(hashlib.sha256((proof/(tag+'.epro2')).read_bytes()).hexdigest()==after['sha256'],'candidate')
            for device in (1366,390):
                p.set_viewport_size(dict(width=device,height=844))
                fit()
                panel.screenshot(path=proof/(tag+'-'+str(device)+'.png'))
            p.set_viewport_size(dict(width=1366,height=844))
            print(tag,'QUALITY_UI_MATCH',flush=True)
        fit()
        print(t['case'],state,flush=True)
    for width in (1366,390):
        reset()
        p.set_viewport_size(dict(width=width,height=844))
        fit()
        p.get_by_text('LDO 稳压板',exact=True).click()
        button('发送').click()
        p.get_by_text('NEEDS_INPUT',exact=True).wait_for()
        send('30mA','VALID')
        p.get_by_label('套数',exact=True).fill('3')
        button('查看三档').click()
        p.get_by_text('QUOTE_INCOMPLETE',exact=False).wait_for()
        need(p.locator('.cp-quote details').count()==3,'rows')
        board_report('missing-'+str(width),'VALID')
        p.get_by_label('使用模拟单价演示',exact=False).check()
        button('查看三档').click()
        p.get_by_text('ESTIMATED',exact=False).wait_for()
        make()
        p.get_by_label('高亮网络').select_option('VOUT')
        need(p.locator('.cp-diagram line[opacity="0.12"]').count()>0,'highlight')
        fit()
        r=board_report('LDO-'+str(width),'VALID')
        need(r['quote']['demo'] and not r['quote']['comparison']['optimizationEligible'],'demo')
        need(r['project']['evidence']['mA'][0]['turn']==2,'source')
        p.screenshot(path=folder/(str(width)+'.png'),full_page=True)
        send('电流改为80mA','UNSUPPORTED')
        need(button('下载评审工程 .epro2').count()==0 and button('确认参数并生成工程').is_disabled(),'invalidate')
        print(width,'follow-up, quotes, download, highlight, invalidate OK',flush=True)
    for layers in (4,6):
        reset()
        root=folder.parent/'layout'
        root.mkdir(exist_ok=True)
        tag='BUS'+str(layers)
        send(cases[3]['text'].replace('四层','六层' if layers==6 else '四层'),'VALID')
        make()
        download('导出记录',root/(tag+'.json'))
        source=json.loads((root/(tag+'.json')).read_bytes())['project']
        need(source['parameters']['layers']==layers,'BUS_LAYERS')
        download('下载评审工程 .epro2',root/source['file'])
        button('预览文字修正副本').click()
        button('下载文字修正副本').wait_for()
        need('低于门槛' in p.locator('.cp-revision').inner_text(),'low grade')
        button('预览布局优化副本').click()
        button('下载布局优化副本').wait_for(timeout=30000)
        button('查看原版').click()
        button('查看副本').click()
        download('导出评分记录',root/(tag+'-score.json'))
        report=json.loads((root/(tag+'-score.json')).read_bytes())
        plan=report['candidate']
        need(plan['source']==source['sha256'] and plan['quality']['gate']=='PENDING_NATIVE_DRC'
             and plan['layout']['profile']==tag and plan['nativeDRC']=='NOT_RUN','layout')
        download('下载布局优化副本',root/plan['file'])
        need(hashlib.sha256((root/plan['file']).read_bytes()).hexdigest()==plan['sha256'],'layout bytes')
        with p.expect_download() as dl:button('下载评审工程 .epro2').click()
        need(dl.value.path().read_bytes()==(root/source['file']).read_bytes(),'original changed')
        for width in (1366,390):
            p.set_viewport_size(dict(width=width,height=844))
            fit()
            p.locator('.cp-grade').screenshot(path=root/(tag+'-'+str(width)+'.png'))
        print(tag,'LAYOUT_UI_MATCH',flush=True)
    need(not marks,'browser error')
    print('OFFLINE_UI_MATCH 10+2 release=false')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--url',default='http://127.0.0.1:8765/')
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.getenv('CHROME_PATH'))
        run(b.new_page(viewport=dict(width=1366,height=850)),a.url,a.out)
        b.close()
