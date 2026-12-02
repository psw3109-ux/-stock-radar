import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
raw=json.dumps(json.loads((root/'site/data.json').read_text(encoding='utf-8')),ensure_ascii=False).replace('<','\\u003c')
(root/'site/index.html').write_text((root/'scripts/template.html').read_text(encoding='utf-8').replace('__DATA__',raw),encoding='utf-8')
