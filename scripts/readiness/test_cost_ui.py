"""Run against the local built frontend, without any EDA client."""
from playwright.sync_api import sync_playwright
import os,json
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv('CHROME_PATH'))
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:4198/cost')
    page.get_by_text('填入示例价',exact=True).click(timeout=7000)
    for width in (1280,390):
        page.set_viewport_size(dict(width=width,height=860))
        for b in page.locator('.s8 nav button').all():
            b.click()
            txt=page.locator('.s8').inner_text()
            assert '方案差异' in txt and '禁止据此下单' in txt and '选用推荐' not in txt
            assert page.locator('.s8-card').count()==3
            assert page.locator('.s8-card[aria-pressed=true]').count()==1
        page.get_by_role('button',name='LDO 稳压').click()
        for label in ('决策 JSON','物料估算 CSV'):
            with page.expect_download(timeout=5000) as info:
                page.get_by_role('button',name=label).click()
            text=info.value.path().read_text(encoding='utf-8-sig')
            assert '禁止据此下单' in text and '方案差异' in text
            if label.endswith('JSON'):
                r=json.loads(text)
                assert r['recommendation'] is None and not r['comparison']['allowPurchase']
                assert r['priceSource']=='DEMO_OR_MIXED' and r['priceAsOf']=='UNKNOWN'
            else:
                assert '示例或混合价' in text and '时效未核验' in text
        print(width,'6 families, JSON and CSV OK')
    assert not errors,errors
    browser.close()
