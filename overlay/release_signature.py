"""Verify RSA-3072 PKCS#1 v1.5 SHA-256 release signatures without dependencies."""
import base64,hashlib,hmac,json,re
import release_trust
FIELDS=('version','package','size','sha256','key_id')
DOMAIN=b'GH2YARG signed release v1\n'
def canonical(d):
    if set(d)-set(FIELDS)-{'signature'}:raise ValueError('Unexpected manifest fields')
    if set(FIELDS)-set(d):raise ValueError('Missing signed manifest fields')
    if not isinstance(d['version'],str) or not re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}',d['version']):raise ValueError('Invalid signed version')
    if d['package']!='GH2YARG_v'+d['version']+'.update.zip' or type(d['size'])!=int or not 0<d['size']<=150*1024**2 or not isinstance(d['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',d['sha256']):raise ValueError('Invalid signed manifest')
    if d['key_id']!=release_trust.KEY_ID:raise ValueError('Untrusted signing key')
    return DOMAIN+json.dumps({k:d[k] for k in FIELDS},sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
def verify(d):
    msg=canonical(d)
    try:sig=base64.b64decode(d['signature'],validate=True)
    except (ValueError,KeyError,TypeError):raise ValueError('Missing or invalid release signature') from None
    n=release_trust.N;e=release_trust.E;k=(n.bit_length()+7)//8
    if len(sig)!=k or int.from_bytes(sig,'big')>=n:raise ValueError('Invalid release signature')
    actual=pow(int.from_bytes(sig,'big'),e,n).to_bytes(k,'big')
    digestinfo=bytes.fromhex('3031300d060960864801650304020105000420')+hashlib.sha256(msg).digest()
    expected=b'\x00\x01'+b'\xff'*(k-len(digestinfo)-3)+b'\x00'+digestinfo
    if not hmac.compare_digest(actual,expected):raise ValueError('Invalid release signature')
    return d
