"""Conservative recovery of split/missing GHWTDE package files.

Only use local backups or donors sharing at least one byte-identical media
slot, with no conflicting overlapping slot. Missing title/artist never permits
publication; leave original files untouched and preserve provenance.
"""
import hashlib, json, re, shutil, tempfile, configparser
from pathlib import Path
from archive_scan import gh_asset_kind, extract_members, safe_path, LIMIT
from gh2yarg import read_qb, source_metadata, chart_companion

SLOTS=('chart','bank 1','bank 2','bank 3')
def media_id(name):
    n=re.sub(r'\.(?:bak|backup|old|orig|disabled)$','',name.lower())
    m=re.fullmatch(r'(.+)_song\.pak(?:\.xen)?',n)
    if m:return 'chart',m[1]
    m=re.fullmatch(r'(.+)_([123])\.fsb(?:\.xen)?',n)
    if m:return 'bank '+m[2],m[1]
    return None,None
def matches(asset,key,slot=None):
    s,k=media_id(asset['name'])
    return s is not None and (slot is None or s==slot) and k in (key,'a'+key)
def identity(c):
    if c is None or not c.has_section('SongInfo'):return None
    s=c['SongInfo'];a=s.get('artist','').strip();t=s.get('title','').strip()
    if not a or not t or a.casefold()=='unknown' or t.casefold()=='unknown':return None
    return (' '.join(a.casefold().split()),' '.join(t.casefold().split()))
def checksum(c):
    return c.get('SongInfo','checksum',fallback='').strip().lower() if c is not None else ''
def valid_key(key):return bool(re.fullmatch(r'[a-z0-9_\-]{1,128}',key))

class RecoveryFailure(ValueError):
    def __init__(self,code,message,details):
        super().__init__(message);self.code=code;self.details=details

class Index:
    def __init__(self,items):
        self.groups=[i.get('gh_assets',[]) for i in items if i.get('gh_assets')]
        self.by_key={}
        for group in self.groups:
            for a in group:
                slot,key=media_id(a['name'])
                if not slot:continue
                for k in {key,key[1:] if key.startswith('a') else key}:
                    self.by_key.setdefault(k,{})[id(group)]=group

    def recover(self,item,initial_ini,scratch):
        local=item.get('gh_assets',[])
        if not local:return None
        scratch=Path(scratch);scratch.mkdir(parents=True,exist_ok=True)
        details={'files':{},'missing':[],'rejected_donors':[],'metadata':'unknown','repairs':[]}
        cache={};copied=0;paired={}
        def fail(code,msg):
            raise RecoveryFailure(code,msg,details)
        def materialize(a):
            nonlocal copied
            tag=a['origin']
            if tag in cache:return cache[tag]
            src=Path(a['path'])
            if src.is_symlink() or getattr(src.lstat(),'st_file_attributes',0)&1024:raise ValueError('Linked donor rejected')
            before=src.stat()
            expected=a['row']['size'] if 'row' in a else before.st_size
            if expected<=0 or copied+expected>LIMIT or expected>shutil.disk_usage(scratch).free:
                raise ValueError('Empty or oversized recovery asset / insufficient temporary disk space')
            root=scratch/('asset-'+str(len(cache)));root.mkdir()
            if 'row' in a:
                extract_members(src,[a['row']],root)
                p=root.joinpath(*safe_path(a['row']['path']).parts)
            else:
                p=root/a['name'];shutil.copyfile(src,p)
            after=src.stat()
            if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or p.stat().st_size!=expected:raise ValueError('Recovery source changed during copy')
            h=hashlib.sha256()
            with p.open('rb') as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
            cache[tag]=(p,h.hexdigest());copied+=expected
            if media_id(a['name'])[0]=='chart':
                # Only pair files from the same original directory/container.
                target=a['name'].lower().replace('_song.pak','_song.pab')
                parent=tag.rsplit('/',1)[0] if 'row' in a else str(src.parent)
                candidates={x['origin']:x for g in self.groups for x in g
                            if x['name'].lower()==target and
                            ((x['path']==a['path'] and str(Path(x['row']['path']).parent)==str(Path(a['row']['path']).parent)) if 'row' in x and 'row' in a else ('row' not in x and 'row' not in a and str(Path(x['path']).parent)==parent))
                            and ('row' in x)==('row' in a)}
                # For archive root members, origin includes the container before ::.
                if 'row' in a:
                    candidates={k:x for k,x in candidates.items() if x['path']==a['path'] and str(Path(x['row']['path']).parent)==str(Path(a['row']['path']).parent)}
                if len(candidates)>1:raise ValueError('Conflicting split PAB companions')
                if candidates:
                    x=next(iter(candidates.values()));other,digest=materialize(x)
                    companion=p.with_name(x['name']);shutil.copyfile(other,companion)
                    cache[tag]=(p,hashlib.sha256((h.hexdigest()+digest).encode()).hexdigest())
                    paired[tag]=(x,companion,digest)
            return cache[tag]
        def meta(a):
            try:
                p,_=materialize(a);c,_=source_metadata(p)
                if c.has_section('SongInfo'):return c
            except (OSError,ValueError,configparser.Error):pass
            return None
        def metadata_options(group):
            return [(a,c) for a in group if gh_asset_kind(a['name']) in ('metadata','backup') and (c:=meta(a)) is not None]
        def unique(assets,slot):
            if not assets:return None
            values={}
            for a in assets:
                p,h=materialize(a);values.setdefault(h,(a,p,h))
            if len(values)>1:raise ValueError('Conflicting '+slot+' candidates (different SHA-256)')
            return next(iter(values.values()))
        def chart_valid(p,key):
            try:
                q=read_qb(p,key)
                return q.name.lower() in (key,'a'+key)
            except Exception:return False

        # Primary metadata, if valid, is always authoritative. Native songs are not altered.
        primary=None
        if initial_ini and initial_ini.is_file():
            try:primary,_=source_metadata(initial_ini)
            except (OSError,ValueError,configparser.Error):pass
            if primary is not None and not primary.has_section('SongInfo'):return None
        key=checksum(primary)
        if not valid_key(key):
            # Infer checksum from actual bank filenames (never infer artist/title).
            keys={k for a in local if (s:=media_id(a['name']))[0] and s[0]!='chart' for k in [s[1]]}
            if len(keys)>1:
                normalized={re.sub(r'^a(?=dlc\d+$)','',k) for k in keys}
                keys=normalized
            if len(keys)==1:key=re.sub(r'^a(?=dlc\d+$)','',next(iter(keys)))
            else:
                charts={media_id(a['name'])[1] for a in local if media_id(a['name'])[0]=='chart'}
                if len(charts)==1:
                    key=next(iter(charts));key=re.sub(r'^a(?=dlc\d+$)','',key)
            if not valid_key(key):fail('MISSING_METADATA','Cannot establish a unique package checksum',)
        details['checksum']=key
        # Ensure no conflicting local checksum(s) when the primary metadata is missing.
        # A multi-song loose folder requires manual separation rather than guesswork.
        if primary is None and any(media_id(a['name'])[0] and not matches(a,key) for a in local):
            fail('MISSING_METADATA','Multiple package checksums in one orphan folder; separate the packages')
        chosen={}
        for slot in SLOTS:
            try:
                candidates=[a for a in local if matches(a,key,slot)]
                if slot=='chart':
                    # A renamed PAK is accepted only if its internal QB identifies this key.
                    candidates=[a for a in local if media_id(a['name'])[0]=='chart' and chart_valid(materialize(a)[0],key)]
                value=unique(candidates,slot)
                if value:chosen[slot]=value
            except (OSError,ValueError) as e:fail('MISSING_CHART' if slot=='chart' else 'MISSING_AUDIO',str(e))
        # Only original, independently located local files can establish donor identity;
        # never transitively trust files recovered from a different package.
        anchors=dict(chosen)
        eligible=[]
        local_meta=[(a,c) for a,c in metadata_options(local) if checksum(c)==key and identity(c)] if identity(primary) is None else []
        local_ids={identity(c) for _,c in local_meta}
        if len(local_ids)>1:fail('MISSING_METADATA','Local backup metadata has conflicting artist/title')
        trusted_identity=identity(primary) or next(iter(local_ids),None)
        if anchors and (len(chosen)<len(SLOTS) or identity(primary) is None):
            for donor in self.by_key.get(key,{}).values():
                if donor is local:continue
                try:
                    overlap=False;conflict=False
                    for slot,(_,_,local_hash) in anchors.items():
                        other=unique([a for a in donor if matches(a,key,slot)],slot)
                        if other:
                            if other[2]!=local_hash:conflict=True;break
                            overlap=True
                    if conflict or not overlap:
                        details['rejected_donors'].append({'source':donor[0]['origin'],'reason':'conflicting media' if conflict else 'no identical media anchor'})
                        continue
                    options=[(a,c) for a,c in metadata_options(donor) if checksum(c)==key and identity(c)]
                    if trusted_identity and any(identity(c)!=trusted_identity for _,c in options):
                        details['rejected_donors'].append({'source':donor[0]['origin'],'reason':'different artist/title'})
                        continue
                    eligible.append((donor,options))
                except (OSError,ValueError) as e:details['rejected_donors'].append({'source':donor[0]['origin'],'reason':str(e)})
        for slot in SLOTS:
            if slot in chosen:continue
            candidates=[a for donor,_ in eligible for a in donor if matches(a,key,slot)]
            try:
                if slot=='chart':candidates=[a for a in candidates if chart_valid(materialize(a)[0],key)]
                value=unique(candidates,slot)
                if value:
                    chosen[slot]=value
                    details['repairs'].append('Repaired missing '+slot+' from byte-matched package: '+value[0]['origin'])
            except (OSError,ValueError) as e:fail('MISSING_CHART' if slot=='chart' else 'MISSING_AUDIO',str(e))
        for slot,(a,p,h) in chosen.items():
            details['files'][slot]={'source':a['origin'],'sha256':h}
        details['missing']=[slot for slot in SLOTS if slot not in chosen]
        # Metadata from local backup or independently anchored donor only.
        config=primary
        if identity(config) is None:
            options=list(local_meta)
            options+= [x for _,opts in eligible for x in opts]
            identities={identity(c) for _,c in options}
            if len(identities)>1:fail('MISSING_METADATA','Matching media has conflicting artist/title metadata')
            if options:
                a,config=options[0];details['metadata']=a['origin'];details['repairs'].append('Repaired missing metadata from '+a['origin'])
        missing_meta=identity(config) is None
        if details['missing']:
            code='MISSING_METADATA' if missing_meta else 'MISSING_CHART' if 'chart' in details['missing'] else 'MISSING_AUDIO'
            fail(code,('Missing song metadata; ' if missing_meta else '')+'Unresolved package files: '+', '.join(details['missing'])+' (no unambiguous local donor)')
        if missing_meta:
            config=configparser.ConfigParser(interpolation=None)
            config['SongInfo']={'checksum':key,'title':'Unidentified '+key,'artist':'Unknown','GameCategory':'unknown'}
            details['metadata']='unidentified; review required'
        elif details['metadata']=='unknown':details['metadata']=str(initial_ini) if initial_ini else 'local metadata'
        config['SongInfo']['checksum']=key
        target=scratch/'reconstructed';target.mkdir()
        ini=target/'song.ini'
        with ini.open('w',encoding='utf-8') as f:config.write(f)
        # Preserve bank encryption name stem; only restore expected suffix.
        for slot,(a,p,h) in chosen.items():
            name=re.sub(r'\.(?:bak|backup|old|orig|disabled)$','',p.name,flags=re.I)
            if name!=p.name:details['repairs'].append('Repaired backup media filename: '+a['origin'])
            if slot!='chart' and name.lower().endswith('.fsb'):
                name+='.xen';details['repairs'].append('Repaired bank extension: '+a['origin'])
            if slot=='chart' and not matches(a,key,slot):
                name=key+'_song.pak.xen';details['repairs'].append('Repaired renamed chart using verified internal QB checksum: '+a['origin'])
            if slot=='chart' and a['origin'] in paired:
                x,companion,digest=paired[a['origin']]
                shutil.move(str(companion),str(target/name.replace('_song.pak','_song.pab')))
                details['files']['chart companion']={'source':x['origin'],'sha256':digest}
            shutil.move(str(p),str(target/name))
        if initial_ini and initial_ini.is_file():
            for p in initial_ini.parent.iterdir():
                if p.is_file() and not p.is_symlink() and p.stem.lower() in ('album','cover','artwork') and p.suffix.lower() in ('.png','.jpg','.jpeg'):
                    shutil.copyfile(p,target/p.name)
        return ini,details,('Missing original artist/title metadata; review required' if missing_meta else None)
