"""Add shortcuts and update library icons without reserializing any existing binary KeyValues records."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ASSETS = Path(__file__).resolve().parents[2] / 'assets/steam'
EMPTY = b'\0shortcuts\0\x08\x08'
FLATPAKS = {'Kodi': 'tv.kodi.Kodi', 'VacuumTube': 'rocks.shy.VacuumTube'}


def parse(data, icon_slots=None):
    pos = 0

    def read(size):
        nonlocal pos
        pos += size
        if pos > len(data):
            raise ValueError('Truncated shortcuts.vdf')
        return data[pos-size:pos]

    def string():
        return read(data.index(b'\0', pos) - pos + 1)[:-1].decode('utf8', 'surrogateescape')

    def table(depth, index=None):
        if depth > 24:
            raise ValueError('Unexpected VDF nesting')
        result = {}
        while True:
            kind = read(1)[0]
            if kind == 8:
                # Missing field: insert just before this shortcut's end marker.
                if depth == 2 and icon_slots is not None:
                    icon_slots.setdefault(index, (pos - 1, pos - 1, b'\x01icon\0'))
                return result
            key = string().lower()
            if key in result:
                raise ValueError('Duplicate VDF field')
            if kind == 0:
                value = table(depth + 1, key)
            elif kind == 1:
                start = pos
                value = string()
                if depth == 2 and key == 'icon' and icon_slots is not None:
                    icon_slots[index] = (start, pos, b'')
            elif kind == 2:
                value, = struct.unpack('<I', read(4))
            elif kind in (3, 4, 6, 7, 10):
                value = read(8 if kind in (7, 10) else 4)
            else:
                raise ValueError(f'Unsupported VDF field type {kind}')
            result[key] = value

    root = table(0)
    items = root.get('shortcuts')
    if pos != len(data) or len(root) != 1 or not isinstance(items, dict):
        raise ValueError('Unexpected Steam shortcut file structure')
    if any(not k.isdecimal() or not isinstance(v, dict) for k, v in items.items()):
        raise ValueError('Unexpected Steam shortcut entry')
    return items


def record(index, appid, title, exe, options, icon):
    def text(value):
        return str(value).encode('utf8') + b'\0'

    start_dir = Path(exe.strip('"')).parent
    fields = {'appid': appid, 'AppName': title, 'Exe': exe,
              'StartDir': f'"{start_dir}"', 'icon': icon,
              'ShortcutPath': '', 'LaunchOptions': options, 'IsHidden': 0,
              'AllowDesktopConfig': 1, 'AllowOverlay': 1, 'OpenVR': 0,
              'Devkit': 0, 'DevkitGameID': '', 'DevkitOverrideAppID': 0,
              'LastPlayTime': 0, 'FlatpakAppID': FLATPAKS.get(title, '')}
    out = bytearray(b'\0' + text(index))
    for key, value in fields.items():
        if isinstance(value, int):
            out.extend(b'\x02' + text(key) + struct.pack('<I', value))
        else:
            out.extend(b'\x01' + text(key) + text(value))
    return bytes(out) + b'\0tags\0\x08\x08'


def applications():
    """Detect the two Flatpaks and Fetch's native desktop installation."""
    if shutil.which('flatpak'):
        ids = subprocess.check_output(['flatpak','list','--app','--columns=application'], text=True).splitlines()
        for title, app in FLATPAKS.items():
            if app in ids:
                yield title, f'"{shutil.which("flatpak")}"', f'run {app}', app

    fetch = Path.home() / '.local/share/couchkit-fetch/couchkit-fetch'
    if fetch.is_file() and os.access(fetch, os.X_OK):
        yield 'CouchKit Fetch', f'"{fetch}"', '', str(fetch)


def profile(home, account):
    roots = [home / p for p in ('.local/share/Steam', '.steam/steam', '.steam/root')]
    if os.getenv('XDG_DATA_HOME'):
        roots.append(Path(os.environ['XDG_DATA_HOME']) / 'Steam')
    configs = {d.resolve() for root in roots for d in root.glob('userdata/*/config')
               if d.is_dir() and d.parent.name.isdecimal() and int(d.parent.name)}
    if account:
        configs = {d for d in configs if d.parent.name == account}
    if not configs:
        raise ValueError('No matching native Steam profile. Sign in to Steam once and exit.')
    if len(configs) != 1:
        raise ValueError('Choose one profile with --account ID. Found: ' +
                         ', '.join(sorted(d.parent.name for d in configs)))
    return configs.pop()


def steam_open():
    for path in Path('/proc').glob('[0-9]*/comm'):
        try:
            if path.stat().st_uid == os.getuid() and path.read_text().strip() in ('steam','steamwebhelper'):
                return True
        except (OSError, UnicodeError):
            continue
    return False


def targets(entry, identity):
    if os.path.isabs(identity):
        return entry.get('exe', '').strip('"') == identity
    if entry.get('flatpakappid') == identity:
        return True
    exe = Path(entry.get('exe','').strip('"')).name
    if exe == identity:
        return True
    try:
        return exe == 'flatpak' and identity in shlex.split(entry.get('launchoptions',''))
    except ValueError:
        return False


def update(config, apps, check, artwork):
    path = config / 'shortcuts.vdf'
    grid = config / 'grid'
    if path.is_symlink() or (artwork and grid.is_symlink()):
        raise ValueError('Refusing to write through a Steam file or grid symlink.')
    original = path.read_bytes() if path.exists() else None
    data = EMPTY if original is None else original
    icon_slots = {}
    entries = parse(data, icon_slots)
    edits = []
    ids = {e.get('appid') for e in entries.values()}
    index = max(map(int, entries), default=-1) + 1
    additions = bytearray()
    images = {}
    managed = set()
    artwork_changes = set()  # Count each Steam slot once, including icon path edits.
    for title, exe, options, identity in apps:
        match_index = next((k for k, e in entries.items() if targets(e, identity)), None)
        match = entries.get(match_index)
        if match is None and any(e.get('appname','').casefold()==title.casefold() for e in entries.values()):
            print(f'{title}: same name, different target. Skipping.')
            continue
        if match is not None:
            print(f'{title}: keeping existing shortcut')
            appid = match.get('appid')
            if not isinstance(appid, int) or not appid:
                continue
        else:
            appid = zlib.crc32((exe+title).encode()) | 0x80000000
            if appid in ids:
                raise ValueError(f'Steam ID collision for {title}. No files changed.')
            ids.add(appid)
            print(f'{title}: add shortcut')
        icon = ''
        if artwork:
            icon_path = grid / f'{appid}_icon.png'
            icon = str(icon_path)
            if match is None or match.get('icon') != icon:
                artwork_changes.add(icon_path.stem)
            if match is not None and match.get('icon') != icon:
                if not isinstance(match.get('icon', ''), str):
                    raise ValueError(f'Unexpected icon field for {title}.')
                start, end, prefix = icon_slots[match_index]
                edits.append((start, end, prefix + os.fsencode(icon) + b'\0'))
                print(f'{title}: set library icon to {icon_path.name}')
        if match is None:
            additions.extend(record(index, appid, title, exe, options, icon))
            index += 1
        if artwork:
            for suffix, key in [('', 'wide'), ('p', 'cover'), ('_icon', 'icon'), ('_hero', 'hero'), ('_logo', 'logo')]:
                asset = ASSETS / title.replace(' ', '') / (key + '.png')
                dest = grid / f'{appid}{suffix}.png'
                managed.add(dest)
                content = asset.read_bytes()
                if dest.is_symlink():
                    raise ValueError(f'Refusing to replace artwork symlink: {dest}')
                if not dest.exists() or dest.read_bytes() != content:
                    images[dest] = content
                    artwork_changes.add(dest.stem)
    # Remove competing formats only for these exact Steam artwork slots.
    obsolete = []
    if managed and grid.is_dir():
        stems = {dest.stem for dest in managed}
        for file in grid.iterdir():
            if (file not in managed and file.stem.lower() in stems
                    and file.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.ico', '.tga', '.gif'}
                    and not file.is_symlink() and file.is_file()):
                obsolete.append(file)
                artwork_changes.add(file.stem.lower())
                print(f'Remove alternate artwork: {file.name}')
    result = data[:-2] + additions + data[-2:]
    for start, end, content in sorted(edits, reverse=True):
        result = result[:start] + content + result[end:]
    parse(result)
    print(f'Artwork items to update: {len(artwork_changes)}')
    if check or (result == data and not images and not obsolete):
        return
    if steam_open():
        raise ValueError('Exit Steam completely before applying changes.')
    if (path.read_bytes() if path.exists() else None) != original:
        raise ValueError('Steam shortcuts changed during setup. Retry.')
    if result != data:
        if original is not None:
            with tempfile.NamedTemporaryFile(dir=config, prefix='shortcuts.vdf.backup-', delete=False) as backup:
                backup.write(original)
                print('Backup:', backup.name)
        with tempfile.NamedTemporaryFile(dir=config, delete=False) as temp:
            temp.write(result)
        os.replace(temp.name, path)
    if images:
        grid.mkdir(exist_ok=True)
        for dest, content in images.items():
            with tempfile.NamedTemporaryFile(dir=grid, delete=False) as temp:
                temp.write(content)
            os.replace(temp.name, dest)
    for file in obsolete:
        file.unlink()
    print('Done. Reopen Steam to view your library.')


def main():
    args = argparse.ArgumentParser(prog='configure-steam.sh', description='Register Kodi, VacuumTube and CouchKit Fetch in native Steam.')
    args.add_argument('--check', action='store_true', help='Preview without writing files')
    args.add_argument('--account', help='Numeric Steam userdata directory')
    args.add_argument('--preserve-artwork', action='store_true', help='Add missing shortcuts without changing icons or artwork')
    opts = args.parse_args()
    if os.geteuid() == 0:
        args.error('Run as the desktop user, without sudo.')
    config = profile(Path.home(), opts.account)
    print('Steam profile:', config.parent.name)
    apps = list(applications())
    if not apps:
        print('No supported apps detected.')
        return
    update(config, apps, opts.check, not opts.preserve_artwork)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Steam setup stopped: {exc}')
