"""Plan and run the existing Bazzite installers in dependency order."""
from dataclasses import dataclass
from pathlib import Path
import subprocess

SCRIPTS = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    script: str
    description: str
    after: str


STEPS = (
    Step('services', 'Prowlarr and Transmission', 'install-prowlarr-transmission.sh',
         'Set up rootless Podman services. Use a dedicated empty download folder. '
         'Setup relabels it for private container access. Transmission starts without a password.',
         'Open http://127.0.0.1:9696 to configure authentication and indexers. '
         'Add Transmission at 127.0.0.1 port 9091 and test the connection.'),
    Step('boot', 'Automatic startup', 'configure-autostart.sh',
         'Start both services at boot. Enables lingering for your entire account. '
         'Other user services can start before login too. Storage must be available at boot.',
         'After reboot, check both services with podman ps.'),
    Step('fetch', 'CouchKit Fetch', 'install-fetch.sh',
         'Install the checksum-verified Linux app and launcher. Quit Fetch before updating.',
         'Open Fetch and choose Connect for local services or Organize for offline use.'),
    Step('kodi', 'Kodi', 'install-kodi.sh',
         'Install the Kodi Flatpak. Add Flathub for your account if missing.',
         'Launch Kodi once and close it. To register your library, use Set up Kodi in Fetch.'),
    Step('tube', 'VacuumTube', 'install-vacuumtube.sh',
         'Install the VacuumTube Flatpak. Add Flathub for your account if missing.',
         'Open VacuumTube from the applications menu.'),
    Step('steam', 'Steam shortcuts and artwork', 'configure-steam.sh',
         'Sign in once, then exit Steam completely. Register all detected apps, including existing ones.',
         'Reopen Steam and check Non-Steam games. Use the Gamepad layout and leave Proton off.'),
)


@dataclass
class Options:
    downloads: str = ''
    account: str = ''
    preserve: bool = False


@dataclass
class Result:
    step: Step
    status: str
    output: str


def description(step, options):
    if step.key != 'steam':
        return step.description
    artwork = 'Keep existing icons and artwork.' if options.preserve else 'Replace their custom artwork.'
    text = f'{step.description} {artwork}'
    if options.account:
        text += f' Steam account {options.account}.'
    return text


def command(step, options, check):
    args = [str(SCRIPTS / step.script)]
    if check:
        args.append('--check')
    if step.key == 'services' and options.downloads:
        args.extend(['--downloads-dir', options.downloads])
    if step.key == 'steam':
        if options.account:
            args.extend(['--account', options.account])
        if options.preserve:
            args.append('--preserve-artwork')
    return args


def invoke(step, options, check):
    """Keep preview output for review. Show installer output as it arrives."""
    try:
        with subprocess.Popen(command(step, options, check), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors='replace') as proc:
            lines = []
            for line in proc.stdout:
                if not check:
                    print(line, end='', flush=True)
                lines.append(line)
        output = ''.join(lines).strip()
        if proc.returncode:
            return Result(step, 'Pending' if check or step.key == 'steam' else 'Failed',
                          output or f'Exited with status {proc.returncode}')
    except OSError as exc:
        return Result(step, 'Pending' if check else 'Failed', str(exc))
    if not check and step.key == 'steam':
        for line in lines:
            if 'No supported apps detected.' in line or 'different target. Skipping.' in line:
                return Result(step, 'Pending', line.strip())
    return Result(step, 'Ready' if check else 'Done', output)


def preview(selected, options, notify=lambda step: None):
    plan = []
    services = None
    for step in STEPS:
        if step.key not in selected:
            continue
        notify(step)
        if step.key == 'boot' and services:
            if services.status == 'Pending':
                plan.append(Result(step, 'Pending', 'Resolve the download services check first.'))
                continue
            if {'prowlarr missing', 'transmission missing'} & set(services.output.splitlines()):
                plan.append(Result(step, 'Deferred', 'Will check after installing both containers.'))
                continue
        result = invoke(step, options, True)
        if step.key == 'services':
            services = result
        if step.key == 'steam' and result.status == 'Ready':
            result.output += '\nSteam will detect apps again after installation.'
        plan.append(result)
    return plan


def review_lines(plan, options):
    for item in plan:
        yield f'[{item.status}] {item.step.title}'
        yield description(item.step, options)
        yield from item.output.splitlines()
        yield ''


def apply(plan, options):
    results = []
    services_failed = False
    for index, item in enumerate(plan, 1):
        step = item.step
        print(f'\n[{index}/{len(plan)}] {step.title}', flush=True)
        if step.key == 'boot' and services_failed:
            item = Result(step, 'Pending', 'Complete download services setup first.')
        if item.status == 'Deferred':
            item = invoke(step, options, True)
        if item.status == 'Ready':
            item = invoke(step, options, False)
        if item.status != 'Done':
            if step.key == 'services':
                services_failed = True
            print(f'[{item.status}] {item.output.splitlines()[-1]}')
        results.append(item)
    return results


def summary(results, options):
    print('\nCouchKit Setup — results')
    for item in results:
        print(f'  [{item.status}] {item.step.title}')
        if item.status != 'Done':
            print('    ' + item.output.splitlines()[-1])
    done = {item.step.key for item in results if item.status == 'Done'}
    if done:
        print('\nNext steps')
        for item in results:
            if item.status == 'Done':
                print('  - ' + item.step.after)
        if 'services' in done and options.downloads:
            print(f'  - Set the Fetch download source to {Path(options.downloads) / "complete"}.')
    if len(done) < len(results):
        print('\nResolve the listed issues, then rerun ./setup.sh and select the remaining steps.')
        return 1
    return 0
