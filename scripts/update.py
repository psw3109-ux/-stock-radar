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
   raw=r.read(maxbytes+1)
   if len(raw)>maxbytes: raise ValueError(f'Filing exceeds {maxbytes} byte download limit: {url}')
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
def main():
 if '@' not in os.environ.get('SEC_USER_AGENT',''): raise SystemExit('Set SEC_USER_AGENT to project name and real contact email.')
 old=json.loads(DATA.read_text()) if DATA.exists() else {}
 seen=old.get('seen',{}) if not old.get('demo') else {}; rows={r['id']:r for r in old.get('rows',[]) if not old.get('demo')}
 ticker_map={}; errors=[]
 try:
  for c in json.loads(get('https://www.sec.gov/files/company_tickers.json')).values(): ticker_map[str(c['cik_str'])]=c['ticker']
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
 pending=sorted((r for r in entries.values() if r['id'] not in seen and r['cik'] in ticker_map),key=lambda x:x['date'],reverse=True)
 candidates=pending[:30]
 print(f'{len(entries)} feed entries, {len(pending)} pending, {len(candidates)} candidates',flush=True)
 processed=0
 deadline=time.monotonic()+100
 for r in candidates:
  if time.monotonic()>deadline: break
  try:
   raw_url=r.pop('raw')
   text=document_text(get(raw_url))
   if not text: raise ValueError(f'No parseable filing text: {raw_url}')
   matches=classify(text); seen[r['id']]=stamp; processed+=1
   if matches: r.update(ticker=ticker_map[r['cik']],matches=matches); rows[r['id']]=r
  except SECBlocked as e:
   report_error(r['id'],e,errors)
   print('Stopping additional SEC requests for this run.',flush=True)
   break
  except Exception as e: report_error(r['id'],e,errors)
 if candidates and not processed: raise SystemExit('All filing downloads failed; preserve existing dataset. See detailed errors above.')
 payload={'demo':False,'updated':stamp,'partial':bool(errors or len(pending)>processed),'errors':len(errors),'processed':processed,'pending':max(0,len(pending)-processed),'rows':sorted((r for r in rows.values() if r['date']>=cutoff),key=lambda r:r['date'],reverse=True)[:500],'seen':{k:v for k,v in seen.items() if v>=cutoff}}
 DATA.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); print(f'{processed} processed, {len(payload["rows"])} matches, {len(errors)} errors'); print('\n'.join(errors[:10]))
if __name__=='__main__': main()
