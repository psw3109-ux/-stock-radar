"""Download current state / publish via authenticated worker. Never publish demo data."""
import json, os, sys, urllib.request, urllib.parse
from pathlib import Path
DATA=Path(__file__).resolve().parents[1]/'site/data.json'
base=os.environ['RADAR_URL'].rstrip('/')
if urllib.parse.urlparse(base).scheme != 'https': raise SystemExit('RADAR_URL must be HTTPS')
headers={'Authorization':'Bearer '+os.environ['RADAR_TOKEN'],'Content-Type':'application/json','User-Agent':'StockRadar publisher/3.0'}
if sys.argv[1]=='pull':
 with urllib.request.urlopen(urllib.request.Request(base+'/api/data',headers=headers),timeout=25) as r: raw=r.read()
 state=json.loads(raw)
 if not isinstance(state.get('rows'),list) or state.get('demo'): raise SystemExit('Invalid remote state')
 DATA.write_bytes(raw)
elif sys.argv[1]=='push':
 state=json.loads(DATA.read_bytes())
 if state.get('demo') or not state.get('updated'): raise SystemExit('No live data to publish')
 raw=json.dumps(state,ensure_ascii=False,separators=(',',':')).encode()
 with urllib.request.urlopen(urllib.request.Request(base+'/api/data',data=raw,headers=headers,method='PUT'),timeout=25) as r: print(r.read().decode())
else: raise SystemExit('Use pull or push')
