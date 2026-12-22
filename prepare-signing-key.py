"""Normalize a pasted PEM without printing any private key bytes."""
import base64,binascii,re,subprocess,sys
from pathlib import Path
def normalize(raw):
    text=raw.decode('utf-8-sig').replace('\\r\\n','\n').replace('\\n','\n').replace('\\r','\n').strip()
    def find(s):
        return re.search(r'-----BEGIN (RSA PRIVATE KEY|PRIVATE KEY)-----\s*(.*?)\s*-----END \1-----',s,flags=re.S)
    match=find(text)
    if not match:
        try:match=find(base64.b64decode(re.sub(r'\s+','',text),validate=True).decode('utf-8-sig'))
        except (ValueError,UnicodeError,binascii.Error):pass
    if not match:raise ValueError('Secret does not contain a complete unencrypted PEM private key.')
    label,body=match.groups()
    try:packed=base64.b64decode(re.sub(r'\s+','',body),validate=True)
    except (ValueError,binascii.Error):raise ValueError('PEM body is incomplete or contains non-base64 characters.') from None
    encoded=base64.b64encode(packed).decode('ascii')
    lines='\n'.join(encoded[i:i+64] for i in range(0,len(encoded),64))
    return f'-----BEGIN {label}-----\n{lines}\n-----END {label}-----\n'.encode('ascii')
def main():
    p=Path(sys.argv[1])
    try:p.write_bytes(normalize(p.read_bytes()))
    except (ValueError,UnicodeError):sys.exit('Signing secret is not a complete valid PEM. Copy the full file, including both BEGIN and END lines.')
    check=subprocess.run(['openssl','pkey','-in',str(p),'-check','-noout'],capture_output=True)
    if check.returncode:sys.exit('Signing secret PEM could not be parsed as a valid private key. Re-copy the exact downloaded key file.')
    print('Private key format validated (contents not logged).')
if __name__=='__main__':main()
