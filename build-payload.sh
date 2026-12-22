#!/usr/bin/env bash
set -euo pipefail
VERSION=$(tr -d '\r\n' < release-version.txt)
[[ "$VERSION" =~ ^[0-9]{1,4}\.[0-9]{1,4}$ ]]
curl --proto '=https' --tlsv1.2 --fail --location --retry 3 --output base.zip https://github.com/shane1762/GH2YARG-Releases/releases/download/1.7/GH2YARG_v1.7.update.zip
echo '6ba0a162c79e104d2eed92164740b28c4ed7a40bd0f9850cc67f60bc8ac1498a  base.zip' | sha256sum -c -
python3 -m zipfile -e base.zip payload
cp -R overlay/. payload/
curl --proto '=https' --tlsv1.2 --fail --location --retry 3 --output vgmstream.zip https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip
echo '692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229  vgmstream.zip' | sha256sum -c -
python3 -m zipfile -e vgmstream.zip payload/tools/vgmstream
python3 -c "import sys;sys.path.insert(0,'payload');from app_update import require_payload;from pathlib import Path;require_payload(Path('payload'),sys.argv[1])" "$VERSION"
