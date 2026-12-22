"""Recursive ZIP/RAR/7z discovery; extract only active song subtrees."""
import os, re, shutil, subprocess, tempfile, zipfile
from pathlib import Path, PurePosixPath
ARCHIVES={'.zip','.rar','.7z','.sng'}
LIMIT=2*1024**3
def tool():
    if os.name=='nt':return str(Path(__file__).resolve().parent/'tools'/'7z.exe')
    return os.environ.get('GH2YARG_7Z') or shutil.which('7zz') or shutil.which('7z') or '7zz'
def run(args):
    kw={'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {}
    p=subprocess.run([tool(),*args],capture_output=True,encoding='utf-8',errors='replace',timeout=1800,**kw)
    if p.returncode:raise ValueError(f'7-Zip error {p.returncode}: {(p.stderr or p.stdout)[-1800:]}')
    return p.stdout
def safe_path(name):
    p=PurePosixPath(name.replace('\\','/'))
    if not p.parts or p.is_absolute() or '..' in p.parts or any(':' in x or x.rstrip(' .')!=x or any(ord(c)<32 for c in x) for x in p.parts):
        raise ValueError('Unsafe archive member: '+name)
    if any(x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]} for x in p.parts):raise ValueError('Reserved archive path: '+name)
    return p
def index(a):
    rows=[];seen=set()
    def add(name,size,folder,unsafe):
        p=safe_path(name);k=str(p).casefold()
        if k in seen or unsafe:raise ValueError('Duplicate, linked or encrypted archive member: '+name)
        seen.add(k)
        if not folder:rows.append({'name':name,'path':str(p),'size':size})
    if a.suffix.lower()=='.zip':
        with zipfile.ZipFile(a) as z:
            for i in z.infolist():add(i.filename,i.file_size,i.is_dir(),(i.external_attr>>16)&0o170000==0o120000 or bool(i.flag_bits&1))
    else:
        body=run(['l','-slt','-sccUTF-8','--',str(a)]).split('----------',1)
        if len(body)!=2:raise ValueError('Unrecognized archive listing')
        for record in body[1].strip().split('\n\n'):
            m=dict(line.split(' = ',1) for line in record.splitlines() if ' = ' in line)
            if 'Path' not in m:continue
            add(m['Path'],int(m.get('Size','0') or 0),m.get('Folder')=='+' or m.get('Attributes','').startswith('D'),m.get('Symbolic Link') or m.get('Hard Link') or m.get('Copy Link') or m.get('Encrypted')=='+')
    return rows
def extract_members(a,rows,dst):
    total=sum(x['size'] for x in rows)
    if total>LIMIT or total>shutil.disk_usage(dst).free:raise ValueError('Song subtree exceeds 2 GiB or insufficient temporary disk space')
    if a.suffix.lower()=='.zip':
        with zipfile.ZipFile(a) as z:
            for row in rows:
                p=dst.joinpath(*safe_path(row['path']).parts);p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(row['name']) as f,p.open('wb') as g:shutil.copyfileobj(f,g)
    else:
        with tempfile.TemporaryDirectory() as t:
            lst=Path(t)/'members.txt';lst.write_text('\n'.join(x['name'] for x in rows),encoding='utf-8')
            run(['x','-y','-spd','-scsUTF-8','-sccUTF-8','-o'+str(dst),str(a),'@'+str(lst)])
        if any(p.is_symlink() for p in dst.rglob('*')):raise ValueError('Archive contains a symbolic link')
    for row in rows:
        p=dst.joinpath(*safe_path(row['path']).parts)
        if not p.is_file() or p.stat().st_size!=row['size']:raise ValueError('Extracted member missing or wrong size: '+row['path'])
def gh_asset_kind(name):
    n=name.lower()
    if n=='song.ini':return 'metadata'
    if n in ('song.ini.bak','song.ini.backup','song.ini.old','song.ini.orig','song.ini.disabled','song.ini.txt','song.ini~'):return 'backup'
    n=re.sub(r'\.(?:bak|backup|old|orig|disabled)$','',n)
    if re.fullmatch(r'.+_song\.pak(?:\.xen)?',n):return 'chart'
    if re.fullmatch(r'.+_song\.pab(?:\.xen)?',n):return 'companion'
    if re.fullmatch(r'.+_[123]\.fsb(?:\.xen)?',n):return 'bank'
    return None
def orphan_root(p):
    for parent in p.parents:
        if parent.name.casefold()=='content':return parent.parent
    return p.parent.parent if p.parent.name.casefold()=='music' else p.parent
def recovery_groups(paths,parents):
    """Assign assets to nearest song.ini or physical Content package, never another song subtree."""
    groups={}
    for row,p in paths:
        if not gh_asset_kind(p.name):continue
        root=next((parent for parent in p.parents if parent in parents),None)
        if root is None:root=orphan_root(p)
        groups.setdefault(root,[]).append((row,p))
    return groups
def discover(src,dst,cache,native_orphans=False,gh_recovery=False,progress=None):
    from scan_progress import ScanStopped
    items=[];stats={'folders':0,'files':0,'archives':0,'candidates':0}
    def notify(stage,current,force=False):
        if progress:progress(stage,dict(stats),current,force)

    def walk(root):
        loose=[];paks=[];archives=[];native=[];assets=[]
        for folder,dirs,files in os.walk(root):
            stats['folders']+=1;notify('Searching source folders',folder)
            p=Path(folder);dirs[:]=sorted(d for d in dirs if not (p/d).resolve().is_relative_to(dst) and not (p/d).is_symlink() and not d.startswith('.gh2yarg-') and d!='_GH2YARG')
            for f in sorted(files):
                a=p/f;stats['files']+=1;notify('Searching source folders',folder)
                try:
                    if a.is_symlink() or getattr(a.lstat(),'st_file_attributes',0)&1024:continue
                except OSError:continue
                if gh_recovery and gh_asset_kind(f):assets.append((None,a))
                if f.lower()=='song.ini':loose.append(a);stats['candidates']+=1
                elif f.lower().endswith(('_song.pak.xen','_song.pak')):paks.append(a)
                elif native_orphans and f.lower() in ('notes.mid','notes.chart','gh2yarg_organized.json','gh2yarg_manifest.json'):native.append(a)
                elif a.suffix.lower() in ARCHIVES:archives.append(a)
        parents={a.parent for a in loose}
        groups=recovery_groups(assets,parents) if gh_recovery else {}
        for a in loose:
            item={'path':str(a),'member':None,'origin':str(a)}
            if gh_recovery:item['gh_assets']=[{'path':str(p),'name':p.name,'origin':str(p)} for _,p in groups.get(a.parent,[])]
            items.append(item)
        if gh_recovery:
            for root,rows in groups.items():
                if root in parents or not any(gh_asset_kind(p.name) in ('chart','bank') for _,p in rows):continue
                anchor=next((p for _,p in rows if gh_asset_kind(p.name)=='chart'),rows[0][1])
                items.append({'path':str(anchor),'member':None,'origin':str(anchor),'gh_orphan':True,'gh_assets':[{'path':str(p),'name':p.name,'origin':str(p)} for _,p in rows]})
        else:
            for a in paks:
                if not any(p in parents for p in a.parents):items.append({'path':str(a),'member':None,'error':'Found chart PAK without parent song.ini','code':'MISSING_METADATA'})
        if native_orphans:
            for parent in sorted({p.parent for p in native}-parents):
                items.append({'path':str(parent/'song.ini'),'member':None,'origin':str(parent/'song.ini'),'missing_ini':True})
        stats['candidates']=sum(not x.get('skip') and not x.get('error') for x in items)
        for a in archives:scan(a,str(a),0)
    def scan(a,origin,depth):
        start=len(items)
        stats['archives']+=1;notify('Reading archive',origin,True)
        try:
            if depth>=5:raise ValueError('Nested archive limit (5 levels) reached')
            if a.suffix.lower()=='.sng':
                from sng import extract
                root=Path(tempfile.mkdtemp(dir=cache));ini=extract(a,root)
                items.append({'path':str(ini),'member':None,'origin':origin+'::song.ini','container':'SNG'});stats['candidates']+=1;notify('Reading archive',origin);return
            rows=index(a);stats['files']+=len(rows);notify('Reading archive',origin)
            paths=[(r,PurePosixPath(r['path'])) for r in rows]
            parents={p.parent for r,p in paths if p.name.lower()=='song.ini'}
            groups=recovery_groups(paths,parents) if gh_recovery else {}
            def descriptors(rows):
                return [{'path':str(a),'row':r,'name':p.name,'origin':origin+'::'+r['path']} for r,p in rows]
            if gh_recovery:
                for root,owned in groups.items():
                    if root in parents or not any(gh_asset_kind(p.name) in ('chart','bank') for _,p in owned):continue
                    r,p=next(((r,p) for r,p in owned if gh_asset_kind(p.name)=='chart'),owned[0])
                    items.append({'path':str(a),'member':r['path'],'origin':origin+'::'+r['path'],'gh_orphan':True,'gh_assets':descriptors(owned)});stats['candidates']+=1
            if native_orphans:
                for parent in sorted({p.parent for r,p in paths if p.name.lower() in ('notes.mid','notes.chart','gh2yarg_organized.json','gh2yarg_manifest.json')}-parents):
                    owns=[x for x,q in paths if q.is_relative_to(parent) and q.suffix.lower() not in ARCHIVES]
                    chart=next(p for r,p in paths if p.parent==parent and p.name.lower() in ('notes.mid','notes.chart','gh2yarg_organized.json','gh2yarg_manifest.json'))
                    items.append({'path':str(a),'member':str(chart),'origin':origin+'::'+str(parent/'song.ini'),'members':owns,'missing_ini':True});stats['candidates']+=1
            for r,p in paths:
                notify('Inspecting archive entries',origin)
                if p.name.lower()=='song.ini':
                    own=[x for x,q in paths if q.is_relative_to(p.parent) and q.suffix.lower() not in ARCHIVES and not any(other!=p.parent and other.is_relative_to(p.parent) and q.is_relative_to(other) for other in parents)]
                    item={'path':str(a),'member':r['path'],'origin':origin+'::'+r['path'],'members':own}
                    if gh_recovery:item['gh_assets']=descriptors(groups.get(p.parent,[]))
                    items.append(item);stats['candidates']+=1
                elif not gh_recovery and p.name.lower().endswith(('_song.pak.xen','_song.pak')) and not any(x in parents for x in p.parents):
                    items.append({'path':str(a),'member':None,'origin':origin+'::'+r['path'],'error':'Found chart PAK without parent song.ini','code':'MISSING_METADATA'})
                elif p.suffix.lower() in ARCHIVES:
                    root=Path(tempfile.mkdtemp(dir=cache));extract_members(a,[r],root);scan(root.joinpath(*p.parts),origin+'::'+r['path'],depth+1)
            if len(items)==start:items.append({'path':str(a),'member':None,'origin':origin,'skip':'Archive contains no song.ini or chart PAK'})
        except ScanStopped:raise
        except Exception as e:items.append({'path':str(a),'member':None,'origin':origin,'error':str(e),'code':'ARCHIVE_ERROR'})
    if src.is_dir():walk(src)
    else:scan(src,str(src),0)
    stats['candidates']=sum(not x.get('skip') and not x.get('error') for x in items)
    notify('Discovery complete',src,True)
    return items
