"""Reader for GH5/WoR big-endian compiled NOTE tables, adapted to the WT interface."""
import struct
class NoteChart:
    def __init__(self,b,name,strings):
        from gh2yarg import qbkey
        self.name=name;self.data={};self.warnings=['GH5/WoR compiled NOTE chart'];self.review_reasons=[];self.bad_lyrics=0
        if len(b)<28:raise ValueError('Truncated NOTE header')
        game,key,count,typ=struct.unpack_from('>4I',b)
        if game not in (0x40a000d2,0x40c001a3) or key!=qbkey(name) or typ!=qbkey('note') or count>1024:raise ValueError('Invalid GH5/WoR NOTE header or checksum')
        ids={}
        for instrument,stem,star in [('guitar','song_',''),('bass','song_rhythm_','rhythm_'),('drums','song_drum_','drum_')]:
            for d in ('easy','medium','hard','expert'):
                ids[qbkey(instrument+d+'instrument')]=(stem+d,'instrument')
                ids[qbkey(instrument+d)]=(stem+d,'instrument')
                ids[qbkey(instrument+d+'starpower')]=(star+d+'_star','star')
                ids[qbkey(instrument+d+'tapping')]=(star+d+'_tapping','tap')
                # Some toolchains use singular drum.
                if instrument=='drums':
                    for suffix,target,kind in [('instrument',stem+d,'instrument'),('',stem+d,'instrument'),('starpower',star+d+'_star','star')]:ids[qbkey('drum'+d+suffix)]=(target,kind)
        ids.update({qbkey(a):(c,d) for a,c,d in [('fretbar','fretbars','bars'),('timesig','timesig','sig'),('guitarmarkers','guitar_markers','marker'),('vocals','song_vocals','vocals'),('vocalphrase','vocals_phrases','phrase'),('vocallyrics','lyrics','lyrics')]})
        formats={'bars':('gh5_fretbar_note',4),'sig':('gh5_timesig_note',6),'star':('gh5_star_note',6),'tap':('gh5_tapping_note',8),'vocals':('gh5_vocal_note',7),'phrase':('gh5_vocal_phrase',4)}
        p=28;seen=set();dynamics=False
        for _ in range(count):
            if p+16>len(b):raise ValueError('Truncated NOTE entry header')
            ident,n,t,size=struct.unpack_from('>4I',b,p);p+=16
            if ident in seen or size==0 or n>(len(b)-p)//size:raise ValueError('Invalid NOTE entry extent or duplicate ID')
            seen.add(ident);end=p+n*size
            if ident not in ids:
                if n and t in {qbkey('gh5_instrument_note'),qbkey('gh6_expert_drum_note'),qbkey('gh5_vocal_note')}:
                    self.review_reasons.append(f'Unmapped authored NOTE track {ident:08x}')
                p=end;continue
            target,kind=ids[ident]
            if target in self.data:raise ValueError('Duplicate NOTE chart track '+target)
            if kind in formats:
                expected,width=formats[kind]
                if t!=qbkey(expected) or size!=width:raise ValueError('Unsupported NOTE '+target+' encoding')
            if kind=='instrument' and not ((t==qbkey('gh5_instrument_note') and size==8) or (t==qbkey('gh6_expert_drum_note') and size==9 and target=='song_drum_expert')):raise ValueError('Unsupported NOTE instrument encoding')
            if kind=='lyrics' and (t!=qbkey('gh5_vocal_lyric') or size not in (36,68)):raise ValueError('Unsupported NOTE lyric encoding')
            if kind=='marker' and size!=8:raise ValueError('Unsupported NOTE marker encoding')
            rows=[]
            for i in range(p,end,size):
                time=struct.unpack_from('>I',b,i)[0]
                if kind=='instrument':
                    length,mask,accent=struct.unpack_from('>HBB',b,i+4)
                    ghost=b[i+8] if size==9 else 0
                    if 'drum' in target:
                        if ghost&mask or (ghost|mask)&128:raise ValueError('Invalid NOTE drum bitmask')
                        dynamics|=bool(accent or ghost);mask|=ghost
                    if mask&128:raise ValueError('Unsupported NOTE instrument bitmask')
                    rows.extend([time,(mask<<16)|length])
                elif kind=='bars':rows.append(time)
                elif kind=='sig':rows.append([time,b[i+4],b[i+5]])
                elif kind=='star':rows.append([time,struct.unpack_from('>H',b,i+4)[0]])
                elif kind=='tap':rows.append([time,struct.unpack_from('>I',b,i+4)[0]])
                elif kind=='vocals':rows.extend([time,struct.unpack_from('>H',b,i+4)[0],b[i+6]])
                elif kind=='phrase':rows.extend([time,0])
                elif kind=='marker':
                    key=struct.unpack_from('>I',b,i+4)[0]
                    if key in strings:rows.append([time,strings[key]])
                    else:self.warnings.append('Unresolved optional NOTE practice marker')
                elif kind=='lyrics':
                    try:s=b[i+4:i+size].decode('utf-8' if size==36 else 'utf-16-be').rstrip('\0')
                    except UnicodeError:self.bad_lyrics+=1;continue
                    if s:rows.append([time,s])
            self.data[target]=rows;p=end
        if any(b[p:]):raise ValueError('Unexpected trailing NOTE data')
        if self.bad_lyrics:self.review_reasons.append(f'{self.bad_lyrics} damaged authored NOTE lyric rows skipped')
        if dynamics:self.warnings.append('NOTE drum accents/ghost velocities not retained; playable gems retained')
        if not all(x in self.data for x in ('fretbars','timesig')):raise ValueError('NOTE missing tempo/time signature tracks')
    def get(self,s,required=True):
        if required and s not in self.data:raise ValueError('Missing NOTE section '+s)
        return self.data.get(s,[])
    def text_rows(self,s):return self.get(s,False),self.bad_lyrics if s=='lyrics' else 0
