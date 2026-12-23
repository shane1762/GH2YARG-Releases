"""Persistent, stat-invalidated destination index. Never trust unverified media."""
import configparser,json,os,sqlite3,threading,tempfile,unicodedata
from pathlib import Path
from collections import defaultdict
from archive_scan import ARCHIVES, discover, extract_members, safe_path

def key(artist,title):
    def norm(s):
        return ''.join(c for c in unicodedata.normalize('NFKC',str(s)).casefold() if c.isalnum())
    a,t=norm(artist or ''),norm(title or '')
    return (a,t) if a and t and a not in ('unknown','unknownartist') else None

def linked(p):
    try:return p.is_symlink() or bool(getattr(p.lstat(),'st_file_attributes',0)&1024)
    except OSError:return True

def signature(p):
    def stamp(f):
        if linked(f):raise ValueError('Linked input')
        s=f.stat();return [s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_ino]
    if p.is_file():return json.dumps(stamp(p))
    if linked(p):raise ValueError('Linked folder')
    return json.dumps([(x.name,stamp(x)) for x in sorted(p.iterdir()) if x.is_file() or linked(x)])

def parse_ini(raw,section):
    if len(raw)>1024*1024:raise ValueError('Oversized song metadata')
    try:s=raw.decode('utf-8-sig')
    except UnicodeDecodeError:s=raw.decode('cp1252')
    c=configparser.ConfigParser(interpolation=None,strict=True);c.read_string(s)
    if not c.has_section(section):return None
    x=c[section];a=x.get('artist');t=x.get('title' if section=='SongInfo' else 'name')
    return (a,t) if key(a,t) else None

def source_identity(item):
    """Read ONLY song.ini from an archive; leave banks and chart untouched."""
    if item.get('gh_orphan') or item.get('missing_ini') or item.get('container')=='SNG':return None
    p=Path(item['path'])
    try:
        if item['member']:
            rows=[r for r in item['members'] if r['path']==item['member']]
            if len(rows)!=1 or rows[0]['size']>1024*1024:return None
            with tempfile.TemporaryDirectory() as t:
                extract_members(p,rows,Path(t));return parse_ini(Path(t).joinpath(*safe_path(item['member']).parts).read_bytes(),'SongInfo')
        if p.stat().st_size>1024*1024:return None
        return parse_ini(p.read_bytes(),'SongInfo')
    except Exception:return None

def source_date(item):
    from chart_dates import gh_date
    from gh2yarg import source_metadata
    try:
        if item.get('gh_orphan') or item.get('missing_ini'):return {}
        p=Path(item['path'])
        if item['member']:
            rows=[r for r in item['members'] if r['path']==item['member'] and r['size']<=1024*1024]
            if len(rows)!=1:return {}
            with tempfile.TemporaryDirectory() as t:
                extract_members(p,rows,Path(t))
                return gh_date(source_metadata(Path(t).joinpath(*safe_path(item['member']).parts))[0])
        return gh_date(source_metadata(p)[0]) if p.stat().st_size<=1024*1024 else {}
    except Exception:return {}

def same_layout(matches,family='five'):
    from chart_dates import drum_family
    return [(p,v) for p,v in matches if drum_family(v)==family]

def current_matches(matches,incoming):
    from chart_dates import newer
    return [(p,v) for p,v in matches if not newer(incoming,v.get('chart_date'))]

def gh_match(index,k,incoming=None,family='five'):
    m=current_matches(same_layout(index.matches(k),family),incoming)
    return m[0] if m else (None,None)

class Index:
    def __init__(self,root,progress=None):
        self.root=Path(root).resolve();self.lock=threading.RLock();self.entries=defaultdict(list);self.records={};self.hits=0;self.misses=0
        ctl=self.root/'_GH2YARG';ctl.mkdir(parents=True,exist_ok=True)
        if linked(ctl):raise ValueError('Linked library control folder')
        self.db=None
        try:
            self.db=sqlite3.connect(ctl/'preflight-v26.sqlite3',check_same_thread=False,timeout=15)
            self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('CREATE TABLE IF NOT EXISTS entries(path TEXT PRIMARY KEY, sig TEXT, data TEXT)');self.db.commit()
        except sqlite3.Error:
            if self.db:self.db.close()
            self.db=None
        try:self.refresh(progress)
        except BaseException:self.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        with self.lock:
            if self.db:self.db.close();self.db=None
    def cached(self,p,sig):
        if not self.db:return None
        try:
            row=self.db.execute('SELECT data FROM entries WHERE path=? AND sig=?',(str(p),sig)).fetchone()
            return json.loads(row[0]) if row else None
        except (sqlite3.Error,ValueError):return None
    def save(self,p,sig,data):
        if self.db:
            try:self.db.execute('INSERT OR REPLACE INTO entries VALUES(?,?,?)',(str(p),sig,json.dumps(data,ensure_ascii=False)));self.db.commit()
            except sqlite3.Error:pass
    def inspect(self,p):
        sig=signature(p);d=self.cached(p,sig)
        if d is not None:self.hits+=1;return d
        self.misses+=1
        try:
            if p.is_dir():
                ini=p/'song.ini'
                if ini.stat().st_size>1024*1024:raise ValueError('Oversized metadata')
                ident=parse_ini(ini.read_bytes(),'song')
                if not ident:return []
                d=[{'identity':ident,'kind':'folder'}]
            elif p.suffix.lower()=='.sng':
                from sng_preview import preview
                with tempfile.TemporaryDirectory() as t:
                    meta,_,_=preview(p,Path(t));d=[{'identity':[meta['artist'],meta['title']],'kind':'sng'}]
            else:
                # ZIP/RAR/7z are stored archives, not necessarily playable in YARG.
                # Index their metadata, but do not suppress a playable conversion.
                d=[]
                with tempfile.TemporaryDirectory() as t:
                    for item in discover(p,self.root,Path(t)):
                        if item.get('member') and not item.get('error'):
                            rows=[r for r in item['members'] if r['path']==item['member'] and r['size']<=1024*1024]
                            if len(rows)!=1:continue
                            with tempfile.TemporaryDirectory() as w:
                                extract_members(Path(item['path']),rows,Path(w))
                                ident=parse_ini(Path(w).joinpath(*safe_path(item['member']).parts).read_bytes(),'song')
                                if ident:d.append({'identity':ident,'kind':'archive','member':item['member']})
            if signature(p)!=sig:raise ValueError('Library changed during indexing')
        except Exception:return []
        self.save(p,sig,d);return d
    def refresh(self,progress=None):
        stats={'folders':0,'files':0,'archives':0,'candidates':0}
        with self.lock:
            self.entries.clear();self.records.clear();seen=set()
            for base,dirs,files in os.walk(self.root,followlinks=False):
                p=Path(base);stats['folders']+=1;stats['files']+=len(files)
                if progress:progress('Checking existing library',stats,p)
                dirs[:]=[n for n in dirs if n.casefold()!='_gh2yarg' and not n.startswith('.gh2yarg-') and not linked(p/n)]
                candidates=([p] if 'song.ini' in files and not linked(p/'song.ini') else [])+[p/n for n in files if Path(n).suffix.lower() in ARCHIVES and not linked(p/n)]
                for f in candidates:
                    stats['candidates']+=1
                    if f.is_file():stats['archives']+=1
                    if progress:progress('Checking existing library',stats,f)
                    try:self.add(f);seen.add(str(f))
                    except (OSError,ValueError):pass
            if self.db:
                try:
                    for (p,) in self.db.execute('SELECT path FROM entries').fetchall():
                        if p not in seen:self.db.execute('DELETE FROM entries WHERE path=?',(p,))
                    self.db.commit()
                except sqlite3.Error:pass
    def add(self,p):
        p=Path(p)
        with self.lock:
            for old in self.records.get(p,[]):
                k=key(*old['identity'])
                if k:self.entries[k]=[x for x in self.entries[k] if x!=p]
            d=self.inspect(p);self.records[p]=d
            for x in d:
                k=key(*x['identity'])
                if k and p not in self.entries[k]:self.entries[k].append(p)
    def verify(self,p,k):
        with self.lock:return self._verify(p,k)
    def _verify(self,p,k):
        from song_audit import audit
        from duplicates import profile
        try:
            sig=signature(p)
            # Re-read cached records with current signature: moved, removed or edited songs cannot suppress import.
            d=self.cached(p,sig)
            if d is None:d=self.inspect(p)
            for row in d:
                if key(*row['identity'])!=k or row['kind']=='archive':continue
                if 'verified' not in row:
                    if row['kind']=='folder':
                        a=audit(p);pr=profile(p) if not a['issues'] else None
                    else:
                        from sng import extract
                        with tempfile.TemporaryDirectory() as t:
                            folder=extract(p,Path(t)).parent;a=audit(folder);pr=profile(folder) if not a['issues'] else None
                    if pr:pr['folder']=str(p)
                    if signature(p)!=sig:return None
                    row['verified']=bool(pr);row['profile']=pr
                    if pr:self.save(p,sig,d)
                if row['verified'] and signature(p)==sig:return row['profile']
        except Exception:pass
        return None
    def matches(self,k,exclude=()):
        if not k:return []
        excluded={Path(p) for p in exclude}
        with self.lock:
            return [(p,pr) for p in self.entries.get(k,[]) if p not in excluded and (pr:=self.verify(p,k)) is not None]
    def match(self,k):
        matches=self.matches(k);return matches[0] if matches else (None,None)
    def stored_archives(self,k):
        with self.lock:return [str(p) for p in self.entries.get(k,[]) if any(x['kind']=='archive' and key(*x['identity'])==k for x in self.records.get(p,[]))]

def coverage(profile):
    q=profile.get('quality',{});slots=set()
    for inst,x in q.get('instruments',{}).items():
        if x.get('state')=='unknown':return None
        for diff,n in x.get('counts',{}).items():
            if n>0:slots.add((inst,diff))
    return slots if q.get('coverage_slots') is not None else None

def differences(existing):
    q=existing.get('quality',{});out={'existing_coverage':q.get('coverage_slots'),'existing_drum_layout':existing.get('drum_layout'),'incoming_drum_layout':'Guitar Hero 5-lane (conversion target)','missing_instruments':q.get('missing_instruments',[])+q.get('empty_instruments',[]),'missing_difficulties':q.get('missing_difficulties',[])}
    out['drum_difference']=not str(out['existing_drum_layout']).startswith('Guitar Hero')
    return out

def can_replace(old,new):
    a,b=coverage(old),coverage(new)
    return (a is not None and b is not None and a<b
        and str(old.get('drum_layout','')).startswith('Guitar Hero')
        and str(new.get('drum_layout','')).startswith('Guitar Hero')
        and set(old['quality'].get('additional_tracks',[]))<=set(new['quality'].get('additional_tracks',[]))
        and {Path(k).stem for k in old.get('audio',{}) if not k.startswith(('preview.','crowd.'))}<={Path(k).stem for k in new.get('audio',{})}
        and new.get('integrity')=='verified')

def incoming_chart(item):
    """Compare authored chart coverage without decoding or extracting any audio."""
    from quality import partial_gh_profile
    try:
        if item.get('gh_orphan'):return None
        p=Path(item['path'])
        if item['member']:
            rows=[r for r in item['members'] if r['path']==item['member'] or r['path'].lower().endswith(('_song.pak.xen','_song.pak','_song.pab.xen','_song.pab'))]
            if sum(r['size'] for r in rows)>128*1024**2:return None
            with tempfile.TemporaryDirectory() as t:
                extract_members(p,rows,Path(t));return partial_gh_profile(Path(t).joinpath(*safe_path(item['member']).parts),item.get('origin',str(p)),'Chart-only duplicate comparison; audio not inspected')
        return partial_gh_profile(p,str(p),'Chart-only duplicate comparison; audio not inspected')
    except Exception:return None

