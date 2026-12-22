"""Map roles to validated filenames without trusting arbitrary manifest paths."""
def audio_files(m):
    hashes=m['audio_sha256']
    files=m.get('audio_files',{k:k+'.mp3' for k in hashes})
    if set(files)!=set(hashes) or any(v not in (k+'.mp3',k+'.wav') or '/' in k or '\\' in k or k in ('.','..') for k,v in files.items()):raise ValueError('Invalid audio file mapping')
    return files
def audio_hashes(m):
    return {v:m['audio_sha256'][k] for k,v in audio_files(m).items()}
