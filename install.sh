#!/bin/sh
# altpair. Copyright (C) 2026 Miraz Bakis
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See LICENSE.

PACKAGE_URL=https://github.com/mirazbakis/AltPair/releases/download/v3.4.0-beta.1/altpair.zip
EXPECTED_SHA256=5091affb83fd4cc1e1b5fba7fd6fa80ed87f7bee6dedeb7a7a41094a79cca3cb

if [ "$TERM_PROGRAM" != "a-Shell" ]; then
    printf '%s\n' "altpair runs inside a-Shell or a-Shell mini on your iPhone or iPad."
    exit 1
fi

BASE_DIR="$HOME/Documents/.altpair"
APP_DIR="$BASE_DIR/app"
ZIP="$BASE_DIR/package.zip"
BIN_DIR="$HOME/Documents/bin"
mkdir -p "$BASE_DIR" "$BIN_DIR" || exit 1

downloaded=0
for url in "$PACKAGE_URL"
do
    rm -f "$ZIP"
    if curl -fLsS "$url" -o "$ZIP" && \
        printf '%s\n' \
'import hashlib, os, re, sys, zipfile' \
'archive, expected = sys.argv[1:]' \
'if not re.fullmatch(r"[0-9a-f]{64}", expected): raise SystemExit("Invalid pinned SHA-256.")' \
'h = hashlib.sha256()' \
'with open(archive, "rb") as f:' \
' while True:' \
'  block = f.read(1024 * 1024)' \
'  if not block: break' \
'  h.update(block)' \
'if h.hexdigest() != expected: raise SystemExit("Package SHA-256 did not match.")' \
'if not zipfile.is_zipfile(archive): raise SystemExit("Download is not a ZIP package.")' \
'with zipfile.ZipFile(archive) as z:' \
' names = z.namelist()' \
' if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024: raise SystemExit("Package is too large.")' \
' for name in names:' \
'  p = name.replace("\\\\", "/").split("/")' \
'  if name.startswith("/") or any(x in ("", ".", "..") for x in p[:-1]): raise SystemExit("Unsafe package path.")' \
'  if p[0] not in ("altpair", "launcher"): raise SystemExit("Unexpected package content.")' \
' if "altpair/__init__.py" not in names or "altpair/LICENSE" not in names or "altpair/THIRD_PARTY_NOTICES.md" not in names or "launcher" not in names: raise SystemExit("Package is incomplete.")' \
| python3 - "$ZIP" "$EXPECTED_SHA256"; then
        downloaded=1
        break
    fi
done

if [ "$downloaded" -ne 1 ]; then
    rm -f "$ZIP"
    printf '%s\n' "Could not download a package with the pinned SHA-256. Check your connection and try again."
    exit 1
fi

printf '%s\n' \
'import os, shutil, sys, tempfile, zipfile' \
'archive, app_dir, bin_dir, base = sys.argv[1:]' \
'stage = tempfile.mkdtemp(prefix=".altpair-stage-", dir=base)' \
'try:' \
' with zipfile.ZipFile(archive) as z:' \
'  for i in z.infolist():' \
'   p = i.filename.replace("\\\\", "/").split("/")' \
'   if i.filename.startswith("/") or any(x in ("", ".", "..") for x in p[:-1]) or p[0] not in ("altpair", "launcher"): raise SystemExit("Unsafe package path.")' \
'  z.extractall(stage)' \
' source = os.path.join(stage, "altpair")' \
' if not os.path.isfile(os.path.join(source, "__init__.py")): raise SystemExit("Package has no altpair module.")' \
' candidate = tempfile.mkdtemp(prefix=".altpair-candidate-", dir=base)' \
' shutil.copytree(source, os.path.join(candidate, "altpair"))' \
' for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "launcher"):' \
'  src = os.path.join(stage, "launcher") if name == "launcher" else os.path.join(source, name)' \
'  if not os.path.isfile(src): raise SystemExit("Package is missing " + name + ".")' \
'  shutil.copy2(src, os.path.join(candidate, name))' \
' backup = app_dir + ".previous"' \
' if os.path.exists(backup): shutil.rmtree(backup)' \
' if os.path.exists(app_dir): os.replace(app_dir, backup)' \
' try: os.replace(candidate, app_dir)' \
' except OSError:' \
'  if os.path.exists(backup): os.replace(backup, app_dir)' \
'  raise' \
' if os.path.exists(backup): shutil.rmtree(backup)' \
' os.makedirs(bin_dir, exist_ok=True)' \
' launcher_tmp = os.path.join(bin_dir, ".altpair-launcher")' \
' shutil.copy2(os.path.join(app_dir, "launcher"), launcher_tmp)' \
' os.chmod(launcher_tmp, 0o700)' \
' os.replace(launcher_tmp, os.path.join(bin_dir, "altpair"))' \
'finally: shutil.rmtree(stage, ignore_errors=True)' \
| python3 - "$ZIP" "$APP_DIR" "$BIN_DIR" "$BASE_DIR" || exit 1

rm -f "$ZIP"
printf '%s' "$EXPECTED_SHA256" > "$BASE_DIR/installed.sha256"
PATH="$BIN_DIR:$PATH"
export PATH
python3 "$BIN_DIR/altpair" "$@"
