import re,struct,zlib,glob,os,json,datetime as dt
from concurrent.futures import ProcessPoolExecutor
D='A31_IMAGES/'
def one(p):
    d=open(p,'rb').read(); ks=struct.unpack('<I',d[8:12])[0]; ps=struct.unpack('<I',d[36:40])[0]; k=d[ps:ps+ks]
    raw=zlib.decompressobj(31).decompress(k) if k[:2]==b'\x1f\x8b' else k
    t=set(re.findall(rb'#\d+ SMP PREEMPT[ A-Z_]*(\w{3} \w{3} +\d+ [\d:]{8} UTC \d{4})',raw)); v=re.search(rb'6\.6\.144[!-~]*',raw)
    return int(re.match(r'\d+',os.path.basename(p))[0]),sorted(x.decode() for x in t),v[0].decode() if v else ''
if __name__=='__main__':
    fs=[p for p in glob.glob(D+'*.img') if re.match(r'\d+_',os.path.basename(p))]
    with ProcessPoolExecutor(6) as e: a=sorted(e.map(one,fs))
    runs=json.load(open('runsA.json'))['workflow_runs']; P=lambda s:dt.datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ'); out={}
    for n,t,v in a:
        b=dt.datetime.strptime(re.sub(' +',' ',t[-1]),'%a %b %d %H:%M:%S UTC %Y') if t else None
        c=[(r['id'],r['head_sha'][:7],r['conclusion']) for r in runs if b and P(r['run_started_at'])<=b<=P(r['updated_at'])]
        out[n]={'built':t,'release':v,'runs':c}; print(n,t,v[-32:],c)
    json.dump(out,open('map.json','w'))
