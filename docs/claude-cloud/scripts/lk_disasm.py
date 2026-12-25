import struct,re,sys,bisect
from capstone import *
b=open('lk.bin','rb').read();n=struct.unpack_from('<I',b,4)[0];c=b[512:512+n];B=0x4c400000
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
def s(a):
    o=a-B
    if 0<=o<len(c):
        e=c.find(b'\0',o,o+300)
        if e>o+3 and all(x in(9,10,13) or 32<=x<127 for x in c[o:e]):return c[o:e].decode()
def start(pc):
    # nearest preceding push {..., lr}
    o=(pc-B)&~1
    for k in range(o,max(0,o-6000),-2):
        h,=struct.unpack_from('<H',c,k)
        if h&0xff00==0xb500 or (h==0xe92d and struct.unpack_from('<H',c,k+2)[0]&0x4000):return B+k
def dis(a,e):
    r={}
    for i in md.disasm(c[a-B:e-B],a):
        t='';m=re.match(r'(\w+), #(\w+)$',i.op_str)
        if i.mnemonic.startswith('movw') and m:r[m[1]]=int(m[2],0)
        elif i.mnemonic.startswith('movt') and m:
            v=(int(m[2],0)<<16)|r.get(m[1],0);t=hex(v)+' '+repr(s(v))
        m=re.match(r'(\w+), \[pc, #(\w+)\]',i.op_str)
        if m:
            p=((i.address+4)&~3)+int(m[2],0);v,=struct.unpack_from('<I',c,p-B);t=hex(v)+' '+repr(s(v));r[m[1]]=v
        m=re.match(r'(\w+), pc$',i.op_str)
        if i.mnemonic=='add' and m and m[1] in r:t='=> '+hex((r[m[1]]+i.address+4)&0xffffffff)+' '+repr(s((r[m[1]]+i.address+4)&0xffffffff))
        yield i.address,f'{i.address:x} {i.mnemonic} {i.op_str} ; {t}'
def callers(f):
    out=[]
    for k in range(0,len(c)-4,2):
        x,y=struct.unpack_from('<HH',c,k)
        if x&0xf800==0xf000 and y&0xd000 in(0xd000,):
            S=x>>10&1;j1=y>>13&1;j2=y>>11&1;i=(S<<24)|((1^j1^S)<<23)|((1^j2^S)<<22)|((x&0x3ff)<<12)|((y&0x7ff)<<1)
            if S:i-=1<<25
            if B+k+4+i==f:out.append(B+k)
    return out
if __name__=='__main__':
    for pc in[int(x,16) for x in sys.argv[1:]]:
        f=start(pc);print('\n#### pc',hex(pc),'func',hex(f))
        for a,l in dis(f,pc+60):print(('-> ' if a==pc else '   ')+l)
        q=callers(f);print('callers',len(q),[hex(x) for x in q[:20]])
