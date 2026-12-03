"""Collect recent SEC filing keyword matches. No API key required."""
import os, re, json, time, html, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from html.parser import HTMLParser
from extract import extract
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'site'/'data.json'
FORMS = ['8-K','6-K','424B5','424B3','S-1','F-1','S-3','F-3']
RULES = {
 'ATM': r'\bat[- ]the[- ]market (?:offering|sales|equity|program|issuance)|\bequity distribution agreement\b',
 '증자·공모': r'\bregistered direct offering\b|\bpublic offering of (?:our |its )?(?:common |ordinary )?shares\b|\bsecurities purchase agreement\b|\bprivate placement\b|\bunderwriting agreement\b',
 '주식 병합': r'\breverse (?:stock |share )split\b|\bshare consolidation\b',
 '상장 유지': r'\bminimum bid price requirement\b|\bnotice of delisting\b|\bdeficiency notice\b|\bcontinued listing requirement',
 '보호예수': r'\block[- ]up (?:agreement|period|expiration|restriction)\b|\bexpiration of the lock[- ]up\b',
 '신규 상장': r'\binitial public offering\b',
 '전환·워런트': r'\bconvertible (?:promissory )?(?:notes?|debentures?)\b|\bwarrant exercise price\b|\bpre[- ]funded warrants?\b',
}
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
 url='https://www.sec.gov/cgi-bin/browse-edgar?'+urllib.parse.urlencode({'action':'getcurrent','type':form,'owner':'exclude','count':100,'output':'atom'})
 root=ET.fromstring(get(url)); out=[]
 for e in root.findall('a:entry',NS):
  title=e.findtext('a:title','',NS); link=e.find('a:link',NS)
  if link is None: continue
  href=link.get('href',''); m=re.search(r'/data/(\d+)/(\d{18})/(\d{10}-\d{2}-\d{6})-index\.html?',href,re.I)
  if not m: continue
  cik,acc,hyph=m.groups(); actual=title.split(' - ',1)[0].strip()
  if actual not in FORMS and actual not in [x+'/A' for x in FORMS]: continue
  company=re.sub(r'\s*\(\d+\).*$', '', title.split(' - ',1)[-1]).strip()
  out.append(dict(id=hyph,cik=cik,company=company,form=actual,date=e.findtext('a:updated','',NS),url=href,raw=f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{hyph}.txt'))
 return out
def document_text(raw):
 parts=[]
 for doc in re.findall(r'<DOCUMENT>(.*?)</DOCUMENT>',raw,re.S|re.I):
  typ=re.search(r'<TYPE>\s*([^\r\n<]+)',doc,re.I)
  if not typ or not (typ.group(1).strip().startswith(('EX-99','EX-10')) or typ.group(1).strip().split('/')[0] in FORMS): continue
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
  if not primary and not typ.startswith(('EX-99','EX-10')): continue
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

def fetch_filing(r,deadline):
 # The complete submission is efficient for ordinary small filings.
 try:
  text=document_text(get(r['raw']))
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
  if not urllib.parse.urlparse(url).path.lower().endswith(('.htm','.html','.txt')):
   issues.append(f'{typ}: unsupported attachment format'); continue
  if size is not None and size>limit:
   issues.append(f'{typ}: individual document exceeds {limit} byte budget'); continue
  try:
   raw=get(url,limit); budget-=len(raw.encode('utf-8'))
   text=plain(raw)
   if not text: raise ValueError('Empty document text')
   texts.append(text)
   if priority==0: primary_ok=True
  except SECBlocked: raise
  except Exception as e: issues.append(f'{typ}: {type(e).__name__}: {e}')
 if not primary_ok: raise ValueError('Primary document not collected: '+'; '.join(issues[:4]))
 print(f'{r["id"]}: {len(texts)} selected documents collected; {len(issues)} incomplete',flush=True)
 return ' '.join(texts),issues

def main():
 if '@' not in os.environ.get('SEC_USER_AGENT',''): raise SystemExit('Set SEC_USER_AGENT to project name and real contact email.')
 old=json.loads(DATA.read_text()) if DATA.exists() else {}
 seen=old.get('seen',{}) if not old.get('demo') else {}; rows={r['id']:r for r in old.get('rows',[]) if not old.get('demo')}
 ticker_map={}; errors=[]
 try:
  for c in json.loads(get('https://www.sec.gov/files/company_tickers.json')).values(): ticker_map[str(c['cik_str'])]=c['ticker']
 except SECBlocked as e:
  report_error('Ticker map',e,errors)
  raise SystemExit('SEC access restricted; stop requests and preserve existing dataset.')
 except Exception as e: report_error('Ticker map',e,errors)
 if not ticker_map: raise SystemExit('SEC ticker map unavailable; preserve existing dataset.')
 entries={}; successful=0
 for form in FORMS:
  try:
   for r in feed(form): entries[r['id']]=r
   successful+=1
  except SECBlocked as e:
   report_error(form,e,errors)
   raise SystemExit('SEC access restricted; stop requests and preserve existing dataset.')
  except Exception as e: report_error(form,e,errors)
 if not successful: raise SystemExit('All SEC feeds failed; preserve existing dataset.')
 now=datetime.now(timezone.utc); stamp=now.isoformat(); cutoff=(now-timedelta(days=30)).isoformat()
 retry={k:v for k,v in old.get('retry_after',{}).items() if isinstance(v,(int,float)) and now.timestamp()<v<=now.timestamp()+86400} if not old.get('demo') and isinstance(old.get('retry_after'),dict) else {}
 pending=sorted((r for r in entries.values() if r['id'] not in seen and r['cik'] in ticker_map),key=lambda x:x['date'],reverse=True)
 candidates=[r for r in pending if r['id'] not in retry][:30]
 print(f'{len(entries)} feed entries, {len(pending)} pending, {len(candidates)} candidates',flush=True)
 processed=0
 deadline=time.monotonic()+100
 for r in candidates:
  if time.monotonic()>deadline: break
  try:
   text,issues=fetch_filing(r,deadline)
   matches=classify(text)
   prev=rows.get(r['id'],{})
   if issues:
    report_error(r['id'],ValueError('Partial filing: '+'; '.join(issues[:4])),errors)
    retry[r['id']]=now.timestamp()+3600
   else:
    seen[r['id']]=stamp; processed+=1; retry.pop(r['id'],None)
   # Preserve previously collected evidence and its translation on partial retries.
   if issues:
    by_cat={m['category']:m for m in prev.get('matches',[])}
    for m in matches: by_cat.setdefault(m['category'],m)
    matches=list(by_cat.values())
   for m in matches:
    for old_m in prev.get('matches',[]):
     if m['category']==old_m['category'] and m['evidence']==old_m['evidence'] and old_m.get('evidence_ko'):
      m['evidence_ko']=old_m['evidence_ko']; break
   if matches:
    row={k:v for k,v in r.items() if k!='raw'}
    row.update(ticker=ticker_map[r['cik']],matches=matches,partial_document=bool(issues)); rows[r['id']]=row
  except SECBlocked as e:
   report_error(r['id'],e,errors)
   print('Stopping additional SEC requests for this run.',flush=True)
   break
  except Exception as e:
   report_error(r['id'],e,errors)
   retry[r['id']]=now.timestamp()+1800
 # Publish retry state, even if no document fully succeeded. Keep the previous
 # successful collection time on a wholly unsuccessful attempt.
 if candidates and not processed: print('No complete filing collected; preserving previous collection time and saving retry state.',flush=True)
 updated=(old.get('updated') or stamp) if (pending or errors) and not processed else stamp
 payload={'demo':False,'updated':updated,'last_collection_attempt':stamp,'retry_after':retry,'partial':bool(errors or len(pending)>processed),'errors':len(errors),'processed':processed,'pending':max(0,len(pending)-processed),'rows':sorted((r for r in rows.values() if r['date']>=cutoff),key=lambda r:r['date'],reverse=True)[:500],'seen':{k:v for k,v in seen.items() if v>=cutoff}}
 DATA.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); print(f'{processed} processed, {len(payload["rows"])} matches, {len(errors)} errors'); print('\n'.join(errors[:10]))
if __name__=='__main__': main()

