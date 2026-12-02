import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
empty={'demo':False,'updated':None,'partial':False,'rows':[],'seen':{}}
page=(root/'scripts/template.html').read_text().replace('__DATA__',json.dumps(empty))
worker='const PAGE = '+json.dumps(page,ensure_ascii=False)+';\n'+(root/'scripts/worker-base.js').read_text()
(root/'cloudflare-worker.js').write_text(worker,encoding='utf-8')
