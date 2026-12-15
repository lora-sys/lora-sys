from __future__ import annotations
import base64, hashlib, html, json, math, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'dist/v5';OUT.mkdir(parents=True,exist_ok=True)
QA=ROOT/'qa';QA.mkdir(exist_ok=True)
RAW='https://raw.githubusercontent.com/lora-sys/lora-sys/output/'
PALETTES={
 'light':dict(page='FFFFFF',bg='F1E9DA',fg='191510',muted='5F574C',line='D8CDBB',accent='A94322',gold='C5522F'),
 'dark':dict(page='0D1117',bg='1D1915',fg='F4ECDD',muted='B7AA98',line='3B332A',accent='DE6A42',gold='E07A52'),
}
HEROES={
 'hero-desktop-light.webp':'1fc63f8db2938e2258419da11bfdd445d94176a84f2a4f4705f37d479e423c06',
 'hero-desktop-dark.webp':'0477803116b63dbbcada66f662a63a70196d78abdb93342181b1f6726c5945b4',
 'hero-mobile-light.webp':'b2dcacf67c0b1efc0367190d23c641031c4a9acf1d2af71b1323080d7615d13b',
 'hero-mobile-dark.webp':'dd40892988c621b0d6364aff53b964a4a25fc5be1aff1eba7e886b1d057e012f',
}
SIZES={'desktop':(1440,880,400,195),'mobile':(390,342,326,156),'small':(320,272,260,123)}
records={};captured_at=datetime.now(timezone.utc).isoformat()

def download(url:str)->bytes:
 """Fetch a statistics response with bounded retries."""
 for attempt in range(3):
  try:
   request=Request(url,headers={'User-Agent':'lora-profile/5','Accept':'image/svg+xml,image/*,*/*'})
   with urlopen(request,timeout=40) as response:
    data=response.read(12_000_001)
    if len(data)>12_000_000:raise ValueError('Asset too large')
    return data
  except Exception:
   if attempt==2:
    raise
   time.sleep(2+attempt*3)
 raise RuntimeError('Unreachable')

def validate_svg(data:bytes,kind:str)->str:
 root=ET.fromstring(data)
 if root.tag.rsplit('}',1)[-1]!='svg':raise ValueError(kind+' is not SVG')
 words=' '.join(root.itertext())
 if re.search(r'something went wrong|could not fetch|bad credentials|rate limit|not found|application error|upstream error|access denied|too many requests',words,re.I):
  raise ValueError(kind+' returned an error image: '+words[:350])
 if kind=='overview' and not re.search(r'rank',data.decode(),re.I):raise ValueError('Overview rank missing')
 if kind=='languages' and not re.search(r'%|language',words,re.I):raise ValueError('Language data missing')
 return words

def endpoint(kind:str,theme:str)->str:
 p=PALETTES[theme]
 q=dict(username='lora-sys',bg_color=p['bg'],title_color=p['accent'],text_color=p['fg'],icon_color=p['accent'],hide_border='true',hide_title='true',disable_animations='true',locale='cn',card_width='410')
 if kind=='overview':
  q.update(show_icons='true',hide_rank='false',rank_icon='default',ring_color=p['gold'],card_width='520',line_height='31')
  return 'https://github-readme-stats-fast.vercel.app/api?'+urlencode(q)
 if kind=='languages':
  q.update(layout='compact',langs_count='6')
  return 'https://github-readme-stats-fast.vercel.app/api/top-langs/?'+urlencode(q)

def stats_asset(kind:str,theme:str)->bytes:
 url=endpoint(kind,theme);key=kind+'-'+theme
 try:
  data=download(url);words=validate_svg(data,kind)
  record=dict(url=url,fetched_at=captured_at,sha256=hashlib.sha256(data).hexdigest(),text=words[:4000],status='fresh')
 except Exception as exc:
  old=ROOT/'previous/v5/data'/(key+'.svg')
  if not old.is_file():raise RuntimeError('First publication requires valid '+key+': '+str(exc)) from exc
  data=old.read_bytes();validate_svg(data,kind)
  prior=json.loads((ROOT/'previous/v5/sources.json').read_text())['statistics'][key]
  if prior.get('url')!=url:raise RuntimeError('Previous '+key+' uses a different palette; fresh source required: '+str(exc)) from exc
  record={**prior,'status':'retained_previous','refresh_error':str(exc)[:300]}
 (OUT/'data').mkdir(exist_ok=True)
 (OUT/'data'/(key+'.svg')).write_bytes(data);records[key]=record
 return data

def uri(data:bytes,mime='image/svg+xml')->str:
 return 'data:'+mime+';base64,'+base64.b64encode(data).decode()

def save_svg(name:str,markup:str):
 ET.fromstring(markup)
 if '<script' in markup or '<foreignObject' in markup:raise ValueError('Unsupported SVG '+name)
 (OUT/(name+'.svg')).write_text(markup,encoding='utf-8')

CARD_TITLES={'overview':('GitHub 总览','M12 21V5M3 3c4-1 7 0 9 2 2-2 5-3 9-2v16c-4-1-7 0-9 2-2-2-5-3-9-2Z'),'languages':('仓库语言分布','m8 5-6 7 6 7m8-14 6 7-6 7M14 3l-4 18')}
CARD_LAYOUT={
 'desktop':dict(padx=22,pady=18,title=17,title_gap=20,row=13.5,pitch=26,ring_r=30,ring_stroke=6,ring_header=False,icon=15,bar_h=10,bar_gap=16,legend=13.5,legend_pitch=24,cols=2),
 'mobile':dict(padx=18,pady=16,title=16,title_gap=16,row=12.5,pitch=23,ring_r=19,ring_stroke=5,ring_header=True,icon=14,bar_h=9,bar_gap=14,legend=12,legend_pitch=21,cols=2),
 'small':dict(padx=14,pady=14,title=15,title_gap=14,row=11.5,pitch=21,ring_r=16,ring_stroke=4.5,ring_header=True,icon=13,bar_h=8,bar_gap=12,legend=10.5,legend_pitch=19,cols=2),
}

def parse_overview(data:bytes):
 root=ET.fromstring(data);rows=[];rank='';fraction=0.8
 for node in root.iter():
  if 'stagger' not in node.get('class','').split():continue
  label=value=None;icon=None
  for child in node.iter():
   tag=child.tag.rsplit('}',1)[-1]
   if tag=='path' and icon is None:icon=child.get('d')
   if tag=='text':
    text=(child.text or '').strip();tid=child.get('data-testid')
    if tid in ('stars','commits','prs','issues','contribs'):value=text
    elif text:label=text
  if label and value is not None:rows.append((label,value,icon))
 for node in root.iter():
  if node.tag.rsplit('}',1)[-1]=='text' and node.get('data-testid')=='level-rank-icon':rank=(node.text or '').strip()
 style=''.join(''.join(style.itertext()) for style in root.iter() if style.tag.rsplit('}',1)[-1]=='style')
 offset=re.search(r'to\s*\{\s*stroke-dashoffset:\s*([\d.]+)',style)
 dash=re.search(r'rank-circle\s*\{[^}]*stroke-dasharray:\s*([\d.]+)',style)
 if not (rows and rank and offset and dash):raise ValueError('Overview structure changed; missing rows, rank or ring')
 fraction=max(0.05,min(1,1-float(offset.group(1))/float(dash.group(1))))
 return rows,rank,fraction

def parse_languages(data:bytes):
 root=ET.fromstring(data);items=[];segments=[]
 for node in root.iter():
  if 'stagger' in node.get('class','').split():
   circle=next((c for c in node.iter() if c.tag.rsplit('}',1)[-1]=='circle'),None)
   text=next((c for c in node.iter() if c.tag.rsplit('}',1)[-1]=='text' and 'lang-name' in c.get('class','').split()),None)
   if circle is not None and text is not None:items.append((circle.get('fill','#888'),(text.text or '').strip()))
  if node.tag.rsplit('}',1)[-1]=='rect' and node.get('data-testid')=='lang-progress':
   segments.append((float(node.get('x','0')),float(node.get('width','0')),node.get('fill','#888')))
 if not items or not segments:raise ValueError('Language structure changed; missing names or progress segments')
 total=max(x+w for x,w,_ in segments) or 1
 return items,segments,total

def card_height(mode:str)->float:
 L=CARD_LAYOUT[mode];rows_top=4+L['pady']+L['title']+L['title_gap']
 title_center=4+L['pady']+L['title']-L['title']*0.35
 if L['ring_header']:rows_top=max(rows_top,title_center+L['ring_r']+L['ring_stroke']/2+12)
 return rows_top+(5-1)*L['pitch']+L['row']*1.45+L['pady']-4

def stats_svg(kind:str,theme:str,mode:str,data:bytes)->str:
 p=PALETTES[theme];L=CARD_LAYOUT[mode];cw=SIZES[mode][2];H=card_height(mode);W=cw+8;x0=4+L['padx'];x1=4+cw-L['padx']
 title,title_icon=CARD_TITLES[kind]
 title_baseline=4+L['pady']+L['title'];title_center=title_baseline-L['title']*0.35
 body_base=4+L['pady']+L['title']+L['title_gap']
 parts=[f'<rect x="4.5" y="4.5" width="{cw-1}" height="{H-1:.2f}" rx="12" fill="#{p["bg"]}" stroke="#{p["line"]}"/>']
 icon_size=L['title']
 parts.append(f'<svg x="{x0}" y="{title_center-icon_size/2:.2f}" width="{icon_size}" height="{icon_size}" viewBox="0 0 24 24" fill="none" stroke="#{p["accent"]}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="{title_icon}"/></svg>')
 parts.append(f'<text x="{x0+icon_size+9}" y="{title_baseline:.2f}" fill="#{p["fg"]}" font-size="{L["title"]}" font-weight="650">{html.escape(title)}</text>')
 if kind=='overview':
  rows,rank,fraction=parse_overview(data)
  if len(rows)!=5:raise ValueError('Unexpected overview row count: '+str(len(rows)))
  rows_top=body_base
  if L['ring_header']:rows_top=max(rows_top,title_center+L['ring_r']+L['ring_stroke']/2+12)
  line_h=L['row']*1.45;rows_h=(len(rows)-1)*L['pitch']+line_h
  ring_sw=L['ring_stroke'];ring_cx=x1-L['ring_r']-ring_sw/2
  ring_cy=title_center if L['ring_header'] else rows_top+rows_h/2
  text_right=x1 if L['ring_header'] else ring_cx-L['ring_r']-ring_sw/2-12
  for i,(label,value,path) in enumerate(rows):
   row_top=rows_top+i*L['pitch'];baseline=row_top+L['row']*1.05;icon_center=baseline-L['row']*0.34
   if path:parts.append(f'<svg x="{x0}" y="{icon_center-L["icon"]/2:.2f}" width="{L["icon"]}" height="{L["icon"]}" viewBox="0 0 16 16"><path d="{html.escape(path,quote=True)}" fill="#{p["accent"]}"/></svg>')
   parts.append(f'<text x="{x0+L["icon"]+7}" y="{baseline:.2f}" fill="#{p["fg"]}" font-size="{L["row"]}" font-weight="600">{html.escape(label)}</text>')
   parts.append(f'<text x="{text_right:.2f}" y="{baseline:.2f}" text-anchor="end" fill="#{p["fg"]}" font-size="{L["row"]}" font-weight="700">{html.escape(value)}</text>')
  circumference=2*math.pi*L['ring_r'];dash=fraction*circumference
  parts.append(f'<circle cx="{ring_cx:.2f}" cy="{ring_cy:.2f}" r="{L["ring_r"]}" fill="none" stroke="#{p["gold"]}" stroke-width="{ring_sw}" opacity=".2"/>')
  parts.append(f'<circle cx="{ring_cx:.2f}" cy="{ring_cy:.2f}" r="{L["ring_r"]}" fill="none" stroke="#{p["gold"]}" stroke-width="{ring_sw}" stroke-linecap="round" stroke-dasharray="{dash:.2f} {circumference-dash:.2f}" transform="rotate(-90 {ring_cx:.2f} {ring_cy:.2f})" opacity=".85"/>')
  rank_size=round(L['ring_r']*0.68,1)
  parts.append(f'<text x="{ring_cx:.2f}" y="{ring_cy+rank_size*0.36:.2f}" text-anchor="middle" fill="#{p["fg"]}" font-size="{rank_size}" font-weight="800">{html.escape(rank)}</text>')
 else:
  items,segments,total=parse_languages(data)
  cols=L['cols'];rows_n=math.ceil(len(items)/cols);legend_h=(rows_n-1)*L['legend_pitch']+L['legend']*1.4
  content_h=L['bar_h']+L['bar_gap']+legend_h
  body_top=body_base;body_bottom=4+H-L['pady'];content_top=body_top+max(0,(body_bottom-body_top-content_h)/2)
  bar_w=x1-x0;bar_h=L['bar_h'];bar_y=content_top
  parts.append(f'<clipPath id="lang-bar"><rect x="{x0}" y="{bar_y:.2f}" width="{bar_w:.2f}" height="{bar_h}" rx="{bar_h/2}"/></clipPath>')
  parts.append(f'<g clip-path="url(#lang-bar)"><rect x="{x0}" y="{bar_y:.2f}" width="{bar_w:.2f}" height="{bar_h}" fill="#{p["line"]}"/>')
  for seg_x,seg_w,color in segments:
   parts.append(f'<rect x="{x0+seg_x/total*bar_w:.2f}" y="{bar_y:.2f}" width="{seg_w/total*bar_w:.2f}" height="{bar_h}" fill="{html.escape(color,quote=True)}"/>')
  parts.append('</g>')
  legend_top=content_top+bar_h+L['bar_gap'];col_w=bar_w/cols;dot_r=max(2.8,L['legend']*0.32)
  for i,(color,label) in enumerate(items):
   col=i//rows_n;row=i%rows_n
   row_top=legend_top+row*L['legend_pitch'];cx=x0+col*col_w+dot_r;cy=row_top+L['legend']*0.52;baseline=row_top+L['legend']*1.05
   parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{dot_r:.2f}" fill="{html.escape(color,quote=True)}"/>')
   parts.append(f'<text x="{cx+dot_r+7:.2f}" y="{baseline:.2f}" fill="#{p["fg"]}" font-size="{L["legend"]}" font-weight="400">{html.escape(label)}</text>')
 font='system-ui, "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'
 return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H+8:.2f}" viewBox="0 0 {W} {H+8:.2f}" role="img" aria-label="{html.escape(title,quote=True)}" font-family="{html.escape(font,quote=True)}"><title>{html.escape(title)}</title>'+''.join(parts)+'</svg>'

def snake_svg(theme,mode,static=False):
 p=PALETTES[theme];w=SIZES[mode][1]
 data=(ROOT/'dist'/('snake-'+theme+'.svg')).read_bytes()
 if static:data=data.replace(b'</svg>',b'<style>*{animation:none!important;transition:none!important}</style></svg>')
 inner=ET.fromstring(data);iw=float(inner.get('width','1220'));ih=float(inner.get('height','200'))
 margin=20 if mode=='desktop' else 12;draw_w=w-2*margin;dh=ih/iw*draw_w;h=dh+76
 font=html.escape('font-family:system-ui,"Noto Sans CJK SC","Microsoft YaHei",sans-serif',quote=True)
 markup=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h:.2f}" viewBox="0 0 {w} {h:.2f}" role="img"><title>lora-sys 的真实 GitHub 贡献贪吃蛇</title><rect x=".5" y=".5" width="{w-1}" height="{h-1:.2f}" rx="12" fill="#{p["bg"]}" stroke="#{p["line"]}"/><g style="{font}"><text x="{margin}" y="34" fill="#{p["fg"]}" font-size="17" font-weight="650">贡献贪吃蛇</text></g><image x="{margin}" y="56" width="{draw_w}" height="{dh:.2f}" href="{uri(data)}"/></svg>'
 save_svg(f'snake-{theme}-{mode}'+('-static' if static else ''),markup)

CARDS=('overview','languages')

def build():
 art_records={}
 for name,expected in HEROES.items():
  data=(ROOT/'assets/readme'/name).read_bytes()
  actual=hashlib.sha256(data).hexdigest()
  assert actual==expected,f'Approved hero changed: {name}'
  art_records[name]={'source':'assets/readme/'+name,'sha256':actual}
 for theme in PALETTES:
  path=ROOT/'dist'/f'snake-{theme}.svg'
  svg=path.read_text().replace('</svg>','<style>@media(prefers-reduced-motion:reduce){*{animation:none!important}}</style></svg>')
  path.write_text(svg)
  path.with_name(path.stem+'-static.svg').write_text(svg.replace('</svg>','<style>*{animation:none!important}</style></svg>'))
 stats={}
 for theme in PALETTES:
  for kind in CARDS:stats[(theme,kind)]=stats_asset(kind,theme)
 for theme in PALETTES:
  for mode in SIZES:
   for kind in CARDS:save_svg(f'{kind}-{theme}-{mode}',stats_svg(kind,theme,mode,stats[(theme,kind)]))
   for static in (False,True):snake_svg(theme,mode,static)
 metadata=dict(generated_at=captured_at,artwork=art_records,statistics=records)
 (OUT/'sources.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
 for path in OUT.rglob('*.svg'):ET.fromstring(path.read_bytes())
 print('Built',len(list(OUT.glob('*.svg'))),'assets; all SVGs parsed.')

if __name__=='__main__':
 build()
