"""Translate detected SEC excerpts with a local Argos model; no paid API."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'site/data.json'

def main():
    data=json.loads(DATA.read_text(encoding='utf-8'))
    if data.get('demo'): return
    pending=[m for r in data['rows'] for m in r['matches'] if not m.get('evidence_ko')]
    if not pending: return
    import argostranslate.package as pkg
    import argostranslate.translate as tr
    if not any(p.from_code=='en' and p.to_code=='ko' for p in pkg.get_installed_packages()):
        pkg.update_package_index()
        model=next(p for p in pkg.get_available_packages() if p.from_code=='en' and p.to_code=='ko')
        pkg.install_from_path(model.download())
    langs=tr.get_installed_languages()
    translator=next(l for l in langs if l.code=='en').get_translation(next(l for l in langs if l.code=='ko'))
    cache={m['evidence']:m['evidence_ko'] for r in data['rows'] for m in r['matches'] if m.get('evidence_ko')}
    for i,m in enumerate(pending[:20]):
        try:
            text=m['evidence']
            result=cache.get(text) or translator.translate(text).strip()
            if result: m['evidence_ko']=result; cache[text]=result
        except Exception as e: print('Translation failed:',type(e).__name__)
        if i%10==0 or i==min(len(pending),20)-1:
            temp=DATA.with_suffix('.tmp'); temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); temp.replace(DATA)
    print('Translated excerpts:',sum(bool(m.get('evidence_ko')) for m in pending))
if __name__=='__main__': main()
