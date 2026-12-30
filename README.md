# CouchKit Setup

Set up a Bazzite media PC in Desktop Mode. Run Setup from Konsole as your desktop user without sudo. The download services require rootless Podman. Kodi and VacuumTube require Flatpak.

## Before installing

Use a trusted single-user machine. Both service ports bind to loopback, but other local users and applications can reach them. Transmission starts without a password. Set up Prowlarr authentication immediately. Keep these ports private and avoid forwarding them. The container tags can change between installs.

New download folders are private to your account on filesystems that support Unix permissions. Existing permissions are preserved. Review logs and screenshots before sharing them. Remove usernames, paths, Steam IDs, indexer details, API keys and download names. Never share Steam backups or service configuration volumes.

## Quick start

Use Python 3 with the standard curses module. For Steam shortcuts, sign in to native Steam once and exit it completely before applying changes. Quit Fetch before updating it.

```bash
git clone https://github.com/sciapan/couchkit-setup.git
cd couchkit-setup
./setup.sh
```

1. Use **↑/↓** to move and **Space** to toggle components. All six start selected.
2. Press **D** to edit the download directory. Leave it blank to reuse an existing mount or use `~/Downloads/CouchKit` on a fresh install. For a new path, choose an empty, dedicated directory.
3. Press **Enter** to check the selected components. Scroll with the arrow keys, Page Down or Space. **End** jumps to the confirmation. Review the proposed changes, especially account-wide lingering for autostart and replacement of Steam artwork.
4. Press **Y** at the bottom to apply, **Esc** to go back or **Q** to quit. Setup shows live installer output and a final report.

On a new installation, Setup checks autostart after creating the containers. Steam runs last and detects all supported installed apps, including those installed in an earlier session. A failed service installation blocks autostart. Independent steps continue. Resolve pending or failed steps and run `./setup.sh` again to select them. Completed changes stay in place.

| Command | Purpose |
|---|---|
| `./setup.sh --check` | Print a read-only preview of all components without opening curses |
| `./setup.sh --all` | Go straight to review with everything selected, still requiring confirmation |
| `./setup.sh --downloads-dir "$HOME/Media/Downloads"` | Prefill a custom download path |
| `./setup.sh --account 12345678` | Choose a native Steam userdata directory when several profiles exist |
| `./setup.sh --preserve-artwork` | Add missing shortcuts while keeping existing Steam icons and artwork |

A pending check or incomplete installation returns a nonzero exit status. If curses is unavailable, use the individual scripts below.

### After installation

- [Configure Prowlarr and Transmission](#first-launch-of-the-download-services) before sending downloads from Fetch.
- Open **CouchKit Fetch** and choose **Connect** for local services or **Organize** to work offline. For custom storage, add the host's `complete/` directory as a source.
- Launch Kodi once and close it. Use **Organize → Library settings → Set up Kodi** in Fetch to review media access and sources.
- Reopen Steam, check the non-Steam shortcuts, select the Gamepad layout and leave Proton disabled.

## Advanced installation

Each script works independently. Run only the steps you need. If you used the wizard, the sections below provide details and verification commands.

### Install Prowlarr and Transmission

```bash
./scripts/install-prowlarr-transmission.sh --check
./scripts/install-prowlarr-transmission.sh
```

The check reports existing resources without starting anything. A fresh installation uses the LinuxServer images tagged latest. It creates the rootless media pod with loopback ports 9696 and 9091, maps container UID and GID 911 to the desktop account, and creates two persistent volumes named prowlarr-config and transmission-config. Transmission mounts a dedicated download directory privately with SELinux relabeling. Start with a new or empty folder.

CouchKit marks its pod, containers and configuration volumes with `io.couchkit.setup=v1`. It records the download path on the pod as `io.couchkit.downloads` so a retry can recover the original location. Unrecognized pods are left alone. Conflicting containers or volumes can stop the installation for manual review. On an installer-managed pod, a repeat run starts stopped services and creates missing containers. It does not update images, migrate existing data, change ownership recursively or start unrelated pods. Back up configuration and downloads before manual changes.

### Download storage

Use one download folder for all content. Fresh installs default to `~/Downloads/CouchKit`. To choose a different root, use an absolute path.

```bash
./scripts/install-prowlarr-transmission.sh --check --downloads-dir "$HOME/Media/Downloads"
./scripts/install-prowlarr-transmission.sh --downloads-dir "$HOME/Media/Downloads"
```

You can also set `COUCHKIT_DOWNLOADS_DIR`. The command-line option takes priority. Repeat runs detect the current Transmission bind mount and refuse a conflicting path. This installer does not relocate downloads. Mount external storage before running setup.

Transmission always sees `/downloads` inside its container. Keep unfinished files in `incomplete/` and all finished files together in `complete/`. Point any media organizer at the selected host directory’s `complete/` subfolder. If your organizer expects a fixed path, choose that download root during setup.

### First launch of the download services

1. Open [Prowlarr](http://127.0.0.1:9696) and set up authentication and indexers.
2. In Settings → Download Clients, add Transmission at 127.0.0.1 port 9091 without SSL. Test and save.
3. Open [Transmission](http://127.0.0.1:9091). Confirm completed downloads go to /downloads/complete and incomplete files to /downloads/incomplete. Both interfaces are guest-local. Transmission has no password configured by this script.
4. Download a small permitted test file and verify its owner with `ls -ln` in your chosen complete folder. Compare with `id`. Check logs with `podman logs --tail 30 transmission` if needed.

### Start the download services automatically

Run as the same desktop user that owns both containers. The script discovers the shared pod by inspecting `prowlarr` and `transmission`. It checks Transmission’s download mount and its complete and incomplete folders. It never starts the whole pod or any backup containers.

```bash
./scripts/configure-autostart.sh --check
./scripts/configure-autostart.sh
```

The first command only checks the setup. The second starts the two services now and installs a systemd user unit that starts them at boot, before login. The helper is copied to `~/.local/libexec/couchkit-media-start`, so the repository can be moved. Rerun setup if you replace the pod.

Boot startup enables [systemd lingering](https://www.freedesktop.org/software/systemd/man/latest/loginctl.html) for your entire account. Other enabled user services may also start at boot and stay available after logout. Use this only if your home and download storage are available before login.

After reboot, verify both containers are running and check the startup log.

```bash
podman ps --pod
journalctl --user -u couchkit-media.service -b --no-pager
```

This is a one-shot startup task. It checks both containers three times over nine seconds. An early exit fails the task so systemd can retry. A successful unit shows active (exited). It retries startup failures at 15-second intervals up to six attempts. It does not monitor the applications for later crashes. If a drive mounts late, check storage and run `systemctl --user restart couchkit-media.service` once available.

Disable future starts with `./scripts/configure-autostart.sh --disable`. This leaves the containers running and preserves the account’s linger setting. If you enabled lingering solely for CouchKit and no other user services depend on it, you can separately run `loginctl disable-linger "$(id -u)"`.

### Install CouchKit Fetch

On Linux x86-64, run as your desktop user with curl, sha256sum, tar, gzip and Python 3 installed.

```bash
./scripts/install-fetch.sh --check
./scripts/install-fetch.sh
```

The check works offline. Setup downloads the [v0.2.0-rc.1 release candidate](https://github.com/sciapan/couchkit-fetch/releases/tag/v0.2.0-rc.1) without a GitHub login, verifies its pinned SHA-256 checksum and runs the bundled installer. Quit Fetch before updating. Setup skips an existing installation of this version, refuses downgrades and leaves saved connections in place.

Open **CouchKit Fetch** from the applications menu. For the local services above, keep the defaults and choose **Connect**. For Gaming Mode, use Steam’s **Add a Non-Steam Game** to select CouchKit Fetch, choose the Gamepad layout and leave Proton disabled.

### Install Kodi

```bash
./scripts/install-kodi.sh --check
./scripts/install-kodi.sh
```

The installer checks for `tv.kodi.Kodi` in both user and system Flatpak installations. It leaves existing installations alone. For a new install, it uses your user Flathub remote if available, then the system remote. If neither exists, it adds Flathub for your account. The check only inspects local state.

Launch Kodi from the desktop menu or run `flatpak run tv.kodi.Kodi`. To launch from Steam, use **Games → Add a Non-Steam Game** and select Kodi. Leave Proton disabled. The script does not change media permissions, sources, profiles or startup scanning. For automatic scans, enable **Settings → Media → Library → Video Library → Update library on startup** in Kodi.

### Install VacuumTube

```bash
./scripts/install-vacuumtube.sh --check
./scripts/install-vacuumtube.sh
```

[VacuumTube](https://github.com/shy1132/VacuumTube) provides a controller-friendly YouTube interface. The installer checks both Flatpak scopes for `rocks.shy.VacuumTube` and leaves existing installations untouched. For a fresh install it prefers user Flathub, then system Flathub. It adds Flathub for your account only if missing. The check is read-only.

Run `flatpak run rocks.shy.VacuumTube` or launch it from the desktop menu. In Steam, choose **Games → Add a Non-Steam Game**, select VacuumTube and use the Gamepad layout. Leave Proton disabled.

### Add Kodi, VacuumTube and CouchKit Fetch to Steam

Run this on the same Linux desktop as native Steam and the apps you want to add. It requires Python 3 and the bundled scripts/lib and assets directories. Sign in to Steam once to create a profile.

```bash
./scripts/configure-steam.sh --check
```

Review the preview, then **exit Steam completely** in Desktop Mode before applying changes. Closing the window may leave Steam running.

```bash
./scripts/configure-steam.sh
```

If prompted, add `--account ID` with the numeric folder name under Steam’s `userdata/` directory. Reopen Steam and check Library → Non-Steam. Verify each app launches with Proton disabled. Select the Gamepad layout manually if needed.

Setup detects the Kodi and VacuumTube Flatpaks and the native CouchKit Fetch executable at `~/.local/share/couchkit-fetch/couchkit-fetch`. By default, setup applies the CouchKit sidebar icon, cover, wide tile, hero and logo to each detected app. This replaces custom icon paths and artwork, including alternate image formats in the same Steam grid slots. Other shortcut settings and unrelated games are left alone. Use `--preserve-artwork` to add missing shortcuts without setting or changing icons or artwork.

The script adds shortcuts and updates icon paths in the selected profile’s binary `config/shortcuts.vdf`. Before replacing an existing file it prints the backup filename in the same directory. To roll back, exit Steam, save a copy of the current file, then restore the backup as `shortcuts.vdf` in that directory. The shortcut backup excludes artwork stored under `config/grid/`. Steam Flatpak profiles are outside this script’s scope.

## Development

Run `python3 -IB tests/wizard.py` to exercise the wizard in a pseudo-terminal with simulated installers.

Run `bash tests/autostart.sh`, `bash tests/prowlarr-transmission.sh`, `bash tests/kodi.sh` `bash tests/vacuumtube.sh` and `bash tests/fetch.sh` as a regular user. The tests simulate external commands in temporary directories. Validate actual installations in a fresh Bazzite VM.

Run `python3 -IB tests/steam.py` for isolated Steam tests. The bundled PNG files are ready to use. To export the five Steam formats from the source sheets in `tools/artwork/`, run `node tools/steam-art.cjs` with Sharp 0.35.5 available. Node and Sharp are only needed when regenerating artwork.
