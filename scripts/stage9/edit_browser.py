"""Offline S9.5 browser acceptance. Save every tested revision, including undo bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]


def need(value,why):
    if not value:
        raise ValueError(why)


def run(page,out,url):
    page.set_default_timeout(15000)
    errors=[]
    page.on('pageerror',lambda exc:errors.append(type(exc).__name__))
    def button(name):
        return page.get_by_role('button',name=name,exact=True)
    def download(label,path):
        with page.expect_download() as pending:
            button(label).click()
        pending.value.save_as(path)
    def capture(tag,depth):
        f=out/(tag+'.json')
        download('导出记录',f)
        r=json.loads(f.read_bytes())
        active=r['edit']
        need(len(active['history'])==depth and 'session' not in f.read_text('utf8'),'depth')
        label='下载修改工程 .epro2' if depth else '下载评审工程 .epro2'
        path=out/(tag+'.epro2')
        download(label,path)
        need(hashlib.sha256(path.read_bytes()).hexdigest()==active['sha256'],'file')
        need(page.evaluate('document.documentElement.scrollWidth <= innerWidth'),'overflow')
        if depth:
            if name=='RC':
                quote=r['quote']
                need(quote['editQuote']['sha256']==active['sha256'],'reprice binding')
                need(quote['rows'][1]['deltaCNY']==('0.75' if depth==1 else '0.30'),'reprice amount')
                need(quote['demo'] and not quote['comparison']['optimizationEligible'],'no ranking')
                page.get_by_label('改件核价').screenshot(path=out/(tag+'-quote.png'))
            else:
                need('quote' not in r,'no stale prices')
        print(tag,active['file'],active['sha256'][:12],flush=True)
        return path.read_bytes()
    def preview(text):
        page.get_by_label('修改指令').fill(text)
        button('预览影响').click()
    def apply(text):
        preview(text)
        button('确认应用修改').click()
        page.get_by_text('已应用 ·',exact=False).wait_for()
    def undo():
        button('撤销上一步').click()
        page.get_by_text('已撤销 ·',exact=False).wait_for()
        page.wait_for_function("!document.querySelector('.cp-top .cp-outline').disabled")
    cases=json.loads((ROOT/'brain/demands.json').read_bytes())
    for name,idx,width in [('RC',1,1366),('LED',2,390)]:
        page.set_viewport_size(dict(width=width,height=844))
        page.goto(url)
        page.get_by_text('你想设计什么电路？',exact=True).wait_for()
        need(page.get_by_label('运行模式').input_value()=='mock','provider')
        page.get_by_label('设计需求').fill(cases[idx]['text'])
        button('发送').click()
        page.get_by_text('VALID',exact=True).wait_for()
        if idx==1:
            page.get_by_label('套数',exact=True).fill('3')
            page.get_by_label('使用模拟单价演示',exact=False).check()
            button('查看三档').click()
            page.get_by_text('ESTIMATED',exact=False).wait_for()
        button('确认参数并生成工程').click()
        button('查看工程与修改参数').click()
        page.get_by_label('修改指令').wait_for()
        base=capture(name+'0',0)
        preview('R1 改为 68')
        page.get_by_text('NEEDS_INPUT',exact=False).wait_for()
        preview('删除 R1')
        page.get_by_text('UNSUPPORTED',exact=False).wait_for()
        need(button('确认应用修改').count()==0,'unsupported')
        cmd='把 R1 改为 68 kΩ' if idx==1 else 'R1 换成 RC0603FR-0710KP'
        apply(cmd)
        first=capture(name+'1',1)
        if idx==1:
            apply('把 C1 改为 10 nF')
            capture('RC2',2)
        page.locator('.cp-edit').screenshot(path=out/(name+'.png'))
        if idx==1:
            undo()
            need(capture('RC3',1)==first,'undo1')
        undo()
        need(capture(name+('4' if idx==1 else '2'),0)==base,'undo0')
        need(button('撤销上一步').is_disabled(),'empty stack')
    need(not errors,'browser errors')
    print('EDIT_UI_MATCH 2 boards, 3 edits, 3 undos, 4 negative inputs release=false')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--url',default='http://127.0.0.1:8765/')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROME_PATH'))
        run(browser.new_page(),args.out,args.url)
        browser.close()
