"""Collect recent SEC filing keyword matches. No API key required."""
import os, re, json, time, html, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from html.parser import HTMLParser
from extract import extract
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'site'/'data.json'
FORMS = ['8-K','6-K','424B5','424B3','424B2','424B4','S-1','F-1','S-3','F-3','10-Q','10-K','20-F','40-F','SC 13D','SC 13G','13D','13G','SCHEDULE 13D','SCHEDULE 13G','S-4','F-4','EFFECT','POS AM','RW','NT 10-K','NT 10-Q','25','DEF 14A']
# Round-robin official company submissions supplements the recent form feeds.
# Explicit watchlist, not a live market-cap ranking.
MAJOR = 'AAPL MSFT NVDA AMZN GOOGL GOOG META TSLA AVGO BRK-B JPM WMT LLY V XOM UNH COST ORCL AMD NFLX PLTR MU INTC TSM ASML ARM COIN MSTR'.split()
WATCH = ['LICN'] + MAJOR
BASE_FEEDS = ['8-K','6-K','424B5','424B3','S-1','F-1','S-3','F-3','10-Q','10-K','20-F','SCHEDULE 13D','SCHEDULE 13G']
ROTATING_FEEDS = [f for f in FORMS if f not in BASE_FEEDS]
SCHEMA = 57
RULES = {
 'ATM': r'\bat[- ]the[- ]market (?:offering|sales|equity|program|issuance)|\bequity distribution agreement\b',
 '증자·공모': r'\bregistered direct offering\b|\bpublic offering of (?:our |its )?(?:common |ordinary )?shares\b|\bsecurities purchase agreement\b|\bprivate placement\b|\bunderwriting agreement\b',
 '주식 병합': r'\breverse (?:stock |share )split\b|\bshare consolidation\b',
 '상장 유지': r'\bminimum bid price requirement\b|\bnotice of delisting\b|\bdeficiency notice\b|\bcontinued listing requirement',
 '보호예수': r'\block[- ]up (?:agreement|period|expiration|restriction)\b|\bexpiration of the lock[- ]up\b',
 '신규 상장': r'\binitial public offering\b',
 '전환·워런트': r'\bconvertible (?:promissory )?(?:notes?|debentures?)\b|\bwarrant exercise price\b|\bpre[- ]funded warrants?\b',
}
RULES.update({'채무 정산·신주 발행': '\\b(?:debt settlement|settlement of (?:outstanding )?(?:debt|indebtedness)|debt[- ]to[- ]equity|shares? in (?:full |partial )?satisfaction of|shares? (?:issued |issuable )?(?:in exchange for|to settle) (?:the |any |outstanding )?(?:debt|indebtedness|amounts? owed)|(?:issuance|issue|issued) of (?:new |class [ab] |ordinary |common )*shares? (?:to |in order to )?(?:settle|repay|satisfy))\\b', '공급계약·수주': '\\b(?:supply agreement|supply contract|purchase order|offtake agreement|contract award|awarded (?:a |the )?contract|entered into (?:a |an )?(?:long[- ]term )?(?:supply|distribution|manufacturing|procurement) agreement|secured (?:a |an )?(?:new |major )?contract|order backlog)\\b', '비트코인·가상화폐': '\\b(?:bitcoin|ethereum|cryptocurrency|crypto[- ]assets?|digital asset treasury|stablecoins?|tokenization|tokenisation|digital currency)\\b', '양자컴퓨터': '\\b(?:quantum comput(?:ing|ers?|ation)|quantum processors?|qubits?|quantum networking|quantum technology)\\b', '우주·위성': '\\b(?:satellite constellation|satellite communications?|spacecraft|space launch|launch vehicle|orbital launch|space exploration|space station|space technology|NASA)\\b', 'AI·반도체': '\\b(?:artificial intelligence|generative AI|AI infrastructure|AI accelerator|GPU clusters?|semiconductors?|advanced packaging|high bandwidth memory|data cent(?:er|re)s?)\\b', '로봇·자동화': '\\b(?:humanoid robots?|robotics|industrial robots?|autonomous vehicles?|robotic automation|autonomous systems?)\\b', '원전·전력·에너지': '\\b(?:small modular reactors?|nuclear power|nuclear reactors?|uranium|power purchase agreement|grid[- ]scale storage|battery energy storage|fusion energy)\\b', '방산·드론': '\\b(?:defense contract|defence contract|unmanned aerial (?:vehicles?|systems?)|military drones?|counter[- ]drone|Department of Defense)\\b', '바이오·FDA': '\\b(?:FDA approval|FDA clearance|FDA granted|clinical trial results|phase [123I]{1,3} (?:clinical )?trial|breakthrough therapy designation|complete response letter|PDUFA|new drug application)\\b', '인수합병·파트너십': '\\b(?:merger agreement|acquisition agreement|business combination agreement|strategic partnership|joint venture agreement|definitive agreement to acquire|tender offer)\\b', '실적·가이던스': '\\b(?:financial results for|reports? (?:first|second|third|fourth|quarterly|annual) (?:quarter |quarterly )?(?:financial )?(?:results|earnings)|raises? (?:full[- ]year |revenue |earnings )?guidance|lowers? (?:full[- ]year |revenue |earnings )?guidance)\\b', '자사주·배당': '\\b(?:share repurchase program|stock repurchase program|declared (?:a |the )?(?:quarterly |cash |special )?dividend|share buyback)\\b', '지분·경영권': '\\b(?:change of control|change in control|beneficial ownership|activist investor)\\b', '상장폐지·거래정지': '\\b(?:trading suspension|trading halt|delisting determination|delisting notice|suspension of trading)\\b', '파산·구조조정': '\\b(?:chapter 11|chapter 7|filed for bankruptcy|restructuring support agreement|liquidation plan)\\b', '희토류·핵심광물': '\\b(?:rare earth elements?|rare earth minerals?|critical minerals?|lithium extraction|graphite mining)\\b'})
RULES.update({
 '지분공시': r'\b(?:schedule\s+13[DG](?:/A)?|beneficial ownership report|percent(?:age)? of class represented by amount|aggregate amount beneficially owned)\b',
 '특별 배당': r'\b(?:special (?:cash |stock )?dividend|extraordinary (?:cash |stock )?dividend|one[- ]time (?:cash |stock )?dividend|special distribution to (?:shareholders|stockholders))\b',
})
# Separate business events from the legacy combined label. These are keyword
# candidates, not determinations that a deal is legally binding or completed.
RULES.pop('인수합병·파트너십', None)
BUSINESS_RULES = {
 '파트너십·협력계약': (
  r'\b(?:entered into|signed|executed|formed|established|announced)\s+(?:(?:a|an|the|new|strategic|commercial|global|exclusive|definitive)\s+){0,6}(?:partnership|collaboration|cooperation|alliance|joint venture)(?:\s+agreement)?\b',
  r'\b(?:strategic|commercial|technology|research|distribution|development) (?:partnership|alliance|collaboration)\b|\b(?:partnership|collaboration|cooperation|co-development|joint development|joint venture|strategic alliance) agreements?\b|\bpartner(?:ed|ing) with\b'),
 '인수·합병': (
  r'\b(?:completed|closed|consummated|finalized)\s+(?:(?:the|its|our|previously announced|proposed)\s+){0,5}(?:acquisition|merger|business combination)\b|\b(?:has |have )?acquired\s+(?:all|substantially all|a controlling interest|a majority stake|100\s*%|the outstanding shares)\b',
  r'\b(?:entered into|signed|executed)\s+(?:(?:a|an|the|definitive|binding|amended|restated|and)\s+){0,7}(?:merger|acquisition|business combination|asset purchase|share purchase|stock purchase) agreement\b|\bdefinitive agreement to (?:acquire|be acquired|merge)\b',
  r'\b(?:agreement and plan of merger|merger agreement|acquisition agreement|business combination agreement|asset purchase agreement|acquisition of (?:the business|all|substantially all|a majority stake|a controlling interest)|(?:proposed|pending|potential|planned) (?:acquisition|merger|business combination)|tender offer)\b|\b(?:agreed|agrees|plans|intends) to acquire\b|\bto be acquired by\b'),
 'MOU·LOI': (
  r'\b(?:memorand(?:um|a) of understanding|letters? of intent|non[- ]binding (?:term sheet|agreement|proposal|offer))\b',
  r'\b(?:signed|entered into|executed)\s+(?:(?:a|an|the|non[- ]binding|binding)\s+){0,4}(?:MOU|LOI)\b'),
}
OWNERSHIP_FORMS={'SC 13D','SC 13G','13D','13G','SCHEDULE 13D','SCHEDULE 13G'}
def ownership(form): return form.removesuffix('/A') in OWNERSHIP_FORMS
NS = {'a':'http://www.w3.org/2005/Atom'}
class Text(HTMLParser):
 def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]; self.skip=0
 def handle_starttag(self,tag,attrs):
  if tag in ('script','style','ix:hidden'): self.skip+=1
 def handle_endtag(self,tag):
  if tag in ('script','style','ix:hidden'): self.skip=max(0,self.skip-1)
 def handle_data(self,data):
  if not self.skip: self.parts.append(data)
def plain(raw):
 p=Text(); p.feed(raw); return re.sub(r'\s+',' ', ' '.join(p.parts)).strip()
def classify(text):
 out=[]
 for label,pattern in RULES.items():
  m=re.search(pattern,text,re.I)
  if m:
   context=text[max(0,m.start()-240):m.end()+420].strip()
   out.append({'category':label,'evidence':context,'facts':extract(label,context)})
 # Prefer specific event language over generic references when selecting evidence.
 for label,patterns in BUSINESS_RULES.items():
  m=next((m for pattern in patterns if (m:=re.search(pattern,text,re.I))),None)
  if m:
   context=text[max(0,m.start()-240):m.end()+420].strip()
   # Keep original evidence; do not invent transaction amount, counterparty or status.
   out.append({'category':label,'evidence':context,'facts':[]})
 return out
class SECBlocked(RuntimeError):
 pass
class FilingTooLarge(ValueError):
 pass
def report_error(label, error, errors):
 msg=f'{label}: {type(error).__name__}: {error}'
 errors.append(msg)
 print(msg, flush=True)
def get(url, maxbytes=8_000_000):
 if urllib.parse.urlparse(url).hostname not in ('www.sec.gov','data.sec.gov'): raise ValueError('Non-SEC URL')
 time.sleep(.75)
 req=urllib.request.Request(url,headers={'User-Agent':os.environ['SEC_USER_AGENT'],'Accept-Encoding':'identity','Accept':'*/*'})
 try:
  with urllib.request.urlopen(req,timeout=10) as r:
   size=r.headers.get('Content-Length','')
   if size.isdigit() and int(size)>maxbytes: raise FilingTooLarge(f'Filing exceeds {maxbytes} byte download limit: {url}')
   raw=r.read(maxbytes+1)
   if len(raw)>maxbytes: raise FilingTooLarge(f'Filing exceeds {maxbytes} byte download limit: {url}')
   return raw.decode('utf-8','replace')
 except urllib.error.HTTPError as e:
  if e.code in (403,429):
   retry=e.headers.get('Retry-After','not specified') if e.headers else 'not specified'
   raise SECBlocked(f'HTTP {e.code}; SEC access restricted; Retry-After={retry}; {url}') from None
  raise RuntimeError(f'HTTP {e.code}: {url}') from None
def feed(form):
 url='https://www.sec.gov/cgi-bin/browse-edgar?'+urllib.parse.urlencode({'action':'getcurrent','type':form,'owner':'include' if ownership(form) else 'exclude','count':100,'output':'atom'})
 root=ET.fromstring(get(url)); out=[]
 for e in root.findall('a:entry',NS):
  title=e.findtext('a:title','',NS); link=e.find('a:link',NS)
  if link is None: continue
  href=link.get('href',''); m=re.search(r'/data/(\d+)/(\d{18})/(\d{10}-\d{2}-\d{6})-index\.html?',href,re.I)
  if not m: continue
  cik,acc,hyph=m.groups(); actual=title.split(' - ',1)[0].strip()
  if actual.removesuffix('/A') not in FORMS: continue
  company=re.sub(r'\s*\(\d+\).*$', '', title.split(' - ',1)[-1]).strip()
  try: date=datetime.fromisoformat(e.findtext('a:updated','',NS).replace('Z','+00:00')).astimezone(timezone.utc).isoformat()
  except (ValueError,TypeError): continue
  row=dict(id=hyph,cik=cik,company=company,form=actual,date=date,url=href,raw=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{hyph}.txt')
  if ownership(actual):
   subject=re.search(r'\((\d{1,10})\)\s*\(Subject\)',title,re.I)
   if subject: row['issuer_cik']=str(int(subject.group(1)))
  out.append(row)
 return out
def text_exhibit(typ):
 return bool(re.match(r'^EX-(?:10|99)(?![0-9])', typ.strip().upper()))

def document_text(raw):
 parts=[]
 for doc in re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>',raw,re.S|re.I):
  typ=re.search(r'<TYPE>\s*([^\r\n<]+)',doc,re.I)
  if not typ or not (text_exhibit(typ.group(1)) or typ.group(1).strip().split('/')[0] in FORMS): continue
  text=re.search(r'<TEXT>(.*)',doc,re.I|re.S)
  if text: parts.append(plain(text.group(1)))
 return ' '.join(parts) if parts else ''
# SEC filing-detail table: select primary document and the same exhibit types
# used by document_text; do not download graphics or XBRL data files.
class FilingIndex(HTMLParser):
 def __init__(self):
  super().__init__(convert_charrefs=True); self.in_row=False; self.cell=None; self.cells=[]; self.links=[]; self.rows=[]
 def handle_starttag(self,tag,attrs):
  if tag=='tr': self.in_row=True; self.cells=[]; self.links=[]; self.cell=None
  elif self.in_row and tag in ('td','th'): self.cell=[]
  elif self.in_row and self.cell is not None and tag=='a':
   self.links.append((len(self.cells),dict(attrs).get('href','')))
 def handle_data(self,data):
  if self.cell is not None: self.cell.append(data)
 def handle_endtag(self,tag):
  if tag in ('td','th') and self.cell is not None:
   self.cells.append(' '.join(''.join(self.cell).split())); self.cell=None
  elif tag=='tr' and self.in_row:
   self.rows.append((self.cells,self.links)); self.in_row=False; self.cell=None

def selected_docs(index_html,index_url,form):
 parser=FilingIndex(); parser.feed(index_html); result={}
 folder=urllib.parse.urlparse(index_url).path.rsplit('/',1)[0]+'/'
 for cells,links in parser.rows:
  if len(cells)<4: continue
  typ=cells[3].strip().upper(); primary=typ==form.upper() or typ.split('/')[0] in FORMS
  if not primary and not text_exhibit(typ): continue
  href=next((h for i,h in links if i==2 and h),'')
  if not href: continue
  target=urllib.parse.urljoin(index_url,href); u=urllib.parse.urlparse(target)
  if u.path in ('/ix','/ixviewer/doc/action') or u.path.startswith('/ixviewer/'):
   target=urllib.parse.urljoin(index_url,urllib.parse.parse_qs(u.query).get('doc',[''])[0]); u=urllib.parse.urlparse(target)
  if u.scheme!='https' or u.hostname!='www.sec.gov' or not u.path.startswith(folder): continue
  # Keep unsupported attachments in the list so a partial result is not called complete.
  size=cells[4].replace(',','').strip() if len(cells)>4 else ''
  result[target]=(0 if primary else (1 if typ.startswith('EX-99') else 2),typ,target,int(size) if size.isdigit() else None)
 return sorted(result.values(),key=lambda d:(d[0],d[3] or 0))

def ownership_issuer(raw):
 # SEC complete submission header explicitly identifies the subject company.
 head=raw[:250000].split('<DOCUMENT>',1)[0]
 subject=re.search(r'(?im)^\s*SUBJECT COMPANY:\s*$(.*?)(?=^\s*(?:FILED BY|REPORTING-OWNER|FILER|OWNER DATA):|\Z)',head,re.S|re.M|re.I)
 if subject:
  cik=re.search(r'CENTRAL INDEX KEY:\s*(\d{1,10})',subject.group(1),re.I)
  if cik:return str(int(cik.group(1)))
 # XML schema variations: use only an explicit issuer identifier, not reporting owner.
 match=re.search(r'<(?:[\w.-]+:)?issuerCik>\s*(\d{1,10})\s*</(?:[\w.-]+:)?issuerCik>',raw,re.I)
 return str(int(match.group(1))) if match else ''

def apply_issuer(r,raw):
 if ownership(r['form']):
  cik=ownership_issuer(raw)
  if cik:r['issuer_cik']=cik

def fetch_filing(r,deadline):
 # The complete submission is efficient for ordinary small filings.
 try:
  raw=get(r['raw']); apply_issuer(r,raw); text=document_text(raw)
  if not text: raise ValueError('No parseable filing text')
  return text,[]
 except FilingTooLarge:
  print(f'{r["id"]}: large complete submission; using document index',flush=True)
 docs=selected_docs(get(r['url'],2_000_000),r['url'],r['form'])
 if not docs or docs[0][0]!=0: raise ValueError('Primary document missing in filing index')
 texts=[]; issues=[]; budget=48_000_000; primary_ok=False
 for i,(priority,typ,url,size) in enumerate(docs):
  if i>=12 or time.monotonic()>deadline or budget<1:
   issues.append('Additional documents deferred by run budget'); break
  limit=min(24_000_000,budget)
  if not urllib.parse.urlparse(url).path.lower().endswith(('.htm','.html','.txt','.xml')):
   issues.append(f'{typ}: unsupported attachment format'); continue
  if size is not None and size>limit:
   issues.append(f'{typ}: individual document exceeds {limit} byte budget'); continue
  try:
   raw=get(url,limit); budget-=len(raw.encode('utf-8')); apply_issuer(r,raw) if priority==0 else None
   text=plain(raw)
   if not text: raise ValueError('Empty document text')
   texts.append(text)
   if priority==0: primary_ok=True
  except SECBlocked: raise
  except Exception as e: issues.append(f'{typ}: {type(e).__name__}: {e}')
 if not primary_ok: raise ValueError('Primary document not collected: '+'; '.join(issues[:4]))
 print(f'{r["id"]}: {len(texts)} selected documents collected; {len(issues)} incomplete',flush=True)
 return ' '.join(texts),issues

def submission_rows(cik, data, now):
 out=[]; a=data.get('filings',{}).get('recent',{})
 for i, id in enumerate(a.get('accessionNumber',[])):
  try:
   form=a['form'][i]; date=a['acceptanceDateTime'][i]
   if form.removesuffix('/A') not in FORMS or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',id): continue
   dt=datetime.fromisoformat(date.replace('Z','+00:00'))
   if dt.tzinfo is None: continue
   dt=dt.astimezone(timezone.utc)
   if dt<now-timedelta(days=7): continue
   base=f'https://www.sec.gov/Archives/edgar/data/{cik}/{id.replace("-", "")}/{id}'
   out.append(dict(id=id,cik=cik,company=str(data.get('name',''))[:250],form=form,date=dt.isoformat(),url=base+'-index.htm',raw=base+'.txt'))
  except (KeyError,IndexError,ValueError,TypeError): continue
 return out

def sic_info(data):
 code=str(data.get('sic','') or '').strip()
 if not re.fullmatch(r'\d{3,4}',code) or not int(code): return {}
 return {'sic':code.zfill(4),'sic_description':str(data.get('sicDescription','') or '')[:180]}

def main():
 if '@' not in os.environ.get('SEC_USER_AGENT',''): raise SystemExit('Set SEC_USER_AGENT to project name and real contact email.')
 old=json.loads(DATA.read_text()) if DATA.exists() else {}
 if old.get('demo'): old={}
 if old.get('sec_pause_until',0)>time.time():
  print('SEC access pause active; preserving dataset.',flush=True); return
 now=datetime.now(timezone.utc); stamp=now.isoformat(); qcut=(now-timedelta(days=7)).isoformat()
 rows={r['id']:r for r in sorted(old.get('rows',[]),key=lambda r:r.get('date',''),reverse=True)[:500]}; seen=old.get('seen',{})
 # One-time rescan of recent filings skipped by old keyword-only classification.
 if old.get('collection_schema')!=SCHEMA: seen={}
 else: seen=dict(sorted(((k,v) for k,v in seen.items() if isinstance(v,str)),key=lambda kv:kv[1],reverse=True)[:5000])
 retry={k:v for k,v in old.get('retry_after',{}).items() if isinstance(v,(int,float)) and now.timestamp()<v<=now.timestamp()+86400} if old.get('collection_schema')==SCHEMA else {}
 ticker_map={}; exchange_map={}; name_map={}; errors=[]; major_ciks=set(); watch_ciks=[]
 sic_cache={}
 def issuer_of(r): return str(r.get('issuer_cik','') if ownership(r.get('form','')) else r.get('cik',''))
 for r in rows.values():
  info=sic_info({'sic':r.get('sic'),'sicDescription':r.get('sic_description')})
  if info and issuer_of(r): sic_cache[issuer_of(r)]=info
 def add_company(cik,t,name='',exchange=''):
  cik=str(int(cik)); t=t.upper(); ticker_map.setdefault(cik,t); name_map.setdefault(cik,str(name))
  mapped={'Nasdaq':'NASDAQ','NYSE':'NYSE','NYSE American':'AMEX','NYSE Arca':'AMEX','OTC':'OTC','Cboe':'CBOE'}.get(exchange,'')
  if mapped: exchange_map.setdefault(cik,mapped)
  if t in MAJOR: major_ciks.add(cik)
  if t in WATCH: watch_ciks.append((WATCH.index(t),cik))
 try:
  data=json.loads(get('https://www.sec.gov/files/company_tickers_exchange.json'))
  for row in data['data']:
   c=dict(zip(data['fields'],row)); add_company(c['cik'],c['ticker'],c.get('name',''),c.get('exchange',''))
 except SECBlocked as e: report_error('Ticker map',e,errors); raise SystemExit('SEC access restricted; preserve existing dataset.')
 except Exception as e:
  report_error('Exchange ticker map',e,errors)
  try:
   for c in json.loads(get('https://www.sec.gov/files/company_tickers.json')).values(): add_company(c['cik_str'],c['ticker'],c.get('title',''))
  except SECBlocked as e: report_error('Ticker map',e,errors); raise SystemExit('SEC access restricted; preserve existing dataset.')
  except Exception as e: report_error('Ticker map',e,errors)
 if not ticker_map: raise SystemExit('SEC ticker map unavailable; preserve existing dataset.')
 entries={r['id']:r for r in old.get('filing_queue',[]) if r.get('date','')>=qcut and r.get('id') not in seen}
 successful=0; blocked=False
 cursor=int(old.get('feed_cursor',0))%max(1,len(ROTATING_FEEDS)); rotation=[ROTATING_FEEDS[(cursor+i)%len(ROTATING_FEEDS)] for i in range(min(4,len(ROTATING_FEEDS)))]
 for form in BASE_FEEDS+rotation:
  try:
   for r in feed(form):
    if r['cik'] in ticker_map or ownership(r['form']):
     if r['id'] not in entries or r.get('issuer_cik') or not entries[r['id']].get('issuer_cik'): entries[r['id']]=r
   successful+=1
  except SECBlocked as e: report_error(form,e,errors); blocked=True; break
  except Exception as e: report_error(form,e,errors)
 # The company API is independent of keyword classification. LICN is checked explicitly;
 # other watchlist CIKs are checked in small rotating groups, not all every run.
 ciks=list(dict.fromkeys(c for _,c in sorted(watch_ciks))); lc=[c for _,c in watch_ciks if ticker_map.get(c)=='LICN']
 rest=[c for c in ciks if c not in lc]; wc=int(old.get('watch_cursor',0))%max(1,len(rest))
 chosen=lc[:1]+[rest[(wc+i)%len(rest)] for i in range(min(3,len(rest)))] if rest else lc[:1]
 if not blocked:
  for cik in chosen:
   try:
    company_data=json.loads(get(f'https://data.sec.gov/submissions/CIK{int(cik):010d}.json'))
    info=sic_info(company_data)
    if info: sic_cache[cik]=info
    for r in submission_rows(cik,company_data,now):
     if r['id'] not in entries or not ownership(r['form']): entries[r['id']]=r
    successful+=1
   except SECBlocked as e: report_error('Submissions '+cik,e,errors); blocked=True; break
   except Exception as e: report_error('Submissions '+cik,e,errors)
 if not successful: raise SystemExit('All SEC feeds failed; preserve existing dataset.')
 def metadata(r):
  row={k:v for k,v in r.items() if k!='raw'}; issuer=r.get('issuer_cik','') if ownership(r['form']) else r['cik']; row.update(ticker=ticker_map.get(issuer,''),exchange=exchange_map.get(issuer,''),major=issuer in major_ciks);
  if ownership(r['form']) and issuer in name_map: row['company']=name_map[issuer]
  row.update(sic_cache.get(issuer,{}))
  return row
 # Publish metadata even when the primary document is huge, delayed, or no keyword matches.
 entries={k:r for k,r in entries.items() if (r['cik'] in ticker_map or ownership(r['form'])) and r['date']>=qcut}
 for r in entries.values():
  row=rows.get(r['id'])
  if row is None: rows[r['id']]={**metadata(r),'matches':[],'body_status':'archived' if r['id'] in seen else 'pending'}
  else:
   if ownership(r['form']) and not r.get('issuer_cik') and row.get('issuer_cik'): r['issuer_cik']=row['issuer_cik']
   row.update(metadata(r)); row.setdefault('body_status','matched' if row.get('matches') else 'pending')
 for row in rows.values():
  issuer=str(row.get('issuer_cik','') if ownership(row.get('form','')) else row.get('cik')); row['major']=issuer in major_ciks
  if ownership(row.get('form','')): row['ticker']=ticker_map.get(issuer,'')
  if issuer in exchange_map: row['exchange']=exchange_map[issuer]
 rows={r['id']:r for r in sorted(rows.values(),key=lambda r:r['date'],reverse=True)[:500]}
 entries={k:r for k,r in entries.items() if k in rows}
 pending=sorted((r for r in entries.values() if r['id'] not in seen),key=lambda r:r['date'],reverse=True)
 ready=[r for r in pending if r['id'] not in retry]
 # Alternate latest and oldest; a sustained stream of new filings cannot indefinitely
 # starve older queued items. LICN and large-cap are given a bounded priority slot.
 priority=sorted((r for r in ready if ticker_map.get(r['cik'])=='LICN' or r['cik'] in major_ciks),key=lambda r:ticker_map.get(r['cik'])!='LICN')
 candidates=[]; used=set()
 for i in range(max(len(ready),len(priority))):
  for r in ([priority[i]] if i<len(priority) and i<3 else [])+([ready[i],ready[-1-i]] if i<len(ready) else []):
   if r['id'] not in used: candidates.append(r); used.add(r['id'])
  if len(candidates)>=30: break
 print(f'{len(entries)} entries, {len(pending)} pending, {len(candidates)} candidates',flush=True)
 processed=0; deadline=time.monotonic()+100
 for r in candidates[:30]:
  if blocked or time.monotonic()>deadline: break
  prev=rows[r['id']]
  try:
   text,issues=fetch_filing(r,deadline); matches=classify(text)
   if issues:
    report_error(r['id'],ValueError('Partial filing: '+'; '.join(issues[:4])),errors); retry[r['id']]=now.timestamp()+3600
    by_cat={m['category']:m for m in prev.get('matches',[])}
    for m in matches: by_cat.setdefault(m['category'],m)
    matches=list(by_cat.values())
   else:
    seen[r['id']]=stamp; processed+=1; retry.pop(r['id'],None)
   # Major company without keywords: translate a short actual primary/exhibit excerpt,
   # explicitly labelled as excerpt, not a generated summary. Other no-match filings remain searchable metadata.
   if ownership(r['form']) and not any(m['category']=='지분공시' for m in matches) and text.strip():
    matches.insert(0,{'category':'지분공시','evidence':text[:720].strip(),'facts':[]})
   if not matches and r['cik'] in major_ciks and text.strip() and not ownership(r['form']):
    matches=[{'category':'대형주 일반 공시','evidence':text[:720].strip(),'facts':[]}]
   prior={(m['category'],m['evidence']):m for m in prev.get('matches',[])}
   for m in matches:
    old_m=prior.get((m['category'],m['evidence']),{})
    for k in ('evidence_ko','translation_model','ai_attempt_at'):
     if k in old_m: m[k]=old_m[k]
   rows[r['id']]={**metadata(r),'matches':matches,'partial_document':bool(issues),'body_status':'partial' if issues else 'matched' if matches else 'no_match'}
  except SECBlocked as e: report_error(r['id'],e,errors); blocked=True; break
  except Exception as e: report_error(r['id'],e,errors); retry[r['id']]=now.timestamp()+1800; prev['body_status']='retry' if not prev.get('matches') else 'partial'
 # Bounded incremental enrichment; reuse existing submissions and retained SIC metadata.
 # Missing codes remain unknown; no sector guesses from company names or keywords.
 if not blocked:
  missing=list(dict.fromkeys(issuer_of(r) for r in sorted(rows.values(),key=lambda r:r['date'],reverse=True) if issuer_of(r) in ticker_map and issuer_of(r) not in sic_cache))
  sc=int(old.get('sic_cursor',0))%max(1,len(missing))
  for cik in ([missing[(sc+i)%len(missing)] for i in range(min(5,len(missing)))] if missing else []):
   try:
    info=sic_info(json.loads(get(f'https://data.sec.gov/submissions/CIK{int(cik):010d}.json')))
    if info: sic_cache[cik]=info
   except SECBlocked as e: report_error('SIC '+cik,e,errors); blocked=True; break
   except Exception as e: report_error('SIC '+cik,e,errors)
 else: sc=int(old.get('sic_cursor',0))
 for r in rows.values(): r.update(sic_cache.get(issuer_of(r),{}))
 updated=(old.get('updated') or stamp) if (pending or errors) and not processed else stamp
 queue=[r for r in pending if r['id'] not in seen][:500]
 seen=dict(sorted(seen.items(),key=lambda kv:kv[1],reverse=True)[:5000])
 # Keep latest 500 filings, regardless of age; discard oldest first.
 ordered=sorted(rows.values(),key=lambda r:r['date'],reverse=True)[:500]
 chosen_rows={r['id']:r for r in ordered}
 payload={'demo':False,'updated':updated,'last_collection_attempt':stamp,'last_translation_attempt':old.get('last_translation_attempt',0),'retry_after':{k:v for k,v in retry.items() if k in {r['id'] for r in queue}},'partial':bool(errors or queue),'errors':len(errors),'processed':processed,'pending':len(queue),'rows':sorted(chosen_rows.values(),key=lambda r:r['date'],reverse=True),'seen':seen,'filing_queue':queue,'collection_schema':SCHEMA,'sic_cursor':sc+5,'sec_pause_until':now.timestamp()+1800 if blocked else 0,'feed_cursor':(cursor+4)%max(1,len(ROTATING_FEEDS)),'watch_cursor':(wc+3)%max(1,len(rest)),'queue_dropped':max(0,len(pending)-processed-len(queue))}
 # Leave headroom for Korean translations before the Worker 8 MB upload limit.
 def encoded(): return json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')
 if len(encoded())>5_600_000: raise SystemExit('Dataset exceeds 5.6 MB safe collection budget; preserving previous server state. No silent row removal.')
 DATA.write_bytes(encoded()); print(f'{processed} processed, {len(payload["rows"])} rows, {len(queue)} queued, {len(errors)} errors',flush=True); print('\n'.join(errors[:10]))
if __name__=='__main__': main()
