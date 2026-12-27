"""Read-only verification and screenshots of the actual public GitHub profile."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, re, sys
from urllib.request import Request, urlopen
from PIL import Image
from playwright.sync_api import sync_playwright

out=Path('qa-live');out.mkdir(exist_ok=True)

def canonical_src(src):
    """Decode GitHub's camo proxy URL back to the original asset URL."""
    match=re.fullmatch(r'https://camo\.githubusercontent\.com/[0-9a-f]+/([0-9a-f]+)',src)
    return bytes.fromhex(match.group(1)).decode('utf-8','replace') if match else src

VIEWS=[('light',1440,False),('dark',1440,False),('light',390,False),('dark',390,False),('light',320,False),('dark',390,True)]
readme=Path('README.md').read_text()
if 'output/v5/' not in readme:
    (out/'report.json').write_text(json.dumps({'status':'assets_ready_waiting_for_readme_release'}))
    sys.exit(0)
required_headings=re.findall(r'^## (.+)$',readme,re.M)
if not required_headings:
    (out/'report.json').write_text(json.dumps({'status':'failed','error':'README has no level-2 headings'}))
    sys.exit(1)
report={'source':'https://github.com/lora-sys','checked_at':datetime.now(timezone.utc).isoformat(),'commit':os.environ.get('GITHUB_SHA'),'views':[],'errors':[],'links':[]}
with sync_playwright() as p:
    browser=p.chromium.launch()
    for theme,width,reduce in VIEWS:
        label=f'{theme}-{width}'+('-static' if reduce else '')
        page=browser.new_page(viewport={'width':width,'height':1000},color_scheme=theme,reduced_motion='reduce' if reduce else 'no-preference')
        try:
            for attempt in range(6):
                response=page.goto('https://github.com/lora-sys?profile-release=v5&attempt='+str(attempt),wait_until='domcontentloaded',timeout=45000)
                page.wait_for_timeout(2000)
                if page.locator('article.markdown-body h2',has_text='项目').count():break
                page.wait_for_timeout(4000)
            assert page.locator('article.markdown-body h2',has_text='项目').count(),'GitHub is still serving the previous profile layout'
            assert response and response.status==200,'GitHub did not return HTTP 200'
            page.evaluate('(theme)=>{document.documentElement.dataset.colorMode=theme;document.documentElement.dataset.lightTheme="light";document.documentElement.dataset.darkTheme="dark"}',theme)
            article=page.locator('article.markdown-body').first
            assert article.count(),'No rendered profile README'
            imgs=article.locator('img')
            for i in range(imgs.count()):
                imgs.nth(i).scroll_into_view_if_needed(timeout=10000)
                page.wait_for_timeout(70)
            page.wait_for_function('''()=>[...document.querySelectorAll('article.markdown-body img')].every(i=>i.complete&&i.naturalWidth>0)''',timeout=45000)
            page.evaluate('window.scrollTo(0,0)')
            page.wait_for_timeout(2400)
            data=article.evaluate('''el=>({width:el.clientWidth,scrollWidth:el.scrollWidth,images:[...el.querySelectorAll('img')].map(i=>({alt:i.alt,src:i.currentSrc,width:i.getBoundingClientRect().width,height:i.getBoundingClientRect().height,x:i.getBoundingClientRect().x,y:i.getBoundingClientRect().y})),links:[...el.querySelectorAll('a[href]')].map(a=>a.href)})''')
            for image in data['images']:
                image['src']=canonical_src(image['src'])
            assert data['scrollWidth']<=data['width']+1,'README horizontal overflow'
            assert data['images'],'README rendered no images'
            heroes=[i for i in data['images'] if '/assets/readme/hero-' in i['src']]
            assert len(heroes)==1,'Expected one signature hero'
            assert 'Lora' in heroes[0]['alt'],'Signature hero alt missing'
            assert ('hero-mobile-' in heroes[0]['src'])==(width<=680),'Wrong hero variant: '+heroes[0]['src']
            for name in ('overview','languages','snake'):
                assert any('/'+name+'-' in i['src'] for i in data['images']),name+' card missing'
            assert all('/typing-' not in i['src'] for i in data['images']),'Typing banner is no longer part of the layout'
            headings=page.locator('article.markdown-body h1, article.markdown-body h2').all_text_contents()
            for heading in required_headings:
                assert heading.strip() in [h.strip() for h in headings],'Missing heading: '+heading
            text=page.locator('article.markdown-body').inner_text()
            for word in ('数据和贡献','写 AI Agent','Glassbox','nano-vLLM','Agent 中途改需求'):
                assert word in text,'Reader-facing text missing: '+word
            assert '。。' not in text,'Placeholder punctuation leaked into the rendered page'
            for image in data['images']:
                if '/v5/' in image['src'] or '/assets/readme/hero-' in image['src']:
                    match=re.search(r'-(dark|light)[.-]', image['src'])
                    assert match and match.group(1)==theme,'Wrong theme: '+image['src']
                    if reduce and '/snake-' in image['src']:
                        assert '-static.svg' in image['src'],'Reduced motion fallback missing'
            cards=[i for i in data['images'] if any('/'+n+'-' in i['src'] for n in ('overview','languages'))]
            assert len(cards)==2,'Expected overview and language cards'
            if width>=1200:
                assert abs(cards[0]['y']-cards[1]['y'])<3,'Statistics cards are not side by side'
            else:
                assert abs(cards[0]['x']-cards[1]['x'])<3,'Statistics cards are not stacked on narrow screens'
            box=article.bounding_box()
            full_path=out/f'github-{label}.png'
            page.screenshot(path=str(full_path),full_page=True,timeout=30000)
            # Crop the actual full-page screenshot instead of scrolling a tall
            # locator into view, which can put GitHub's sticky tabs in the middle.
            with Image.open(full_path) as image:
                x,y=round(box['x']),round(box['y'])
                image.crop((x,y,x+round(box['width']),y+round(box['height']))).save(out/f'readme-{label}.png')
            if theme=='light' and width==1440:
                (out/'profile.html').write_text(page.content(),encoding='utf-8')
                report['headings']=headings
                for name,pause in [('snake',1900)]:
                    element=article.locator('img[data-canonical-src*="'+name+'-"], img[src*="'+name+'-"]').first
                    first=element.screenshot(path=str(out/(name+'-a.png')))
                    page.wait_for_timeout(pause)
                    second=element.screenshot(path=str(out/(name+'-b.png')))
                    report[name+'_frames_differ']=hashlib.sha256(first).digest()!=hashlib.sha256(second).digest()
                    assert report[name+'_frames_differ'],name+' does not animate in the real page'
                report['native_pins']=page.locator('.pinned-item-list-item-content .repo').all_text_contents()
            if reduce:
                for name in ('snake',):
                    element=article.locator('img[data-canonical-src*="'+name+'-"], img[src*="'+name+'-"]').first
                    first=element.screenshot()
                    page.wait_for_timeout(1200)
                    second=element.screenshot()
                    assert hashlib.sha256(first).digest()==hashlib.sha256(second).digest(),name+' is not static'
            report['views'].append({'label':label,'status':'passed',**data})
        except Exception as exc:
            report['errors'].append({'label':label,'error':str(exc)})
            try:
                page.screenshot(path=str(out/f'failure-{label}.png'),full_page=True,timeout=20000)
                (out/f'failure-{label}.html').write_text(page.content())
            except Exception:pass
        finally:page.close()
    browser.close()

urls=sorted(set(re.findall(r'https://(?:lora-sys\.github\.io|github\.com)/[^\s<>"\)]+', readme)))
for url in urls:
    try:
        with urlopen(Request(url,headers={'User-Agent':'lora-profile-review'}),timeout=25) as response:
            body=response.read(2_000_000).decode('utf-8','replace')
            title=re.search(r'<title>(.*?)</title>',body,re.S)
            report['links'].append({'url':url,'status':response.status,'title':title.group(1) if title else ''})
    except Exception as exc:
        report['links'].append({'url':url,'error':str(exc)})
        report['errors'].append({'url':url,'error':str(exc)})
report['passed']=not report['errors'] and len(report['views'])==len(VIEWS)
(out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':report['passed'],'views':len(report['views']),'errors':report['errors'],'links':report['links']},ensure_ascii=False))
if not report['passed']:sys.exit(1)
