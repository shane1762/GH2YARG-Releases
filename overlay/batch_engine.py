"""GH2YARG v0.4: persistent, bounded, recoverable batch orchestration."""
from manifest_audio import audio_hashes
import argparse, configparser, csv, hashlib, json, os, re, shutil, sys, tempfile, threading, time, traceback, zipfile
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from collections import Counter
from pathlib import Path, PurePosixPath
from gh2yarg import convert_song, source_metadata, select_chart, chart_companion
VERSION='2.9'
from process_lock import OutputLock,wait_output_lock,BusyError
from selection import load_plan
from library_review import write_review
from quality import partial_gh_profile
from archive_scan import ARCHIVES, discover as discover_archives, extract_members, safe_path
from duplicates import profile, report as duplicate_report, indexed_profiles
from dlc_recovery import Index as RecoveryIndex, RecoveryFailure, identity
CONTROL='_GH2YARG'
ERROR_HELP={
 'INPUT_INI':'Check the source song.ini; a GHWTDE [SongInfo] section and checksum are required.',
 'MISSING_METADATA':'Check DLC recovery details. Restore the original song.ini or a matching backup; unidentified complete media is held for review.',
 'MISSING_CHART':'Check DLC recovery details; restore the original matching *_song.pak.xen if no verified donor exists.',
 'MISSING_AUDIO':'Check DLC recovery details; restore the listed original matching audio banks if no verified donor exists.',
 'ARCHIVE_ERROR':'Check that the ZIP/RAR/7z opens and is complete. Re-extract or obtain a fresh copy.',
 'UNSUPPORTED_CHART':'Keep the original package; send the error report and a sample for format support.',
 'UNSUPPORTED_AUDIO':'Keep the original audio banks; send the error report and sample for format support.',
 'VALIDATION_ERROR':'Output withheld. Review the chart/timing/lyric details before attempting to play.',
 'INSUFFICIENT_SPACE':'Free disk space on the destination drive, then resume. Existing conversions are preserved.',
 'OUTPUT_ERROR':'Check disk space, permissions and whether another application is using the output.',
 'OUTPUT_CORRUPT':'An existing conversion failed its hash check. A new verified copy is written separately.',
 'UNEXPECTED':'Send the error report and traceback for investigation.',
}
class Problem(Exception):
 def __init__(self,code,msg):super().__init__(msg);self.code=code
def atomic_json(path,obj):
 path=Path(path)
 fd,name=tempfile.mkstemp(prefix='.'+path.name+'-',suffix='.tmp',dir=path.parent)
 tmp=Path(name)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:
   json.dump(obj,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
  for attempt in range(10):
   try:tmp.replace(path);return
   except PermissionError:
    if attempt==9:raise
    time.sleep(.05)
 finally:tmp.unlink(missing_ok=True)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def safe_name(s):
 s=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',s).strip(' .')[:145].rstrip(' .')
 if not s:s='Unknown Song'
 if s.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:s='_'+s
 return s
def source_info(ini):
 try:c,_=source_metadata(ini)
 except Exception as e:raise Problem('INPUT_INI',str(e))
 if not c.has_section('SongInfo'):return None
 s=c['SongInfo'];key=s.get('checksum','').strip().lower()
 if not key:raise Problem('INPUT_INI','Missing song checksum')
 name=s.get('artist','Unknown')+' - '+s.get('title',key)
 files=[p for p in ini.parent.rglob('*') if p.is_file()]
 charts=[p for p in files if p.name.lower().endswith(('_song.pak.xen','_song.pak'))]
 try:selected=[select_chart(charts,key)]
 except ValueError as e:raise Problem('MISSING_CHART',str(e)) from e
 companion=chart_companion(selected[0])
 if companion:selected.append(companion)
 for i in range(1,4):
  banks=[p for p in files if p.name.lower() in {f'{key}_{i}.fsb.xen',f'a{key}_{i}.fsb.xen'}]
  if len(banks)!=1:raise Problem('MISSING_AUDIO',f'Expected one bank {i}; found {len(banks)}')
  selected.extend(banks)
 hashes=[sha(p) for p in selected]
 from chart_dates import gh_date
 declared=gh_date(c).get('date')
 fp=hashlib.sha256((''.join(hashes)+(('|chart_date='+declared) if declared else '')).encode()).hexdigest()
 return name,fp,sum(p.stat().st_size for p in selected)
def verify_existing(folder,fp):
 try:
  m=json.loads((folder/'gh2yarg_manifest.json').read_text(encoding='utf-8'))
  if m['source_fingerprint']!=fp:return False
  expected={'notes.mid':m['midi_sha256'],'song.ini':m['ini_sha256'],**audio_hashes(m)}
  full={'drums_1','drums_2','drums_3','drums_4','guitar','bass','vocals','song','crowd'}
  if set(m['audio_sha256'])!=full and not (m.get('audio_layout')=='backing_only' and set(m['audio_sha256'])==full-{'crowd'}):return False
  return all((folder/k).is_file() and sha(folder/k)==v for k,v in expected.items())
 except (OSError,ValueError,KeyError,TypeError):return False
def title_key(artist,title):
 from preflight_index import key
 return key(artist,title)
def index_titles(root):
 index={}
 for base,dirs,files in os.walk(root,followlinks=False):
  folder=Path(base)
  keep=[]
  for d in dirs:
   try:
    if d.casefold()!=CONTROL.casefold() and not d.startswith('.gh2yarg-') and not (folder/d).is_symlink() and not getattr((folder/d).lstat(),'st_file_attributes',0)&1024:keep.append(d)
   except OSError:pass
  dirs[:]=keep
  if 'song.ini' not in files or (folder/'song.ini').is_symlink():continue
  try:
   c=configparser.ConfigParser(interpolation=None);c.read(folder/'song.ini',encoding='utf-8-sig');sec=c['song']
   key=title_key(sec.get('artist'),sec.get('name'))
   if key:index.setdefault(key,[]).append(folder)
  except (OSError,ValueError,KeyError,configparser.Error):pass
 return index
def verified_title(candidates):
 from song_audit import audit
 for f in candidates:
  try:
   if f.is_symlink() or any(x.is_symlink() or getattr(x.lstat(),'st_file_attributes',0)&1024 for x in f.iterdir()):continue
   if (f/'gh2yarg_manifest.json').is_file():
    m=json.loads((f/'gh2yarg_manifest.json').read_text(encoding='utf-8'))
    if verify_existing(f,m['source_fingerprint']):return f
   elif not audit(f)['issues']:return f
  except (OSError,ValueError,KeyError,TypeError):continue
 return None
def classify(e,stage):
 if isinstance(e,Problem):return e.code
 if isinstance(e,OSError):return 'OUTPUT_ERROR' if stage in ('metadata','publish','validation') or e.errno in (13,28) else 'UNEXPECTED'
 return {'chart':'UNSUPPORTED_CHART','audio':'UNSUPPORTED_AUDIO','validation':'VALIDATION_ERROR','publish':'OUTPUT_ERROR','metadata':'OUTPUT_ERROR','archive':'ARCHIVE_ERROR'}.get(stage,'UNEXPECTED')
def safe_archive_members(z):
 seen=set()
 for i in z.infolist():
  name=i.filename.replace('\\','/')
  p=PurePosixPath(name)
  if p.is_absolute() or '..' in p.parts or any(':' in x or x.rstrip(' .')!=x for x in p.parts) or name.startswith('/'):raise Problem('ARCHIVE_ERROR','Unsafe ZIP path: '+i.filename)
  if not i.is_dir():
   key=str(p).casefold()
   if key in seen:raise Problem('ARCHIVE_ERROR','Duplicate case-insensitive ZIP member: '+i.filename)
   seen.add(key)
  if (i.external_attr>>16)&0o170000==0o120000:raise Problem('ARCHIVE_ERROR','ZIP contains symbolic link')
 return [i for i in z.infolist() if not i.is_dir()]
def extract_one(archive,member,temp):
 # Only extract the owning song subtree, not the whole archive.
 with zipfile.ZipFile(archive) as z:
  infos=safe_archive_members(z);root=PurePosixPath(member.replace('\\','/')).parent
  chosen=[]
  for i in infos:
   path=PurePosixPath(i.filename.replace('\\','/'))
   if path.is_relative_to(root):
    rel=path.relative_to(root)
    if rel.name.lower()=='song.ini' or rel.name.lower().endswith(('_song.pak.xen','.fsb.xen','.png','.jpg','.jpeg')):
     chosen.append((i,rel))
  if sum(i.file_size for i,r in chosen)>2*1024**3:raise Problem('ARCHIVE_ERROR','Song subtree exceeds 2 GiB extraction limit')
  for i,rel in chosen:
   dst=temp.joinpath(*rel.parts);dst.parent.mkdir(parents=True,exist_ok=True)
   with z.open(i) as f,dst.open('wb') as g:shutil.copyfileobj(f,g,1024*1024)
 return temp/PurePosixPath(member.replace('\\','/')).name
def discover(src,dst):
 items=[];loose_ini=[];loose_paks=[]
 if src.is_dir():
  for root,dirs,files in os.walk(src):
   p=Path(root);dirs[:]=sorted(d for d in dirs if not (p/d).resolve().is_relative_to(dst) and not (p/d).is_symlink() and not d.startswith('.gh2yarg-'))
   for f in sorted(files):
    a=p/f
    if a.is_symlink():continue
    if f.lower()=='song.ini':
     loose_ini.append(a.parent);items.append({'path':str(a),'member':None})
    elif f.lower().endswith('_song.pak.xen'):loose_paks.append(a)
    elif f.lower().endswith('.zip'):items.extend(scan_zip(a))
  parents=set(loose_ini)
  for a in loose_paks:
   if not any(p in parents for p in a.parents):
    items.append({'path':str(a),'member':None,'error':'Found chart PAK without a parent song.ini','code':'MISSING_METADATA'})
 else:items=scan_zip(src)
 return items
def scan_zip(p):
 try:
  with zipfile.ZipFile(p) as z:
   infos=safe_archive_members(z)
   names=[i.filename for i in infos if PurePosixPath(i.filename.replace('\\','/')).name.lower()=='song.ini']
   out=[{'path':str(p),'member':n} for n in names]
   parents={PurePosixPath(n.replace('\\','/')).parent for n in names}
   for i in infos:
    entry=PurePosixPath(i.filename.replace('\\','/'))
    if entry.name.lower().endswith('_song.pak.xen') and not any(x in parents for x in entry.parents):
     out.append({'path':str(p),'member':i.filename,'error':'Found chart PAK without a parent song.ini','code':'MISSING_METADATA'})
   return out or [{'path':str(p),'member':None,'skip':'ZIP contains no song.ini or chart PAK'}]
 except Exception as e:return [{'path':str(p),'member':None,'error':str(e)}]
def batch(src,dst,workers=0,status_path=None,stop_path=None,scan_only=False,plan_path=None,retry_report=None,replace_incomplete=False):
 from recovery import adaptive_workers
 auto_workers=not workers
 workers=adaptive_workers(workers)
 src=Path(src).resolve();dst=Path(dst).resolve()
 if not src.exists() or (src.is_file() and src.suffix.lower() not in ARCHIVES):raise ValueError('Select an existing folder, ZIP, RAR, 7z or SNG')
 if src==dst or src.is_relative_to(dst) or dst.is_relative_to(src):raise ValueError('Choose a separate destination outside the source folder and its parents')
 retry_targets=None
 if retry_report:
  if scan_only or plan_path:raise ValueError('Retry cannot be combined with scan-only or a preferred-version plan')
  previous=json.loads(Path(retry_report).read_text(encoding='utf-8-sig'))
  if Path(previous['source']).resolve()!=src or Path(previous['output']).resolve()!=dst or previous.get('scan_only'):raise ValueError('Retry report must match the selected original source and output')
  retry_targets={r['source'] for r in previous['results'] if r['status'] in ('failed','held')}
 plan=load_plan(plan_path,src) if not scan_only else {}
 preferred_events={};preferred_results={}
 dst.mkdir(parents=True,exist_ok=True);control=dst/CONTROL;control.mkdir(exist_ok=True)
 # Unique per-run reports preserve history. Exclusive lock prevents two batches publishing concurrently.
 # UI status is per request, never overwrite the active writer's shared status.
 request_status=Path(status_path) if status_path else None
 if request_status:request_status.parent.mkdir(parents=True,exist_ok=True)
 def waiting(elapsed):
  if request_status:atomic_json(request_status,{'version':VERSION,'phase':'waiting_lock','message':'Waiting for another library operation to finish; import will start automatically.','elapsed':elapsed,'total':0,'done':0,'counts':{},'active':{}})
 lock=wait_output_lock(control,stop_path,waiting if request_status else None)
 if lock is None:
  cancelled={'version':VERSION,'phase':'stopped','message':'Cancelled before accessing the library.','total':0,'done':0,'counts':{},'active':{}}
  if request_status:atomic_json(request_status,cancelled)
  else:
   # Preserve the CLI's stopped status only when no other writer owns it.
   try:cancel_lock=OutputLock(control).acquire()
   except BusyError:pass
   else:
    try:atomic_json(control/'status.json',cancelled)
    finally:cancel_lock.release()
  return []
 try:run=Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%d-%H%M%S')+'-',dir=control))
 except Exception:lock.release();raise
 status_path=Path(status_path) if status_path else control/'status.json';stop_path=Path(stop_path) if stop_path else run/'stop.request'
 status_path.parent.mkdir(parents=True,exist_ok=True)
 state_lock=threading.Lock(); reservations={}; title_reservations={}; title_index={}; outputs={}; names=set(); results=[]; active={}; total=0;started=time.monotonic()
 from preflight_index import Index as PreflightIndex, source_identity, differences, coverage, can_replace, incoming_chart, source_date, same_layout, current_matches, gh_match
 from scan_progress import ScanProgress,ScanStopped
 def scan_status(info):
  atomic_json(status_path,{'version':VERSION,'phase':'scanning','total':0,'done':0,'counts':{},'active':{},'scan':info,'elapsed':round(time.monotonic()-started,1),'report':str(run),'stop_path':str(stop_path)})
 progress=ScanProgress(scan_status,stop_path)
 try:
  progress('Preparing import',{'folders':0,'files':0,'archives':0,'candidates':0},dst,True)
  preflight=PreflightIndex(dst,progress=progress) if not scan_only else None
 except ScanStopped:
  atomic_json(status_path,{'version':VERSION,'phase':'stopped','total':0,'done':0,'counts':{},'active':{}});lock.release();return []
 except Exception:lock.release();raise
 # Fingerprint index retained in each verified output.
 for f in dst.iterdir():
  if not f.is_dir():continue
  names.add(f.name.casefold())
  try:
   m=json.loads((f/'gh2yarg_manifest.json').read_text(encoding='utf-8'));outputs.setdefault(m['source_fingerprint'],[]).append(f)
  except Exception:pass
 def status(phase='running',final=None):
  counts=dict(Counter(r['status'] for r in results));done=len(results);elapsed=time.monotonic()-started
  atomic_json(status_path,dict(version=VERSION,phase=phase,total=total,done=done,counts=counts,active=dict(active),elapsed=round(elapsed,1),eta=round(elapsed/done*max(0,total-done),1) if done else None,report=str(run),stop_path=str(stop_path),last={k:v for k,v in results[-1].items() if k not in ('profile','existing_profile','traceback')} if results else None,final=final))
 def record(r):
  results.append(r)
  if r['source'] in preferred_events:preferred_results[r['source']]=r;preferred_events[r['source']].set()
  with (run/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
  status()
 def reserve(name,fp):
  base=safe_name(name);candidate=base
  if candidate.casefold() in names:candidate=safe_name(base[:125]+' ['+fp[:10]+']')
  n=2
  while candidate.casefold() in names:candidate=safe_name(base[:115]+' ['+fp[:10]+'-'+str(n)+']');n+=1
  names.add(candidate.casefold());return dst/candidate
 def worker(idx,item):
  origin=item.get('origin',item['path']+('::'+item['member'] if item['member'] else ''))
  name=Path(item['path']).stem;stage='input';fp=None;owner=False;warnings=[];dest=None;key=None;title_owner=False;recovery=None;review_reason=None;upgrade_candidate=None;upgrade_profile=None;incoming_date=None
  start=time.monotonic()
  def setstage(s):
   nonlocal stage
   stage=s
   with state_lock:active[str(idx)]={'song':name,'stage':s}
  def result(status,**extra):return dict(index=idx,source=origin,song=name,status=status,stage=stage,seconds=round(time.monotonic()-start,2),title_key=list(key) if key else None,chart_date=incoming_date or {},**({'recovery':recovery} if recovery is not None else {}),**extra)
  def existing_title():
   nonlocal upgrade_candidate,upgrade_profile,incoming_date
   if not preflight or not key:return None
   matches=same_layout(preflight.matches(key))
   if matches and incoming_date is None:incoming_date=source_date(item)
   matches=current_matches(matches,incoming_date)
   upgrade_candidate=upgrade_profile=None
   if not matches:return None
   match,pr=matches[0]
   # A verified complete alternative always wins. Replacement is only for one loose five-lane song.
   if replace_incomplete and len(matches)==1 and match.is_dir() and str(pr.get('drum_layout','')).startswith('Guitar Hero') and coverage(pr) is not None and len(coverage(pr))<13:
    upgrade_candidate,upgrade_profile=match,pr;return None
   comp=differences(pr)
   if comp['missing_instruments'] or comp['missing_difficulties'] or comp['drum_difference']:
    incoming=incoming_chart(item)
    if incoming:
     comp['incoming_coverage']=incoming['quality']['coverage_slots']
     a,b=coverage(pr),coverage(incoming)
     comp['incoming_adds_coverage']=sorted([list(x) for x in b-a]) if a is not None and b is not None else []
   return result('excluded',reason='Already in library: matching artist and title; conversion skipped',output=str(match),already_in_library=True,existing_comparison=comp,existing_profile=pr)
  try:
   setstage('input')
   if item.get('error'):raise Problem(item.get('code','ARCHIVE_ERROR'),item['error'])
   if item.get('skip'):return result('skipped',reason=item['skip'])
   if preflight and not plan:
    ident=source_identity(item)
    if ident:
     name=' - '.join(ident);key=title_key(*ident);setstage('duplicate_preflight')
     prior=existing_title()
     if prior:return prior
   with tempfile.TemporaryDirectory(prefix='gh2yarg-source-') as t:
    ini=None if item.get('gh_orphan') else Path(item['path'])
    if item['member'] and ini is not None:
     setstage('archive');extract_members(ini,item['members'],Path(t));ini=Path(t).joinpath(*safe_path(item['member']).parts)
    setstage('preflight')
    def scan_failure(e):
     nonlocal name
     code=classify(e,stage);extra={}
     try:
      p=partial_gh_profile(ini,origin,str(e))
      if p:extra['profile']=p;name=p['artist']+' - '+p['title']
     except Exception:pass
     return result('failed',code=code,reason=str(e),action=ERROR_HELP.get(code,ERROR_HELP['UNEXPECTED']),traceback=traceback.format_exc(),fingerprint=fp,**extra)
    try:
     if ini is None:raise ValueError('Missing song.ini')
     c,_=source_metadata(ini)
     if c.has_section('SongInfo'):
      sec=c['SongInfo'];name=sec.get('artist','Unknown')+' - '+sec.get('title',ini.parent.name)
      key=title_key(sec.get('artist'),sec.get('title'))
    except Exception:pass
    try:
     if ini is None:raise Problem('MISSING_METADATA','Found GH media without a parent song.ini')
     info=source_info(ini)
     if info is not None and not identity(c):raise Problem('MISSING_METADATA','Missing reliable artist or title metadata')
    except Exception as original:
     if not scan_only:
      prior=existing_title()
      if prior:return prior
     setstage('DLC recovery')
     try:recovered=recovery_index.recover(item,ini,Path(t)/'dlc-recovery')
     except RecoveryFailure as e:
      recovery=e.details
      raise Problem(classify(original,'preflight'),str(original)+'; '+str(e)) from e
     if not recovered:
      if scan_only:return scan_failure(original)
      raise
     ini,recovery,review_reason=recovered
     c,_=source_metadata(ini);sec=c['SongInfo']
     name=sec.get('artist','Unknown')+' - '+sec.get('title',ini.parent.name)
     key=title_key(sec.get('artist'),sec.get('title'))
     info=source_info(ini)
    if info is None:
     try:
      native=profile(ini.parent);native['folder']=origin.rsplit('::',1)[0] if '::' in origin else str(ini.parent)
      name=native['artist']+' - '+native['title']
      return result('scanned' if scan_only else 'skipped',reason='Native YARG folder inventoried; not modified',profile=native)
     except Exception as e:return result('skipped',reason='Not GHWTDE or recognized YARG folder: '+str(e))
    from chart_dates import gh_date
    incoming_date=gh_date(c)
    name,fp,source_bytes=info
    if scan_only:
     # Use the same validator in a disposable scratch folder. No playable output
     # is published and the source/output song libraries remain untouched.
     with tempfile.TemporaryDirectory(prefix='gh2yarg-inspect-') as scratch:
      try:stats,out=convert_song(ini,Path(scratch),fingerprint=fp,stage_notify=setstage,hold_dir=Path(scratch)/'held' if recovery else None,recover_partial=bool(recovery),source_recovery=recovery,review_reason=review_reason)
      except Exception as e:return scan_failure(e)
      if stats.get('_held'):
       p=stats['_held']['profile'];p['folder']=origin;p['inspection']='validated scratch conversion; requires review'
       return result('scanned',fingerprint=fp,profile=p,warnings=stats['_held']['warnings'],reason=stats['_held']['reason'],validation=stats['_held']['validation'])
      v=json.loads((out/'validation_report.json').read_text(encoding='utf-8'))
      p=profile(out);p['folder']=origin;p['inspection']='validated scratch conversion; no persistent song'
      return result('scanned',fingerprint=fp,profile=p,warnings=v.get('warnings',[]),validation=v.get('source_timing',{}),reason='Inspection only; no song published')
    rule=plan.get(origin)
    if rule and rule['fingerprint']==fp:
     pref=rule['preferred'];event=preferred_events.get(pref['source'])
     if event is not None:
      setstage('preferred_check')
      event.wait()
      chosen=preferred_results.get(pref['source'],{})
      if chosen.get('status') in ('converted','warning','duplicate') and chosen.get('fingerprint')==pref['fingerprint']:
       return result('excluded',fingerprint=fp,reason='User-selected alternate; preferred version verified. Source unchanged.',preferred=pref['source'])
    setstage('duplicate_check')
    # Only reserve a fingerprint while its owner completes. If owner fails, another
    # equivalent source can retry. Never publish two identical jobs concurrently.
    while True:
     with state_lock:
      pending=reservations.get(fp)
      if pending is None:reservations[fp]=threading.Event();owner=True;existing=list(outputs.get(fp,[]));break
     pending.wait()
    for f in existing:
     if verify_existing(f,fp):return result('duplicate',fingerprint=fp,output=str(f),reason='Identical source and verified output already exist',already_in_library=True,profile=profile(f))
     warnings.append('Existing output failed integrity verification: '+str(f)+'; move the damaged old folder out of your YARG library after checking the replacement.')
    if key:
     while True:
      with state_lock:
       pending=title_reservations.get(key)
       if pending is None:title_reservations[key]=threading.Event();title_owner=True;matches=list(title_index.get(key,[]));break
      pending.wait()
     prior=existing_title()
     if prior:return prior
    needed=max(64*1024**2,int(source_bytes*1.25))
    if shutil.disk_usage(dst).free<needed:
     stop_path.touch();raise Problem('INSUFFICIENT_SPACE',f'Less than {needed//1024**2} MiB free for this song; stopping after active jobs')
    with state_lock:dest=reserve(name,fp)
    if upgrade_candidate is not None:
     stage_root=run/'replacement-stage';stage_root.mkdir(exist_ok=True);dest=stage_root/dest.name
    else:stage_root=dst
    stats,out=convert_song(ini,stage_root,destination=dest,fingerprint=fp,stage_notify=setstage,hold_dir=run/'held',recover_partial=True,source_recovery=recovery,review_reason=review_reason)
    if stats.get('_held'):
     return result('held',fingerprint=fp,held_path=str(out),**stats['_held'])
    if upgrade_candidate is not None:
     newprof=profile(out);oldprof=preflight.verify(upgrade_candidate,key)
     if oldprof is None or not can_replace(oldprof,newprof):
      shutil.rmtree(out)
      return result('excluded',reason='Existing version retained: incoming chart is not a verified strict coverage improvement with compatible drums/stems',output=str(upgrade_candidate),already_in_library=True,existing_comparison=differences(upgrade_profile),incoming_coverage=newprof['quality']['coverage_slots'])
     from library_ops import Vault
     try:
      vault=Vault(dst);tx=vault.replace_incomplete(upgrade_candidate,out)
     except Exception as e:
      held=run/'held';held.mkdir(exist_ok=True)
      target=held/(safe_name(name)+'-'+fp[:12]+'.zip')
      with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_STORED) as z:
       for f in out.iterdir():z.write(f,f.name)
      shutil.rmtree(out)
      return result('held',reason='More complete version found; replacement deferred: '+str(e),held_path=str(target),output=str(upgrade_candidate),existing_comparison=differences(oldprof))
     shutil.rmtree(out);out=upgrade_candidate;warnings.append('Replaced incomplete song; original retained in maintenance vault: '+tx)
    v=json.loads((out/'validation_report.json').read_text(encoding='utf-8'))
    warnings.extend(v.get('warnings',[]))
    archived=preflight.stored_archives(key) if key else []
    if archived:warnings.append('Matching stored archive(s) found; converted playable folder because ZIP/RAR/7z are not assumed playable: '+', '.join(archived))
    with state_lock:
     outputs.setdefault(fp,[]).append(out)
     if key:title_index.setdefault(key,[]).append(out)
     if preflight:preflight.add(out)
    return result('warning' if warnings else 'converted',fingerprint=fp,output=str(out),warnings=warnings,validation=v.get('source_timing',{}),profile=profile(out),repairs=[w for w in warnings if 'trimmed' in w or 'integrity' in w or 'Repaired' in w],**({'code':'OUTPUT_CORRUPT','action':ERROR_HELP['OUTPUT_CORRUPT']} if any('failed integrity' in w for w in warnings) else {}))
  except Exception as e:
   code=classify(e,stage)
   return result('failed',code=code,reason=str(e) or type(e).__name__,action=ERROR_HELP.get(code,ERROR_HELP['UNEXPECTED']),traceback=traceback.format_exc(),fingerprint=fp)
  finally:
   with state_lock:
    if owner:reservations.pop(fp).set()
    if title_owner:title_reservations.pop(key).set()
    active.pop(str(idx),None)
 try:
  cache=tempfile.TemporaryDirectory(prefix='gh2yarg-archives-');progress('Searching source folders',{'folders':0,'files':0,'archives':0,'candidates':0},src,True);items=discover_archives(src,dst,cache.name,gh_recovery=True,progress=progress);progress('Preparing conversion queue',{k:progress.info.get(k,0) for k in ('folders','files','archives','candidates')},src,True);recovery_index=RecoveryIndex(items)
  def origin(i):return i.get('origin',i['path']+('::'+i['member'] if i['member'] else ''))
  missing_retry=[]
  if retry_targets is not None:
   missing_retry=sorted(retry_targets-{origin(i) for i in items})
   items=[i for i in items if origin(i) in retry_targets]
  available={i.get('origin',i['path']) for i in items}
  preferred_events={v['preferred']['source']:threading.Event() for v in plan.values() if v['preferred']['source'] in available}
  items.sort(key=lambda i:0 if i.get('origin',i['path']) in preferred_events else 1)
  total=len(items);status()
  with ThreadPoolExecutor(max_workers=max(1,min(4,int(workers)))) as pool:
   pending={};iterator=iter(enumerate(items,1));exhausted=False
   def fill():
    nonlocal exhausted
    while len(pending)<(min(workers,adaptive_workers(0)) if auto_workers else workers) and not exhausted and not stop_path.exists():
     try:i,item=next(iterator)
     except StopIteration:exhausted=True;break
     future=pool.submit(worker,i,item);pending[future]=i
   fill()
   while pending:
    ready,_=wait(pending,timeout=.5,return_when=FIRST_COMPLETED)
    for f in ready:pending.pop(f);record(f.result())
    if not ready:status('stopping' if stop_path.exists() else 'running')
    fill()
  # All completed songs are committed. Pending songs are rediscovered on next run.
  phase='stopped' if stop_path.exists() and len(results)<total else 'finished'
  final_clock=[0,'']
  def final_progress(stage,done=0,total_steps=None,current=''):
   now=time.monotonic()
   if stage!=final_clock[1] or now-final_clock[0]>=.8:
    final_clock[:]=[now,stage];status('finalizing',dict(stage=stage,done=done,total=total_steps,current=current))
  final_progress('Saving conversion results')
  # A complete version later in the batch wins over a held alternate.
  for i,r in enumerate(results,1):
   if not scan_only and r['status'] in ('held','failed') and r.get('title_key'):
    final_progress('Reconciling held or failed songs',i,len(results),r['song'])
    match,pr=gh_match(preflight,tuple(r['title_key']),r.get('chart_date'))
    if match and not replace_incomplete:r.update(status='excluded',reason='Same artist and song title already in library; source unchanged'+('; review archive retained' if r.get('held_path') else ''),output=str(match),already_in_library=True,existing_comparison=differences(pr),existing_profile=pr)
  results.sort(key=lambda r:r['status']=='held')
  # Final JSON is authoritative after reconciliation.
  doc={'version':VERSION,'scan_only':scan_only,'source':str(src),'output':str(dst),'total':total,'completed':len(results),'phase':phase,'counts':dict(Counter(r['status'] for r in results)),'results':results,'preflight':{'cache_hits':preflight.hits,'cache_misses':preflight.misses,'already_in_library':sum(bool(r.get('already_in_library')) for r in results)} if preflight else {}}
  if retry_targets is not None:doc.update(retry_of=str(Path(retry_report).resolve()),retry_missing=missing_retry)
  atomic_json(run/'report.json',dict(doc,phase='finalizing'))
  final_progress('Writing conversion CSV')
  with (run/'report.csv').open('w',encoding='utf-8-sig',newline='') as f:
   fields=['index','song','status','code','stage','reason','action','source','output','held_path','seconds','warnings','coverage','missing_instruments','missing_difficulties','quality_issues','recovery_missing','recovery_repairs']
   w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader()
   for r in results:
    q=r.get('profile',{}).get('quality',{})
    row={**r,'warnings':' | '.join(r.get('warnings',[])),'coverage':q.get('coverage_slots'),'missing_instruments':', '.join(q.get('missing_instruments',[])+q.get('empty_instruments',[])),'missing_difficulties':', '.join(q.get('missing_difficulties',[])),'quality_issues':' | '.join(q.get('technical_issues',[])),'recovery_missing':', '.join(r.get('recovery',{}).get('missing',[])),'recovery_repairs':' | '.join(r.get('recovery',{}).get('repairs',[]))}
    w.writerow({k:(chr(39)+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in row.items()})
  report_warnings=[]
  try:
   final_progress('Checking alternate versions')
   groups=duplicate_report(results,dst,run,scan_existing=scan_only,existing_profiles=indexed_profiles(results,preflight,final_progress),progress=final_progress)
   final_progress('Building library review')
   write_review(run,doc,groups)
  except Exception as e:
   report_warnings.append('Optional duplicate/review report: '+str(e))
  final_progress('Cleaning temporary archive files')
  try:cache.cleanup()
  except OSError as e:report_warnings.append('Temporary file cleanup: '+str(e))
  final_progress('Publishing final reports')
  if report_warnings:doc['report_warnings']=report_warnings
  atomic_json(run/'report.json',doc)
  atomic_json(run/'results_ui.json',{'results':[{k:v for k,v in r.items() if k not in ('profile','existing_profile','traceback')} for r in results]})
  atomic_json(control/'latest_report.json',{'report':str(run/'report.json'),'csv':str(run/'report.csv'),'phase':phase,'review':str(run/'library.html')})
  status(phase,dict(warnings=report_warnings))
  return results
 except ScanStopped:
  status('stopped');return []
 finally:
  if 'preflight' in locals() and preflight:preflight.close()
  lock.release()
  if 'cache' in locals():
   try:cache.cleanup()
   except OSError:pass
def main():
 p=argparse.ArgumentParser();p.add_argument('source',nargs='?');p.add_argument('output',nargs='?');p.add_argument('--workers',type=int,default=0);p.add_argument('--request');p.add_argument('--scan-only',action='store_true');p.add_argument('--plan');p.add_argument('--retry-report');p.add_argument('--replace-incomplete',action='store_true');a=p.parse_args()
 try:
  if a.request:
   r=json.loads(Path(a.request).read_text(encoding='utf-8-sig'));results=batch(r['source'],r['output'],r.get('workers',0),r.get('status_path'),r.get('stop_path'),r.get('scan_only',False),r.get('plan_path'),r.get('retry_report'),r.get('replace_incomplete',False))
  else:results=batch(a.source,a.output,a.workers,scan_only=a.scan_only,plan_path=a.plan,retry_report=a.retry_report,replace_incomplete=a.replace_incomplete)
  print(Counter(x['status'] for x in results))
  return 1 if any(x['status']=='failed' for x in results) else 0
 except Exception as e:
  print(traceback.format_exc(),file=sys.stderr)
  if a.request:
   try:atomic_json(Path(r['status_path']),{'phase':'fatal','message':str(e)})
   except Exception:pass
  return 2
if __name__=='__main__':raise SystemExit(main())

