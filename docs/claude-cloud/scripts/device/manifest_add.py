# doc.py: add image N to the manifest. usage: doc.py N RUNFILE [IMAGE]
import sys,json,os,re
sys.path.insert(0,'.'); import man,map as mp
n=int(sys.argv[1]); rid,ok,a,b,sha=open(sys.argv[2]).read().split()
p=man.D+(sys.argv[3] if len(sys.argv)>3 else f'{n}_boot_6.6_ANDROID_MODEM.img'); m=man.one(p); _,t,v=mp.one(p); j=json.load(open(f'r{n}.json')); M='kit/docs/claude-cloud/evidence/image-manifest.json'; d=json.load(open(M))
assert a[:10]==b[:10] and j['sha256']['output']==m['boot_sha256']
d['images']=[e for e in d['images'] if e['image']!=n]+[{'image':n,'file':m['file'],'boot_sha256':m['boot_sha256'],'kernel_commit':sha[:7],'ci_run':f'https://github.com/MarcMunteanu/mt6768-a31-porting-kit/actions/runs/{rid}','kernel_built_utc':t[0],'kernel_release':v,'kernel_image_sha256':m['kernel_image_sha256'],'dtb_sha256':m['dtb_sha256'],'ramdisk_sha256':m['ramdisk_sha256'],'cmdline':m['cmdline'],'modules_sha256':m['modules'],'packaging':{'donor_sha256':j['sha256']['donor'],'source_dtb_sha256':j['sha256']['source_dtb'],'bundle_commit':j['head_commit'],'ramdisk_script_commit':sha[:7]}}]
open(M,'w',encoding='utf-8',newline='\n').write(json.dumps(d,indent=1)+'\n'); print(n,t,m['boot_sha256'],rid)
