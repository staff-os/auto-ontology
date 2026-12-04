import json,re,urllib.request
from pathlib import Path
results=[]
for name,cookie,expected in [('first-visit','', 'zh-CN'),('english','auto-ontology-locale=en','en'),('invalid','auto-ontology-locale=unknown','zh-CN')]:
 request=urllib.request.Request('http://10.0.14.55:18040/login',headers={'Accept-Language':'en-US,en;q=0.9','Cookie':cookie})
 with urllib.request.urlopen(request,timeout=30) as response:
  html=response.read().decode();lang=re.search(r'<html[^>]+lang="([^"]+)"',html).group(1)
  assert lang==expected,(name,lang)
  results.append({'case':name,'http_status':response.status,'html_lang':lang,'passed':True})
Path('docs/evidence/i18n/ssr-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(results,ensure_ascii=False))
