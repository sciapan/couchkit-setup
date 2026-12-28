# Couchkit Setup

Install Prowlarr and Transmission on Bazzite with Bash and rootless Podman. Run as your desktop user without sudo.

## Install Prowlarr and Transmission

```bash
./scripts/install-prowlarr-transmission.sh --check
./scripts/install-prowlarr-transmission.sh
```

The check reports existing resources without starting anything. A fresh installation uses the LinuxServer images tagged latest. It creates the rootless media pod with loopback ports 9696 and 9091, maps container UID and GID 911 to the desktop account, and creates two persistent volumes named prowlarr-config and transmission-config. Transmission mounts a dedicated download directory privately with SELinux relabeling. Start with a new or empty folder.

Couchkit marks its pod, containers and configuration volumes with `io.couchkit.setup=v1`. It records the download path on the pod as `io.couchkit.downloads` so a retry can recover the original location. Unrecognized pods are left alone. Conflicting containers or volumes can stop the installation for manual review. On an installer-managed pod, a repeat run starts stopped services and creates missing containers. It does not update images, migrate existing data, change ownership recursively or start unrelated pods. Back up configuration and downloads before manual changes.

## Download storage

Use one download folder for all content. Fresh installs default to `~/Downloads/Couchkit`. To choose a different root, use an absolute path.

```bash
./scripts/install-prowlarr-transmission.sh --check --downloads-dir "$HOME/Media/Downloads"
./scripts/install-prowlarr-transmission.sh --downloads-dir "$HOME/Media/Downloads"
```

You can also set `COUCHKIT_DOWNLOADS_DIR`. The command-line option takes priority. Repeat runs detect the current Transmission bind mount and refuse a conflicting path. This installer does not relocate downloads. Mount external storage before running setup.

Transmission always sees `/downloads` inside its container. Keep unfinished files in `incomplete/` and all finished files together in `complete/`. Point any media organizer at the selected host directory’s `complete/` subfolder. If your organizer expects a fixed path, choose that download root during setup.

## First launch

1. Open [Prowlarr](http://127.0.0.1:9696) and set up authentication and indexers.
2. In Settings → Download Clients, add Transmission at 127.0.0.1 port 9091 without SSL. Test and save.
3. Open [Transmission](http://127.0.0.1:9091). Confirm completed downloads go to /downloads/complete and incomplete files to /downloads/incomplete. Both interfaces are guest-local. Transmission has no password configured by this script.
4. Download a small permitted test file and verify its owner with `ls -ln` in your chosen complete folder. Compare with `id`. Check logs with `podman logs --tail 30 transmission` if needed.

## Development

Run `bash tests/prowlarr-transmission.sh` as a regular user. The test simulates Podman and uses a temporary home directory. Real container startup and ownership need a fresh Bazzite VM test. This module does not configure automatic startup or install desktop applications.
