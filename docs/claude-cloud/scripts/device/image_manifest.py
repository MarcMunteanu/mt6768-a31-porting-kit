import re,struct,gzip,zlib,glob,hashlib,json,os
from concurrent.futures import ProcessPoolExecutor
D='A31_IMAGES/'
H=lambda b:hashlib.sha256(b).hexdigest()
def one(p):
    d=open(p,'rb').read(); r={'image':int(re.match(r'\d+',os.path.basename(p))[0]),'file':os.path.basename(p),'boot_sha256':H(d)}
    ks,_,rs,_,ss,_,_,ps,ver=struct.unpack('<9I',d[8:44]); al=lambda n:(n+ps-1)//ps*ps
    k=d[ps:ps+ks]; rd=d[ps+al(ks):ps+al(ks)+rs]
    r.update(header_version=ver,cmdline=(d[64:576].rstrip(b'\0')+d[608:1632].rstrip(b'\0')).decode('latin1'))
    if ver==2:
        ds=struct.unpack('<I',d[1648:1652])[0]; o=ps+al(ks)+al(rs)+al(ss)+al(struct.unpack('<I',d[1632:1636])[0]); r['dtb_sha256']=H(d[o:o+ds])
    r.update(kernel_payload_sha256=H(k),ramdisk_sha256=H(rd))
    raw=zlib.decompressobj(31).decompress(k) if k[:2]==b'\x1f\x8b' else k
    r['kernel_image_sha256']=H(raw)
    m=re.search(rb'Linux version ([^\0\n]*)',raw); r['banner']=m[1].decode() if m else None
    try:
        x=gzip.decompress(rd); q=0; mods={}
        while x[q:q+6]==b'070701':
            f=[int(x[q+6+8*i:q+14+8*i],16) for i in range(13)]; n=x[q+110:q+110+f[11]-1].decode(); b=(q+110+f[11]+3)&~3
            if n=='TRAILER!!!':break
            if n.endswith('.ko'): mods[os.path.basename(n)]=H(x[b:b+f[6]])
            q=(b+f[6]+3)&~3
        r['modules']=mods
    except Exception as e: r['modules_error']=type(e).__name__
    return r
if __name__=='__main__':
    fs=[p for p in glob.glob(D+'*.img') if re.match(r'\d+_',os.path.basename(p))]
    with ProcessPoolExecutor(6) as e: a=sorted(e.map(one,fs),key=lambda r:r['image'])
    json.dump(a,open('man.json','w'),indent=1)
    for r in a: print(r['image'],r['boot_sha256'][:8],(r['banner'] or '')[-75:],len(r.get('modules',{})),r['kernel_image_sha256'][:8])
