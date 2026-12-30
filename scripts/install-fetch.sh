#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: ./scripts/install-fetch.sh [--check]
  --check    Preview the installation without downloading or writing files.
  -h, --help Show this help.
HELP
}
fail() { echo "$*" >&2; exit 1; }
(( $# <= 1 )) || { usage >&2; exit 2; }
case ${1:-} in
  --check|'') ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

(( EUID != 0 )) || fail 'Run as your desktop user without sudo.'
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || fail 'Fetch requires Linux x86-64.'
[[ ${HOME:-} == /* ]] || fail 'Set HOME to your desktop home directory.'
for tool in curl sha256sum tar gzip python3; do
  command -v "$tool" >/dev/null || fail "Missing requirement: $tool"
done

version=0.1.1
digest=26989a6130cdb88d8a3097aaa2129b77d66efcdac98529232d9b4357579ed7d9
archive=couchkit-fetch-linux-x64.tar.gz
url="https://github.com/sciapan/couchkit-fetch/releases/download/v$version/$archive"
base="$HOME/.local/share"
target="$base/couchkit-fetch"
launcher="$base/applications/couchkit-fetch.desktop"
manifest="$target/resources/app/package.json"

[[ ! -L $launcher && ! -L $target ]] || fail 'Refusing to replace a symlink. Check the Fetch installation.'
if [[ -e $launcher ]]; then
  [[ -f $launcher ]] && grep -Fxq "Exec=\"$target/couchkit-fetch\"" "$launcher" ||
    fail "Unrecognized launcher: $launcher"
fi
if [[ -e $target ]]; then
  [[ -f $manifest ]] || fail "Unrecognized installation: $target"
  installed=$(python3 -I -B - "$manifest" "$version" <<'PY'
import json, re, sys
with open(sys.argv[1]) as source:
    app = json.load(source)
if app.get('name') != 'couchkit-fetch':
    sys.exit('Unrecognized Fetch installation.')
installed = app.get('version', '')
def version_key(value):
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?', value)
    if not match:
        sys.exit('Unrecognized Fetch version.')
    major, minor, patch, rc = match.groups()
    return (int(major), int(minor), int(patch), rc is None, int(rc or 0))
if version_key(installed) > version_key(sys.argv[2]):
    sys.exit('A newer Fetch version is installed. Refusing to downgrade.')
print(installed)
PY
  )
  echo "Detected CouchKit Fetch $installed"
  # Early 0.2.0 test builds used the stable version number. Require a
  # verified archive receipt before skipping a same-version installation.
  if [[ -x $target/couchkit-fetch && -f $launcher && $installed == "$version" ]] &&
     { [[ $version == 0.1.1 ]] || grep -Fxq "$digest" "$target/.fetch-sha256" 2>/dev/null; }; then
    echo 'CouchKit Fetch is already installed. No changes made.'
    exit 0
  fi
  echo 'Quit Fetch before updating. Existing connection settings will be preserved.'
fi

echo "Install CouchKit Fetch $version from $url into $target."
if [[ ${1:-} == --check ]]; then exit 0; fi
mkdir -p "$base"
stage=$(mktemp -d "$base/.fetch.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
curl -q -fsSL --proto '=https' --retry 2 -o "$archive" "$url"
echo "$digest  $archive" | sha256sum -c - || fail 'Fetch checksum mismatch. Installation stopped.'
tar -xzf "$archive"
bash couchkit-fetch/install.sh
[[ -x $target/couchkit-fetch && -f $launcher ]] || fail 'Incomplete Fetch installation.'
printf '%s\n' "$digest" > "$target/.fetch-sha256"
echo 'Launch CouchKit Fetch from the applications menu.'
