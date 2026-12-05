"""Download a pinned official Node distribution, verify SHA256 before extracting."""
import hashlib,io,platform,tarfile,urllib.request
arch={'x86_64':'x64','aarch64':'arm64'}[platform.machine()]
version='v22.16.0'; name=f'node-{version}-linux-{arch}.tar.xz'
base=f'https://nodejs.org/dist/{version}/'
checks=urllib.request.urlopen(base+'SHASUMS256.txt',timeout=60).read().decode()
expected=next(line.split()[0] for line in checks.splitlines() if line.split()[-1]==name)
payload=urllib.request.urlopen(base+name,timeout=120).read()
if hashlib.sha256(payload).hexdigest()!=expected: raise RuntimeError('NODE_CHECKSUM_MISMATCH')
with tarfile.open(fileobj=io.BytesIO(payload),mode='r:xz') as archive:
    archive.extractall('/opt',filter='data')
from pathlib import Path
Path('/opt/'+name.removesuffix('.tar.xz')).rename('/opt/node')
