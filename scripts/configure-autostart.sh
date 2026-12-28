#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: ./scripts/configure-autostart.sh [--check | --disable]
  No option   Start now and at boot. Enables account-wide user lingering.
  --check     Inspect current configuration without changing it.
  --disable   Disable future starts. Leave containers and lingering alone.
HELP
}
fail() { echo "$*" >&2; exit 1; }
unit=couchkit-media.service
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
helper="$HOME/.local/libexec/couchkit-media-start"
marker='# Managed by CouchKit Setup'
mode=${1:-enable}
case "$mode" in
  --start) [[ $# == 2 ]] || exit 2 ;; # Installed helper, pinned to a pod ID.
  --help|-h) usage; exit 0 ;;
  enable|--check|--disable) if (( $# > 1 )); then usage >&2; exit 2; fi ;;
  *) usage >&2; exit 2 ;;
esac
(( EUID != 0 )) || fail 'Run as the desktop user who owns the containers, without sudo.'

if [[ $mode != --start ]]; then
  command -v systemctl >/dev/null || fail 'systemctl is required.'
  if [[ -L $unit_dir/$unit || -e $unit_dir/$unit ]]; then
    [[ -f $unit_dir/$unit && ! -L $unit_dir/$unit ]] && grep -Fixq "$marker" "$unit_dir/$unit" ||
      fail "Refusing to modify an unrelated $unit."
  elif [[ $mode == --disable ]]; then
    echo 'CouchKit autostart is not installed.'
    exit 0
  fi
  if [[ $mode == --disable ]]; then
    systemctl --user disable "$unit"
    echo 'Autostart disabled. Existing containers and user lingering are unchanged.'
    exit 0
  fi
fi

command -v podman >/dev/null || fail 'Podman is required.'
pod=$(podman container inspect transmission --format '{{.Pod}}')
[[ $pod =~ ^[[:xdigit:]]{64}$ ]] || fail 'Transmission must belong to a local Podman pod.'
if [[ $mode == --start && $pod != "${2:-}" ]]; then
  fail 'Pod changed. Check the new containers and rerun configure-autostart.sh.'
fi
[[ $(podman container inspect prowlarr --format '{{.Pod}}') == "$pod" ]] ||
  fail 'Prowlarr and Transmission must be in the same pod.'
downloads=$(podman container inspect transmission --format '{{range .Mounts}}{{if and (eq .Destination "/downloads") (eq .Type "bind")}}{{.Source}}{{end}}{{end}}')
[[ $downloads == /* && -d $downloads && -w $downloads && -d $downloads/complete && -d $downloads/incomplete ]] ||
  fail 'Downloads unavailable. Check the drive and the complete and incomplete folders.'

if [[ $mode == --start ]]; then
  # Starting individual containers lets Podman bring up their infrastructure only.
  for name in transmission prowlarr; do
    running=$(podman container inspect "$name" --format '{{.State.Running}}')
    if [[ $running != true ]]; then podman start "$name"; fi
  done
  # A detached start can succeed even if the container exits seconds later.
  for round in 1 2 3; do
    sleep 3
    for name in transmission prowlarr; do
      running=$(podman container inspect "$name" --format '{{.State.Running}}')
      [[ $running == true ]] || fail "$name stopped during startup. Check podman logs --tail 30 $name."
    done
  done
  echo 'Transmission and Prowlarr stayed running through the startup checks.'
  exit 0
fi

echo "Pod: $pod"
echo "Downloads: $downloads"
if [[ $mode == --check ]]; then
  if [[ -f $unit_dir/$unit ]]; then
    systemctl --user is-enabled "$unit" || [[ $? == 1 ]]
    grep -Fq -- "--start $pod" "$unit_dir/$unit" || fail 'Pod changed. Reconfigure autostart.'
  else
    echo 'Autostart is not installed.'
  fi
  loginctl show-user "$(id -u)" -p Linger
  exit 0
fi

if [[ -e $helper || -L $helper ]]; then
  [[ -f $helper && ! -L $helper ]] && grep -Fixq "marker='$marker'" "$helper" ||
    fail "Refusing to overwrite $helper."
fi
mkdir -p "$unit_dir" "$(dirname "$helper")"
install -m 700 "$0" "$helper"
cat > "$unit_dir/$unit" <<UNIT
$marker
[Unit]
Description=Start CouchKit Transmission and Prowlarr containers
StartLimitIntervalSec=180
StartLimitBurst=6

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/bin/bash "%h/.local/libexec/couchkit-media-start" --start $pod
Restart=on-failure
RestartSec=15s

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
loginctl enable-linger "$(id -u)"
systemctl --user enable "$unit"
systemctl --user restart "$unit"
echo 'Enabled CouchKit startup at boot. Check running services with podman ps.'
