"""Explicit chart-authoring metadata only; song release years and copy times are not chart dates."""
from datetime import date,datetime,timezone
FIELDS=('chart_updated','chart_modified','chart_date','chart_created','chart_creation_date','date_charted','chart_release_date','charter_date','charting_date')
# Custom mod authoring sections may use these unqualified dates.
MOD_FIELDS=('last_updated','date_updated','date_modified','modified','updated','date_created','created','release_date','date')
def parse(value):
    s=str(value or '').strip()
    try:
        # Only full ISO dates or ISO timestamps; ambiguous numeric dates are ignored.
        if len(s)==10:d=date.fromisoformat(s)
        elif len(s)>10:
            dt=datetime.fromisoformat(s.replace('Z','+00:00'))
            d=(dt.astimezone(timezone.utc) if dt.tzinfo else dt).date()
        else:return None
        return d.isoformat() if 1990<=d.year and d<=date.today() else None
    except (ValueError,TypeError,OverflowError):return None
def authored(*sections):
    evidence=[]
    for label,sec in sections:
        if sec is None:continue
        allowed={k.replace('_','') for k in FIELDS+(MOD_FIELDS if label.casefold()=='modinfo' else ())}
        for key,value in sec.items():
            if key.casefold().replace('_','').replace('-','').replace(' ','') not in allowed:continue
            v=parse(value)
            if v:evidence.append((v,label+'.'+key))
    if not evidence:return {}
    value,source=max(evidence)
    return {'date':value,'source':source,'confidence':'explicit chart metadata (self-reported)'}
def gh_date(c):
    return authored(*[(s,c[s]) for s in ('SongInfo','ModInfo') if c.has_section(s)])
def drum_family(p):
    s=str(p.get('drum_layout','')).lower()
    if s.startswith('guitar hero') or s=='five':return 'five'
    if s.startswith(('rock band','4-lane','four')) or s=='pro':return 'four'
    return 'unknown'
def newer(incoming,existing):
    a=(incoming or {}).get('date');b=(existing or {}).get('date')
    return bool(a and (not b or a>b))

def choose_partition(variants,indices,eligible,exact,mode='any'):
    """Return a winner only if technically comparable, or reliably dated among ties."""
    from quality import rank
    valid=[i for i in indices if eligible(variants[i])]
    if not valid:return None
    scores={i:rank(variants[i],mode) for i in valid}
    top=max(scores.values());tied=[i for i in valid if scores[i]==top]
    dates={i:variants[i].get('chart_date',{}).get('date') for i in tied}
    if all(dates.values()):
        latest=max(dates.values());tied=[i for i in tied if dates[i]==latest]
    winner=tied[0]
    if any(not exact(variants[winner],variants[i]) for i in tied[1:]):return None
    return winner
