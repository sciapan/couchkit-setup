#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: ./scripts/install-kodi.sh [--check]
  --check    Report the Kodi installation or planned changes without installing.
  -h, --help Show this help.
HELP
}
if (( $# > 1 )); then usage >&2; exit 2; fi
case ${1:-} in
  --check|'') ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

fail() { echo "$*" >&2; exit 1; }
(( EUID != 0 )) || fail 'Run as your desktop user without sudo.'
command -v flatpak >/dev/null || fail 'Flatpak is required. Run this inside Bazzite.'

app=tv.kodi.Kodi
# Check both scopes before choosing a remote to avoid a second installation.
for scope in user system; do
  apps=$(flatpak list "--$scope" --app --columns=application)
  if grep -Fxq "$app" <<< "$apps"; then
    echo "Kodi is already installed ($scope). No changes made."
    exit 0
  fi
done

install_scope=
for scope in user system; do
  remotes=$(flatpak remotes "--$scope" --columns=name)
  if grep -Fxq flathub <<< "$remotes"; then
    install_scope=$scope
    break
  fi
done
if [[ -z $install_scope ]]; then
  echo 'Flathub is missing. Setup will add it for your user account.'
  install_scope=user
  if [[ ${1:-} != --check ]]; then
    flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  fi
fi

echo "Install Kodi ($app) from Flathub ($install_scope)."
if [[ ${1:-} == --check ]]; then exit 0; fi
flatpak install "--$install_scope" --assumeyes --app flathub "$app"
flatpak info "--$install_scope" "$app" >/dev/null
echo "Kodi installed. Launch it from the application menu or run flatpak run $app."
