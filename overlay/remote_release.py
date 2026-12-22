"""GitHub Releases channel: HTTPS origin pinned to the explicitly trusted repository.
SHA-256 + self-check protect against corruption. Repository owner controls releases.
No credentials, arbitrary download URLs, scripts or other executable assets accepted.
"""
import json,re,urllib.request,urllib.parse,urllib.error
class NoRelease(RuntimeError):pass
REPO='shane1762/GH2YARG-Releases'
MAX=150*1024**2
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        if u.scheme!='https' or u.hostname not in ('github.com','api.github.com','release-assets.githubusercontent.com','objects.githubusercontent.com') or u.port not in (None,443) or u.username or u.password:raise ValueError('Unexpected release redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def download(url,limit,dst=None,opener=None):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.hostname not in ('api.github.com','github.com') or u.port not in (None,443) or u.username or u.password:raise ValueError('Invalid release URL')
    opener=opener or urllib.request.build_opener(Redirect())
    req=urllib.request.Request(url,headers={'User-Agent':'GH2YARG-updater','Accept':'application/vnd.github+json' if u.hostname=='api.github.com' else 'application/octet-stream'})
    with opener.open(req,timeout=15) as response:
        total=0;chunks=[]
        f=dst.open('xb') if dst else None
        try:
            while True:
                b=response.read(min(1024*1024,limit-total+1))
                if not b:break
                total+=len(b)
                if total>limit:raise ValueError('Release response exceeds size limit')
                if f:f.write(b)
                else:chunks.append(b)
        finally:
            if f:f.close()
    return total if dst else b''.join(chunks)
def offer(current,blocked,version,fetch=download):
    try:data=json.loads(fetch('https://api.github.com/repos/'+REPO+'/releases/latest',1024*1024))
    except urllib.error.HTTPError as e:
        if e.code==404:raise NoRelease('No published stable release is available yet.') from None
        raise
    tag=data.get('tag_name','')
    if data.get('draft') or data.get('prerelease') or not re.fullmatch(r'v?\d{1,4}\.\d{1,4}',tag):raise ValueError('Release must be stable with vX.Y tag')
    v=tag.removeprefix("v")
    if version(v)<=version(current) or v==blocked:return None
    prefix='GH2YARG_v'+v
    manifest=prefix+'.release.json';package=prefix+'.update.zip';assets={a.get('name'):a for a in data.get('assets',[]) if isinstance(a,dict)}
    # Construct trusted URL ourselves, never use a supplied URL.
    root='https://github.com/'+REPO+'/releases/download/'+tag+'/'
    if manifest not in assets or package not in assets:raise ValueError('Release missing update assets')
    d=json.loads(fetch(root+manifest,16384))
    if d.get('version')!=v or d.get('package')!=package or type(d.get('size')) is not int or not 0<d['size']<=MAX or not re.fullmatch(r'[a-f0-9]{64}',str(d.get('sha256'))) or d['size']!=assets[package].get('size'):raise ValueError('Invalid release manifest')
    from release_signature import verify
    verify(d)
    return d,root+package
