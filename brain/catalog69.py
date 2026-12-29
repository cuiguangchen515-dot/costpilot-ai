"""CP63/66 part bindings and cached LCSC USD observations. Not factory origin."""
BRANDS={
    'WCH':('沁恒','MAINLAND','https://www.wch.cn/about_us.html'),
    'DEALON':('德艺隆','MAINLAND','https://www.ickey.cn/brand/36995.html'),
    'FH':('风华高科','MAINLAND','https://www.fhcomp.com/zh-cn/gsjs/'),
    'UNI-ROYAL':('厚声','TAIWAN','https://www.szlcsc.com/info/12343.html'),
    'KENTO':('匡通','MAINLAND','https://www.kento-china.com/about'),
    'FOJAN':('富捷','MAINLAND','https://www.fojan.cn/AboutStd.html'),
    'HRE':('芯声','MAINLAND','https://www.ameya360.com/mfrdetail/hre'),
}
# code -> MPN, brand, kind, package, electrical attributes
PARTS={
 'C5346354':('CH32V003J4M6','WCH','MCU','SOP-8',{}),
 'C5160785':('DZ254S-11-02-48','DEALON','HEADER','SMD 2.54 mm',{}),
 'C2286':('KT-0603R','KENTO','LED','0603',{}),
}
for code,model,brand,ohms in [
 ('C23162','0603WAF4701T5E','UNI-ROYAL',4700),
 ('C115325','RS-03K1001FT','FH',1000),
 ('C2907034','FRC0603F4701TS','FOJAN',4700),
 ('C116693','RS-03K4701FT','FH',4700)]:
    PARTS[code]=(model,brand,'R','0603',dict(ohms=ohms,pct=1,mW=100,V=75,ppm=100,
                                              film='thick',low=-55,high=155))
for code,model,brand,nf in [
 ('C2846678','0603B104K160NT','FH',100),
 ('C93816','0603B105K160NT','FH',1000),
 ('C6119883','CGA0603X7R104K160JT','HRE',100)]:
    PARTS[code]=(model,brand,'C','0603',dict(nF=nf,pct=10,dielectric='X7R',V=16))

# Non-promotional price when both prices appear. Unit = USD 0.0001.
# (stock, MOQ = order multiple, observed cache age, breakpoints, prices)
OBS={
 'C5346354':(17560,5,'约 1 周',[5,50,150,500,2500,4000],[2702,2142,1902,1603,1470,1390]),
 'C5160785':(22280,20,'约 3 周',[20,200,600,2500,10000,20000],[263,206,174,149,132,123]),
 'C2286':(6190900,100,'当日抓取',[100,1000,4000,8000,48000,100000],[77,59,46,40,38,36]),
 'C23162':(10932800,100,'约 1 周',[100,1000,5000,10000],[16,13,11,9]),
 'C115325':(1861400,100,'约 3 周',[100,1000,5000,10000,50000],[17,13,11,10,9]),
 'C2846678':(54250,50,'约 2 个月',[50,500,1500,4000,24000,48000],[157,126,109,88,80,75]),
 'C93816':(637150,50,'约 1 个月',[50,500,1500,4000,24000,48000],[117,94,81,64,57,54]),
 'C2907034':(4416200,100,'约 2 个月',[100,1000,5000,10000,50000],[22,18,17,14,13]),
 'C116693':(2705900,100,'约 1 个月',[100,1000,5000,10000,50000],[36,28,23,21,19]),
 'C6119883':(37300,100,'约 3 个月',[100,1000,4000,8000,48000,100000],[74,58,49,44,39,37]),
}
MOQS={'C2846678':'https://www.lcsc.com/it/product-detail/C2846678.html',
      'C2907034':'https://www.lcsc.com/pl/product-detail/C2907034.html'}


def part(code):
    model,brand,kind,package,spec=PARTS[code]
    label,region,source=BRANDS[brand]
    return dict(model=model,brand=brand,label=label,region=region,brandSource=source,
                factory=None,kind=kind,package=package,spec=spec,
                specURL=f'https://www.lcsc.com/product-detail/{code}.html')


def public_prices():
    prices={}
    for code,(stock,step,age,breaks,units) in OBS.items():
        url=f'https://www.lcsc.com/product-image/{code}.html'
        if code=='C6119883':url='https://www.lcsc.com/de/product-detail/C6119883.html'
        prices[code]=dict(stockSnapshot=stock,moq=step,multiple=step,cacheAge=age,
                          tiers=list(zip(breaks,units,strict=True)),url=url,moqURL=MOQS.get(code,url))
    return prices
