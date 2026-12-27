import os
import json,re,urllib.request as u,sys,zipfile,io
T=os.environ['GH_T']
class NR(u.HTTPRedirectHandler):
  def redirect_request(s,*a): return None
A='https://api.github.com/repos/MarcMunteanu/mt6768-a31-porting-kit/actions/'
arts=json.load(u.urlopen(A+'runs/'+sys.argv[1]+'/artifacts'))['artifacts']
a=[x for x in arts if 'source-inventory' in x['name']][0]
try: u.build_opener(NR).open(u.Request(a['archive_download_url'],headers={'Authorization':'Bearer '+T}),timeout=50)
except u.HTTPError as e:
  if e.code!=302: print(e.code); sys.exit(1)
  loc=e.headers['Location']
d=u.urlopen(loc,timeout=100).read(); z=zipfile.ZipFile(io.BytesIO(d))
n=[x for x in z.namelist() if re.search(r'sound|wifi|wmt|modem|btif|connadp|notify|gki.*config|integration.config',x)]
for x in n:
  if '..' in x or x.startswith('/'): continue
  z.extract(x,'wifi/inv'+sys.argv[2]+'')
print(len(z.namelist()),*n,sep='\n')
