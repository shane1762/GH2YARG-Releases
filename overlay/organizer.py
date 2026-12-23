"""Copy-only YARG library organizer, audit and manifest-backed repair workflow."""
import argparse,configparser,csv,json,os,re,shutil,sys,tempfile,time,traceback
from pathlib import Path
from collections import Counter
from archive_scan import discover,extract_members,safe_path,ARCHIVES
from batch_engine import safe_name,atomic_json
from song_audit import audit,metadata,sha,expected_hashes,AUDIO_EXT
from midi_tools import transform
from duplicates import profile,report as duplicate_report
from library_review import write_review
VERSION='2.9'
from process_lock import OutputLock,wait_output_lock,BusyError
FIELDS={'artist','album','genre','year','charter','icon','name'}
def validate_options(group,drums,edits):
    if group not in ('artist','album','flat'):raise ValueError('Invalid organizer grouping')
    if drums not in ('keep','four','five'):raise ValueError('Invalid drum target')
    if not isinstance(edits,dict) or set(edits)-FIELDS:raise ValueError('Unsupported metadata fields')
    for k,v in edits.items():
        if not isinstance(v,str) or not v.strip() or '\n' in v or '\r' in v or '\0' in v or len(v)>512:raise ValueError('Invalid metadata: '+k)
        if k=='year' and not re.fullmatch(r'\d{4}',v):raise ValueError('Year must contain four digits')
def index_reference(roots,dst,progress=None):
    found={};stats={'folders':0,'files':0,'archives':0,'candidates':0}
    for root in roots:
        if not root or not root.is_dir():continue
        for p,dirs,files in os.walk(root):
            folder=Path(p);stats['folders']+=1;stats['files']+=len(files)
            if progress:progress('Indexing repair references',stats,folder)
            dirs[:]=[d for d in dirs if d!='_GH2YARG' and not (folder/d).is_symlink() and not (folder/d).resolve().is_relative_to(dst)]
            for n in files:
                f=folder/n
                if f.is_symlink():continue
                if n.lower() in ('song.ini','notes.mid','notes.chart') or f.suffix.lower() in AUDIO_EXT:found.setdefault(n.casefold(),[]).append(f)
    return found
def repair_hashes(stage,expected,refs,cache):
    fixes=[]
    for n,h in expected.items():
        p=stage/n
        if p.is_file() and sha(p)==h:continue
        for candidate in refs.get(n.casefold(),[]):
            if candidate.is_symlink() or not candidate.is_file():continue
            try:
                stamp=(str(candidate),candidate.stat().st_mtime_ns,candidate.stat().st_size)
                if stamp not in cache:cache[stamp]=sha(candidate)
                if cache[stamp]!=h:continue
                shutil.copyfile(candidate,p)
                if sha(p)!=h:raise ValueError('Backup changed while copying')
                fixes.append(f'Recovered {n} from verified backup: {candidate}')
                break
            except OSError:continue
    return fixes
def recover_metadata(stage,refs):
    # No manifest: only recover metadata when all chart/audio bytes exactly
    # match a unique metadata file from a duplicate in the source/backup.
    try:metadata(stage/'song.ini');return []
    except Exception:pass
    media={p.name:sha(p) for p in stage.iterdir() if p.is_file() and (p.name.lower() in ('notes.mid','notes.chart') or p.suffix.lower() in AUDIO_EXT)}
    if not any(n.lower() in ('notes.mid','notes.chart') for n in media) or not any(Path(n).suffix.lower() in AUDIO_EXT for n in media):return []
    candidates={}
    for candidate in refs.get('song.ini',[]):
        try:
            if candidate.is_symlink():continue
            metadata(candidate)
            other={p.name for p in candidate.parent.iterdir() if p.is_file() and (p.name.lower() in ('notes.mid','notes.chart') or p.suffix.lower() in AUDIO_EXT)}
            if set(media)!=other:continue
            if all(not (candidate.parent/n).is_symlink() and sha(candidate.parent/n)==h for n,h in media.items()):candidates[sha(candidate)]=candidate
        except Exception:continue
    if len(candidates)!=1:return []
    candidate=next(iter(candidates.values()));shutil.copyfile(candidate,stage/'song.ini')
    return ['Recovered metadata from unique byte-identical chart/audio duplicate: '+str(candidate)]
def copy_clean(src,stage):
    if any(p.is_symlink() for p in src.rglob('*')):raise ValueError('Song folder contains symbolic links; refused to copy')
    # Copy contents, preserving all media and other companion files.
    for f in src.iterdir():
        if f.is_dir():
            if f.name=='_GH2YARG':continue
            # Song folders should not contain other songs.
            if any(f.rglob('song.ini')):raise ValueError('Nested song inside song folder; separate before organizing')
            shutil.copytree(f,stage/f.name)
        elif f.is_file():shutil.copy2(f,stage/f.name)
def content_hashes(folder):
    return {p.name:sha(p) for p in sorted(folder.iterdir()) if p.is_file() and (p.name.lower() in ('song.ini','notes.mid','notes.chart') or p.suffix.lower() in AUDIO_EXT)}
def dest_folder(dst,sec,group):
    artist=safe_name(sec.get('artist','Unknown'));title=safe_name(sec.get('name','Unknown'))
    root=dst/artist if group in ('artist','album') else dst
    if group=='album':root=root/safe_name(sec.get('album') or 'Unknown Album')
    return root/safe_name(artist+' - '+title)
def ancillary_hashes(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file() and not p.is_symlink() and not (p.parent==folder and (p.name.startswith('source_') or p.name in ('gh2yarg_organized.json','gh2yarg_manifest.json','validation_report.json','conversion_report.json') or p.name in ('song.ini','notes.mid','notes.chart') or p.suffix.lower() in AUDIO_EXT))}
def publish_copy(stage,destination,hashes):
    import hashlib
    fp=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    base=destination;counter=1
    while destination.exists():
        try:
            if destination.is_dir() and not destination.is_symlink() and content_hashes(destination)==hashes and ancillary_hashes(destination)==ancillary_hashes(stage):return destination,True
        except OSError:pass
        counter+=1;destination=base.with_name(safe_name(base.name[:115]+f' [{fp[:10]}'+(f'-{counter}' if counter>2 else '')+']'))
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage.rename(destination);return destination,False
def run(source,output,*,scan_only=False,group='artist',drums='keep',edits=None,backup=None,status_path=None,stop_path=None,origin_override=None,library_index=None,exclude_title=False):
    src=Path(source).resolve();dst=Path(output).resolve();edits=edits or {};validate_options(group,drums,edits)
    if not src.exists() or (src.is_file() and src.suffix.lower() not in ARCHIVES):raise ValueError('Select a folder or supported archive')
    if src==dst or src.is_relative_to(dst) or dst.is_relative_to(src):raise ValueError('Choose a separate output directory outside the source')
    ref=Path(backup).resolve() if backup else None
    if ref and not ref.is_dir():raise ValueError('Backup must be an existing folder')
    dst.mkdir(parents=True,exist_ok=True);control=dst/'_GH2YARG';control.mkdir(exist_ok=True)
    request_status=Path(status_path) if status_path else None
    if request_status:request_status.parent.mkdir(parents=True,exist_ok=True)
    def waiting(elapsed):
        if request_status:atomic_json(request_status,{'version':VERSION,'phase':'waiting_lock','message':'Waiting for another library operation to finish; import will start automatically.','elapsed':elapsed,'total':0,'done':0,'counts':{},'active':{}})
    # Background monitor calls must remain nonblocking; its queue retries BusyError.
    lock=OutputLock(control).acquire() if origin_override is not None else wait_output_lock(control,stop_path,waiting if request_status else None)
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
    status_file=Path(status_path) if status_path else control/'status.json'
    stop=Path(stop_path) if stop_path else run/'stop.request'
    status_file.parent.mkdir(parents=True,exist_ok=True)
    results=[];active={};total=0
    def state(phase,final=None):
        atomic_json(status_file,{'version':VERSION,'phase':phase,'total':total,'done':len(results),'counts':dict(Counter(x['status'] for x in results)),'active':active,'report':str(run),'eta':None,'final':final})
    def record(r):
        results.append(r)
        with (run/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        state('running')
    from scan_progress import ScanProgress,ScanStopped
    started=time.monotonic()
    def scan_status(info):atomic_json(status_file,{'version':VERSION,'phase':'scanning','total':0,'done':0,'counts':{},'active':{},'scan':info,'elapsed':round(time.monotonic()-started,1),'report':str(run),'eta':None})
    progress=ScanProgress(scan_status,stop)
    try:
        progress('Indexing repair references',{'folders':0,'files':0,'archives':0,'candidates':0},src,True);roots=[src if src.is_dir() else None,ref];refs=index_reference(roots,dst,progress);cache={}
        with tempfile.TemporaryDirectory(prefix='gh2yarg-archive-') as ar:
            items=discover(src,dst,ar,native_orphans=True,progress=progress);total=len(items);state('running')
            for i,item in enumerate(items,1):
                if stop.exists():break
                origin=origin_override or item.get('origin',item['path']);row={'index':i,'source':origin,'song':Path(item.get('member') or item['path']).parent.name,'stage':'audit'}
                active[str(i)]={'song':row['song'],'stage':'audit'};state('running')
                try:
                    if item.get('error'):raise ValueError(item['error'])
                    if item.get('skip'):row.update(status='skipped',reason=item['skip'])
                    else:
                        with tempfile.TemporaryDirectory(prefix='gh2yarg-source-') as temp:
                            if item['member']:
                                extract_members(Path(item['path']),item['members'],Path(temp));srcfolder=Path(temp).joinpath(*safe_path(item['member']).parts).parent
                            else:srcfolder=Path(item['path']).parent
                            # Native organizer only; GHWTDE uses existing converter workflow.
                            if (srcfolder/'song.ini').is_file():
                                cfg=configparser.ConfigParser(interpolation=None,strict=False)
                                try:cfg.read(srcfolder/'song.ini',encoding='utf-8-sig')
                                except Exception:pass
                                if cfg.has_section('SongInfo'):row.update(status='skipped',reason='GHWTDE source: convert first, then organize the YARG output')
                            if 'status' not in row:
                                with tempfile.TemporaryDirectory(prefix='.gh2yarg-organizer-',dir=None if scan_only else dst.parent) as work:
                                    stage=Path(work)/'song';stage.mkdir();copy_clean(srcfolder,stage)
                                    fixes=[];expected={}
                                    try:expected=expected_hashes(stage)
                                    except Exception:pass
                                    fixes+=repair_hashes(stage,expected,refs,cache)
                                    if 'song.ini' not in expected:fixes+=recover_metadata(stage,refs)
                                    a=audit(stage);row['audit']=a;row['repairs']=fixes;row['warnings']=a['warnings']
                                    m=a['metadata'];row['song']=m.get('artist','Unknown')+' - '+m.get('name',row['song'])
                                    if a['issues']:
                                        row.update(status='failed',code='CORRUPT_YARG',reason='; '.join(x['file']+': '+x['detail'] for x in a['issues']),action='Restore the exact source or provide a backup matching its recorded hashes. No incomplete output published.')
                                    else:
                                        c,meta_fixes=metadata(stage/'song.ini');sec=c['song'];fixes+=meta_fixes
                                        changes={k:{'before':sec.get(k,''),'after':v} for k,v in edits.items() if sec.get(k,'')!=v}
                                        for k,v in edits.items():sec[k]=v
                                        drum_result={'changed':False}
                                        if drums!='keep':
                                            if (stage/'notes.mid').is_file():drum_result=transform(stage/'notes.mid',sec,drums)
                                            else:row['warnings'].append('Drum conversion requires notes.mid; .chart kept unchanged')
                                        row['drums']=drum_result;row['metadata_changes']=changes
                                        if drum_result.get('changed'):
                                            for tr in drum_result.get('tracks',[]):
                                                if tr['overlap_lengths_clipped']:row['warnings'].append(f"{tr['overlap_lengths_clipped']} remapped drum note lengths clipped to avoid overlaps")
                                                if tr['dropped_collisions']:row['warnings'].append(f"{tr['dropped_collisions']} simultaneous drum hits could not fit target layout and were omitted")
                                            if drum_result.get('lossy'):row['warnings'].append('Drum layout is lossy; original source retained')
                                            if drum_result['source'] in ('four','four-inferred') and drum_result['target']=='five':row['warnings'].append('Standard four-lane source has no independent orange cymbal notes; these cannot be reconstructed')
                                        if meta_fixes or changes or drum_result.get('changed'):
                                            with (stage/'song.ini').open('w',encoding='utf-8',newline='\n') as f:c.write(f)
                                        # Keep prior provenance, but do not advertise old conversion hashes
                                        # or old chart statistics as validation of edited chart.
                                        for n in ('gh2yarg_manifest.json','validation_report.json','conversion_report.json','gh2yarg_organized.json'):
                                            p=stage/n
                                            if p.is_file():
                                                q=stage/('source_'+n);j=1
                                                while q.exists():j+=1;q=stage/(f'source_{j}_'+n)
                                                p.rename(q)
                                        hashes=content_hashes(stage)
                                        atomic_json(stage/'gh2yarg_organized.json',{'schema':1,'hashes':hashes,'source':origin,'group':group,'metadata_changes':changes,'drums':drum_result,'repairs':fixes})
                                        # All audio bytes are unchanged relative to the verified staged audio;
                                        # re-read chart and metadata after transformations.
                                        from midi_tools import read
                                        if (stage/'notes.mid').is_file():read(stage/'notes.mid')
                                        metadata(stage/'song.ini')
                                        p=profile(stage);p['integrity']='verified';p['quality']['integrity']='verified'
                                        p['audio_audit']=a['audio'];row['profile']=p
                                        target=dest_folder(dst,sec,group)
                                        if not target.resolve().is_relative_to(dst) or any(p.is_symlink() for p in target.parents if p.is_relative_to(dst)):raise ValueError('Output artist/album path resolves outside destination or uses a link')
                                        if scan_only:
                                            p['folder']=origin;row.update(status='scanned',reason='Audit/preview only; no song published',planned_output=str(target))
                                        else:
                                            if exclude_title:
                                                from batch_engine import index_titles,title_key,verified_title
                                                key=title_key(sec.get('artist'),sec.get('name'))
                                                prior=verified_title(index_titles(dst).get(key,[]))
                                                if prior:
                                                    p['folder']=str(prior);row.update(status='excluded',reason='Same artist and song title already present in library',output=str(prior))
                                                    continue
                                            match=library_index.find(stage,hashes) if library_index else None
                                            out,duplicate=(match,True) if match else publish_copy(stage,target,hashes)
                                            if library_index:library_index.add(out)
                                            p['folder']=str(out);row['output']=str(out)
                                            row['status']='duplicate' if duplicate else 'repaired' if fixes else 'organized'
                except Exception as e:row.update(status='failed',code='ORGANIZER_ERROR',reason=str(e),traceback=traceback.format_exc())
                finally:active.pop(str(i),None);record(row)
        phase='stopped' if stop.exists() and len(results)<total else 'finished'
        doc={'version':VERSION,'source':str(src),'output':str(dst),'scan_only':scan_only,'operation':'organize','phase':phase,'total':total,'counts':dict(Counter(x['status'] for x in results)),'results':results}
        clock=[0,'']
        def final_progress(stage,done=0,total_steps=None,current=''):
            now=time.monotonic()
            if stage!=clock[1] or now-clock[0]>=.8:
                clock[:]=[now,stage];state('finalizing',dict(stage=stage,done=done,total=total_steps,current=current))
        final_progress('Writing conversion reports')
        atomic_json(run/'report.json',dict(doc,phase='finalizing'))
        warnings=[]
        try:
            groups=duplicate_report(results,dst,run,scan_existing=library_index is None,progress=final_progress)
            final_progress('Building library review');write_review(run,doc,groups)
        except Exception as e:warnings.append('Optional duplicate/review report: '+str(e))
        final_progress('Writing conversion CSV')
        with (run/'report.csv').open('w',encoding='utf-8-sig',newline='') as f:
            keys=['song','status','code','source','output','planned_output','reason','repairs','warnings','metadata_changes','drums'];w=csv.DictWriter(f,keys,extrasaction='ignore');w.writeheader()
            for r in results:
                row={k:json.dumps(r[k],ensure_ascii=False) if isinstance(r.get(k),(list,dict)) else str(r.get(k,'')) for k in keys}
                w.writerow({k:("'"+v if v.startswith(('=','+','-','@','\t','\r')) else v) for k,v in row.items()})
        if warnings:doc['report_warnings']=warnings
        final_progress('Publishing final reports')
        atomic_json(run/'report.json',doc)
        atomic_json(run/'results_ui.json',{'results':[{k:v for k,v in r.items() if k not in ('profile','existing_profile','traceback')} for r in results]})
        atomic_json(control/'latest_report.json',{'report':str(run/'report.json'),'csv':str(run/'report.csv'),'review':str(run/'library.html'),'phase':phase});state(phase,dict(warnings=warnings))
        return results
    except ScanStopped:state('stopped');return []
    finally:lock.release()
def main():
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);a=p.parse_args();req={}
    try:
        req=json.loads(Path(a.request).read_text(encoding='utf-8-sig'))
        r=run(req['source'],req['output'],scan_only=req.get('scan_only',False),group=req.get('group','artist'),drums=req.get('drums','keep'),edits=req.get('edits'),backup=req.get('backup'),status_path=req.get('status_path'),stop_path=req.get('stop_path'))
        return 1 if any(x['status']=='failed' for x in r) else 0
    except Exception as e:
        print(traceback.format_exc(),file=sys.stderr)
        if req.get('status_path'):atomic_json(Path(req['status_path']),{'phase':'fatal','message':str(e)})
        return 2
if __name__=='__main__':raise SystemExit(main())

