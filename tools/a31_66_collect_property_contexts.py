#!/usr/bin/env python3
"""Collect mounted ROM property-context files through read-only ADB commands.
No mount, remount, root request, reboot, flashing or device writes.
"""
import argparse
import hashlib
import json
from pathlib import Path,PurePosixPath
import shlex
import subprocess
import uuid
import zipfile
from datetime import datetime,timezone

GROUPS={
 'system':['/system/etc/selinux','/system/system/etc/selinux','/system_root/system/etc/selinux'],
 'system_ext':['/system_ext/etc/selinux','/system/system_ext/etc/selinux','/system_root/system_ext/etc/selinux'],
 'product':['/product/etc/selinux','/system/product/etc/selinux','/system_root/product/etc/selinux'],
 'vendor':['/vendor/etc/selinux','/system/vendor/etc/selinux','/system_root/vendor/etc/selinux'],
 'odm':['/odm/etc/selinux','/system/odm/etc/selinux','/system_root/odm/etc/selinux'],
}


def audit(files):
    groups={};invalid=[]
    for source,data in files.items():
        for number,line in enumerate(data.decode('utf-8',errors='strict').splitlines(),1):
            fields=line.split('#',1)[0].split()
            if not fields:continue
            if len(fields)<2:
                invalid.append({'source':source,'line':number});continue
            match=fields[2] if len(fields)>2 and fields[2] in ('exact','prefix') else 'prefix'
            key=(fields[0],match)
            groups.setdefault(key,[]).append({'source':source,'line':number,'context':fields[1],
                                            'definition':' '.join(fields)})
    return {'duplicates':[{'property':k[0],'match':k[1],'entries':v,
                            'identical_definitions':len({x['definition'] for x in v})==1}
                           for k,v in sorted(groups.items()) if len(v)>1],
            'invalid_lines':invalid,'files_audited':len(files),
            'automatic_changes':False,
            'scope':'Duplicate declared exact/prefix keys only; not a complete AOSP policy validator'}


def collect(adb,serial,output,run=subprocess.run):
    prefix=[adb]+(['-s',serial] if serial else [])
    def command(args):
        r=run(prefix+args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        return r.returncode,r.stdout,r.stderr
    status,out,error=command(['get-state'])
    if status or out.strip() not in (b'device',b'recovery'):
        raise RuntimeError('ADB device unavailable/unauthorized. No device changes attempted.')
    files={};metadata={'device_changes':False,'groups':{},'files':[]}
    for group,roots in GROUPS.items():
        found=False
        for root in roots:
            status,out,_=command(['shell','find '+shlex.quote(root)+" -maxdepth 1 -type f -name '*property_contexts' 2>/dev/null"])
            if status:continue
            paths=out.decode('utf-8',errors='strict').splitlines()
            safe=[]
            for name in paths:
                p=PurePosixPath(name.strip())
                if str(p.parent)!=root or '..' in p.parts or not p.name.endswith('property_contexts'):
                    raise ValueError('Unexpected file path returned by device')
                safe.append(str(p))
            if not safe:continue
            for remote in sorted(set(safe)):
                status,data,_=command(['exec-out','cat '+shlex.quote(remote)])
                if status:raise RuntimeError('Cannot read '+remote+'; no mount/root request attempted')
                name=group+'/'+PurePosixPath(remote).name
                files[name]=data
                metadata['files'].append({'archive_path':'files/'+name,'remote_path':remote,
                                           'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
            metadata['groups'][group]={'status':'collected','root':root}
            found=True
            break # Do not count /system and /system_root aliases twice.
        if not found:metadata['groups'][group]={'status':'not-found-or-not-mounted-or-not-readable'}
    if not files:raise RuntimeError('No property-context files accessible. ROM partitions must already be mounted; no changes attempted.')
    result=audit(files)
    result['collection_complete']=all(g['status']=='collected' for g in metadata['groups'].values())
    result['readiness']='review-required; missing groups may be normal, but absence is not proof of no duplicates'
    output=Path(output)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr('files/'+name,data)
        z.writestr('collection.json',json.dumps(metadata,indent=2)+'\n')
        z.writestr('duplicate-report.json',json.dumps(result,indent=2)+'\n')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--adb',default='adb');p.add_argument('--serial')
    p.add_argument('--out',type=Path,default=Path('A315F-property-contexts-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]+'.zip'))
    a=p.parse_args()
    result=collect(a.adb,a.serial,a.out)
    print('Saved',a.out,'files',result['files_audited'],'duplicate groups',len(result['duplicates']))
    print('No device writes, mounts, reboots or policy changes performed.')


if __name__=='__main__':main()
