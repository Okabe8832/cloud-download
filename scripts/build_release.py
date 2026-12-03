#!/usr/bin/env python3
"""Build only the public source tree. Never archive the whole workspace."""
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
version=re.search(r"__version__ = '([^']+)'",(ROOT/'src/cloud_download/__init__.py').read_text(encoding='utf-8')).group(1)
for file in ('package.json','extension/manifest.json'):
    assert json.loads((ROOT/file).read_text(encoding='utf-8'))['version']==version, f'Version mismatch: {file}'
assert f'version = "{version}"' in (ROOT/'pyproject.toml').read_text(encoding='utf-8')
dest=ROOT/'dist';dest.mkdir(exist_ok=True)
folders=('extension','src','scripts','tests','docs','.github')
files=[ROOT/name for name in ('README.md','LICENSE','CHANGELOG.md','CONTRIBUTING.md','pyproject.toml','package.json','.gitignore')]
for folder in folders:
    files.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc')
for path in files:
    assert not path.is_symlink(), f'Symlink not allowed: {path}'
    assert not path.name.endswith('.outbound.local.json'), f'Local workstation profile in release tree: {path}'
    assert path.name not in ('rclone.conf','settings.json','request.json','status.json','.env'), f'Private data in release tree: {path}'
archives=[]
for name,selection,prefix in (
    (f'cloud-download-{version}-source.zip',files,f'cloud-download-{version}/'),
    (f'cloud-download-{version}-extension.zip',list((ROOT/'extension').glob('*')),'')
):
    target=dest/name
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for path in sorted(selection):
            if path.is_file():archive.write(path,prefix+str(path.relative_to(ROOT) if prefix else path.relative_to(ROOT/'extension')))
    archives.append(target)
(dest/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in archives), encoding='utf-8')
print('\n'.join(str(p) for p in archives))
