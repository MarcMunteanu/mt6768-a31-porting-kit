import sys,struct
sys.path.insert(0,'kit/tools')
from a31_66_rtc_dedup import parse
def dt(p):
    b=open(p,'rb').read();i=b.find(b'\xd0\x0d\xfe\xed');n=struct.unpack_from('>I',b,i+4)[0];return parse(b[i:i+n])[1]
def fixed(n):
    # LK reads only the first address/size pair of direct children
    return [(p.split('/')[-1],)+struct.unpack_from('>QQ',v['reg']) for p,v in n.items() if p.startswith('/reserved-memory/') and p.count('/')==2 and len(v.get('reg',b''))>=16]
live=dt('live2.dtb');mb=[x for x in fixed(live) if x[0].startswith('mblock')]
print('LK mblocks',len(mb));[print('  ',n,hex(a),hex(a+s)) for n,a,s in sorted(mb,key=lambda x:x[1])]
for f in sys.argv[1:]:
    n=dt(f);r=fixed(n);print(f,'fixed',len(r))
    for a in r:
        for b in mb:
            if a[1]<b[1]+b[2] and b[1]<a[1]+a[2]:print('   CONFLICT',a[0],hex(a[1]),hex(a[2]),'<>',b[0],hex(b[1]),hex(b[2]))
