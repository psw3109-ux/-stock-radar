"""Optional Telegram alert for new candidate filings, after successful publication."""
import json,os,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parents[1]
token=os.getenv('TELEGRAM_BOT_TOKEN'); chat=os.getenv('TELEGRAM_CHAT_ID')
if token and chat:
 old=json.loads((root/'site/previous.json').read_text()); current=json.loads((root/'site/data.json').read_text())
 seen={r['id'] for r in old.get('rows',[])}
 new=[r for r in current['rows'] if r['id'] not in seen]
 if old.get('updated') and new:
  lines=['STOCK RADAR 신규 공시 후보 (확정 아님)']
  for r in new[:15]:lines.append(f"{r['ticker']} | "+', '.join(m['category'] for m in r['matches'])+'\n'+r['url'])
  if len(new)>15:lines.append(f'외 {len(new)-15}건: 사이트에서 확인')
  payload=json.dumps({'chat_id':chat,'text':'\n\n'.join(lines)[:4000],'disable_web_page_preview':True}).encode()
  try:
   with urllib.request.urlopen(urllib.request.Request('https://api.telegram.org/bot'+token+'/sendMessage',data=payload,headers={'Content-Type':'application/json'}),timeout=15) as r: print('Telegram alert sent:',r.status)
  except Exception as e: print('Telegram alert failed:',type(e).__name__)
