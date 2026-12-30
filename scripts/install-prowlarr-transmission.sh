#!/usr/bin/env bash
set -euo pipefail
usage() {
  cat <<'HELP'
Usage: ./scripts/install-prowlarr-transmission.sh [install | --check] [--downloads-dir PATH]
  --check               Inspect the planned setup without writing changes.
  --downloads-dir PATH  Absolute host directory dedicated to downloads.
                        Defaults to the existing mount or ~/Downloads/CouchKit.
HELP
}
mode=install
requested=${COUCHKIT_DOWNLOADS_DIR:-}
while (($#)); do
  case "$1" in
    install) ;;
    --check) mode=--check ;;
    --downloads-dir)
      if (( $# < 2 )) || [[ -z $2 ]]; then usage >&2; exit 2; fi
      requested=$2
      shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

fail() { echo "$*" >&2; exit 1; }
(( EUID != 0 )) || fail 'Run as the Bazzite desktop user without sudo.'
command -v podman >/dev/null || fail 'Podman is required. Run this inside Bazzite.'
pod=media
mounted=
if [[ -n $requested ]]; then
  [[ $requested = /* && $requested != *:* && $requested != *$'\n'* ]] ||
    fail 'Use an absolute downloads path without colons or newlines.'
  [[ ! -L $requested ]] || fail 'Choose a directory rather than a symlink.'
  requested=$(realpath -m -- "$requested")
fi
services=(prowlarr transmission)
label=io.couchkit.setup
owner_format="{{index .Labels \"$label\"}}"
container_format="{{index .Config.Labels \"$label\"}}"
saved=

# Podman exists returns 1 for absent resources. Other failures must stop setup.
exists() {
  local status
  if podman "$1" exists "$2"; then return 0; else status=$?; fi
  [[ $status == 1 ]] || fail "Cannot inspect $1 $2 (Podman exit $status)."
  return 1
}

pod_id=
has_pod=no
managed=no
if exists pod "$pod"; then
  has_pod=yes
  pod_id=$(podman pod inspect "$pod" --format '{{.Id}}')
  owner=$(podman pod inspect "$pod" --format "$owner_format")
  if [[ $owner == v1 ]]; then
    managed=yes
    saved=$(podman pod inspect "$pod" --format '{{with index .Labels "io.couchkit.downloads"}}{{.}}{{end}}')
    [[ -z $saved || $saved == /* ]] || fail 'Invalid saved download path.'
  fi
fi
echo "Pod $pod present: $has_pod. Managed by this installer: $managed."
for name in "${services[@]}"; do
  if exists container "$name"; then
    container_pod=$(podman inspect "$name" --format '{{.Pod}}')
    state=$(podman inspect "$name" --format '{{.State.Status}}')
    echo "$name ($state)"
    [[ -n $pod_id && $container_pod == "$pod_id" ]] || fail "Existing $name belongs to another setup. No changes made."
    if [[ $name == transmission ]]; then
      mounted=$(podman inspect transmission --format '{{range .Mounts}}{{if and (eq .Destination "/downloads") (eq .Type "bind")}}{{.Source}}{{end}}{{end}}')
      [[ $mounted = /* ]] || fail 'Transmission has no /downloads bind mount. Check its configuration.'
      mounted=$(realpath -m -- "$mounted")
      if [[ -n $requested && $requested != "$mounted" ]]; then
        fail "Transmission already uses $mounted. Changing paths requires a separate migration."
      fi
    fi
    if [[ $managed == yes ]]; then
      [[ $(podman inspect "$name" --format "$container_format") == v1 ]] ||
        fail "Unmanaged $name. No changes made."
    fi
  else
    echo "$name missing"
  fi
  if exists volume "$name-config"; then
    echo "$name-config present"
    if [[ $has_pod == no ]]; then
      fail "Existing $name-config detected. Inspect it before installing."
    elif [[ $managed == yes ]]; then
      volume_owner=$(podman volume inspect "$name-config" --format "$owner_format")
      [[ $volume_owner == v1 ]] || fail "Unmanaged $name-config. No changes made."
    fi
  fi
done
if [[ -n $saved ]]; then
  [[ -z $mounted || $mounted == "$saved" ]] || fail 'Transmission mount differs from the saved download path.'
  [[ -z $requested || $requested == "$saved" ]] || fail "This pod uses $saved. A new path requires migration."
fi
downloads=${mounted:-${saved:-${requested:-"$HOME/Downloads/CouchKit"}}}
[[ ! -L $downloads ]] || fail 'Use a dedicated directory, not a symbolic link.'
downloads=$(realpath -m -- "$downloads")
[[ $downloads != / && $downloads != "$(realpath -m -- "$HOME")" ]] || fail 'Use a dedicated download directory.'
[[ $downloads != *:* && $downloads != *$'\n'* ]] || fail 'Invalid resolved download path.'
echo "Downloads: $downloads"
if [[ $has_pod == yes && $managed == no ]]; then
  echo 'Existing manual installation detected. Leaving all services and data untouched.'
  exit 0
fi
if [[ -n $mounted && ! -d $mounted ]]; then
  fail "Existing download storage is missing. Check that the drive is mounted."
fi
if [[ -e $downloads || -L $downloads ]]; then
  [[ -d $downloads && ! -L $downloads && -w $downloads ]] || fail 'Expected a writable downloads directory.'
  if [[ -z $mounted ]]; then
    # Allow only empty staging directories on a retry after a failed image pull.
    if [[ $managed == yes && $saved == "$downloads" ]]; then
      first=$(cd "$downloads" && find . -mindepth 1 ! -path ./complete ! -path ./incomplete -print -quit)
    else
      first=$(find "$downloads" -mindepth 1 -maxdepth 1 -print -quit)
    fi
    [[ -z $first ]] || fail 'Existing downloads detected. Skipping installation to avoid relabeling files.'
  fi
fi
folders=(complete incomplete)
for folder in "${folders[@]}"; do
  path="$downloads/$folder"
  [[ ! -L $path && ( ! -e $path || -d $path ) ]] || fail "Invalid download directory: $path"
  echo "  $folder"
done
if [[ $mode == --check ]]; then exit 0; fi
if [[ $has_pod == no ]]; then
  podman pod create --name "$pod" --label "$label=v1" --label "io.couchkit.downloads=$downloads" \
    --userns=keep-id:uid=911,gid=911 \
    -p 127.0.0.1:9696:9696 -p 127.0.0.1:9091:9091
fi
for folder in "${folders[@]}"; do
  (umask 077 && mkdir -p -- "$downloads/$folder")
done
for name in "${services[@]}"; do
  volume="$name-config"
  if ! exists container "$name"; then
    if ! exists volume "$volume"; then
      podman volume create --label "$label=v1" "$volume"
    fi
    mounts=(-v "$volume:/config")
    if [[ $name == transmission ]]; then mounts+=(-v "$downloads:/downloads:Z"); fi
    podman create --name "$name" --pod "$pod" --label "$label=v1" \
      --user 0:0 -e PUID=911 -e PGID=911 "${mounts[@]}" "lscr.io/linuxserver/$name:latest"
  fi
  if [[ $(podman inspect "$name" --format '{{.State.Running}}') != true ]]; then
    podman start "$name"
  fi
done
echo 'Services started. Allow time for initialization.'
echo 'Prowlarr http://127.0.0.1:9696   Transmission http://127.0.0.1:9091'
