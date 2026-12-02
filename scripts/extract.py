"""Conservative regex candidates: values are not verified terms or effective dates."""
import re
MONEY=r'\$\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:billion|million|thousand))?'
DATE=r'(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}'
RATIO=r'\b(?:\d{1,4}\s*[- ]?for[- ]?\s*\d{1,4}|\d{1,4}\s*:\s*\d{1,4})\b'
RULES={
 'ATM':[('발행 한도 후보',rf'(?:up to|aggregate (?:gross )?(?:sales|offering) (?:price|amount) of|maximum (?:aggregate )?(?:offering )?amount of)\s+({MONEY})')],
 '증자·공모':[('조달액 후보',rf'(?:gross proceeds (?:of|of approximately|are expected to be|are expected to be approximately)|aggregate purchase price of|up to)\s+({MONEY})'),('주당 발행가 후보',rf'(?:offering price|purchase price|price)\s+(?:of\s+)?({MONEY})\s+per\s+(?:common |ordinary )?share\b')],
 '주식 병합':[('병합 비율 후보',f'({RATIO})'),('시행일 후보',rf'(?:effective (?:as of|on|at)|take effect on|begin trading on)\s+({DATE})')],
 '전환·워런트':[('행사가 후보',rf'(?:exercise price|exercisable at)\s+(?:of\s+)?({MONEY})'),('전환가 후보',rf'(?:conversion price|convertible at)\s+(?:of\s+)?({MONEY})')],
 '상장 유지':[('요건 충족 기한 후보',rf'(?:until|by|deadline of)\s+({DATE})')],
 '보호예수':[('해제일 후보',rf'(?:expires? on|expiration date of|expiration on|ending on)\s+({DATE})')],
}
def extract(category,context):
 out=[]
 for label,pattern in RULES.get(category,[]):
  found=list(re.finditer(pattern,context,re.I))
  values=list(dict.fromkeys(re.sub(r'\s+',' ',m.group(1)).strip() for m in found))
  if len(values)==1:
   m=found[0]; out.append({'label':label,'value':values[0],'source':context[max(0,m.start()-45):m.end()+45].strip()})
 return out
