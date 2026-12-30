"""Terminal entry point for CouchKit Setup."""
import argparse
import os
from pathlib import Path
import sys
import textwrap

try:
    import curses
except ImportError:
    curses = None  # The text-only preview still works.

sys.path.insert(0, str(Path(__file__).resolve().parent))
from setup_plan import STEPS, Options, apply, description, preview, review_lines, summary


def arguments():
    parser = argparse.ArgumentParser(prog='./setup.sh', description='Set up CouchKit on Bazzite without sudo.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='Print a read-only preview of all components')
    mode.add_argument('--all', action='store_true', help='Go straight to review with all components selected')
    parser.add_argument('--downloads-dir', default=os.environ.pop('COUCHKIT_DOWNLOADS_DIR', ''),
                        help='Dedicated absolute download path for the media services')
    parser.add_argument('--account', default='', help='Numeric Steam userdata directory')
    parser.add_argument('--preserve-artwork', action='store_true', help='Keep Steam icons and artwork')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run as your desktop user without sudo.')
    if args.account and not args.account.isdecimal():
        parser.error('Use the numeric Steam userdata folder for --account.')
    if not args.check and not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error('Open a terminal to run the wizard, or use --check for a text preview.')
    return args


ENTER = ('\n', '\r')


class Wizard:
    def __init__(self, screen, options):
        self.screen = screen
        self.options = options
        self.selected = {s.key for s in STEPS}
        self.index = 0
        self.accent = curses.A_BOLD
        if curses.has_colors():
            try:
                curses.use_default_colors()
                background = -1
            except curses.error:
                background = curses.COLOR_BLACK
            curses.init_pair(1, curses.COLOR_GREEN, background)
            self.accent |= curses.color_pair(1)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        curses.set_escdelay(35)

    def line(self, y, text, style=0):
        # Leave the last column free even when the terminal is resized.
        if 0 <= y < self.height:
            try:
                self.screen.addnstr(y, 2, text, self.width, style)
            except curses.error:
                pass

    def frame(self, title, footer):
        while True:
            self.height, cols = self.screen.getmaxyx()
            self.width = cols - 4
            self.screen.erase()
            if self.height >= 19 and cols >= 66:
                break
            self.line(0, 'Resize to 66 x 19 or larger. Esc cancels.')
            if self.screen.get_wch() == '\x1b':
                raise KeyboardInterrupt
        self.line(0, 'CouchKit Setup   /   ' + title, self.accent)
        self.line(1, '─' * self.width)
        self.line(self.height-2, '─' * self.width)
        self.line(self.height-1, footer, curses.A_BOLD)

    def folder(self):
        value = self.options.downloads
        pos = len(value)
        error = ''
        while True:
            self.frame('Download folder', 'Enter  Save     Esc  Back     Ctrl+U  Clear')
            self.line(3, 'Enter an absolute path or a path starting with ~/.')
            self.line(4, 'Leave blank for the existing mount or ~/Downloads/CouchKit.')
            start = max(0, pos-self.width+2)
            self.line(7, value[start:]+' ')
            self.screen.chgat(7, 2+pos-start, 1, curses.A_REVERSE)
            self.line(9, error, self.accent)
            key = self.screen.get_wch()
            if key == '\x1b':
                return
            if key in ENTER or key == curses.KEY_ENTER:
                path = os.path.expanduser(value) if value.startswith('~/') else value
                if path and (not os.path.isabs(path) or ':' in path):
                    error = 'Use an absolute folder path without colons.'
                    continue
                self.options.downloads = path
                return
            if key == '\x15':
                value, pos = '', 0
            elif key in (curses.KEY_BACKSPACE, '\x7f', '\b') and pos:
                value = value[:pos-1]+value[pos:]
                pos -= 1
            elif key == curses.KEY_DC:
                value = value[:pos]+value[pos+1:]
            elif key == curses.KEY_LEFT:
                pos = max(0, pos-1)
            elif key == curses.KEY_RIGHT:
                pos = min(len(value), pos+1)
            elif key == curses.KEY_HOME:
                pos = 0
            elif key == curses.KEY_END:
                pos = len(value)
            elif isinstance(key, str) and key.isprintable():
                value = value[:pos]+key+value[pos:]
                pos += 1

    def select(self):
        while True:
            self.frame('Choose components', '↑↓ Move   Space Toggle   D Folder   Enter Review   Esc Cancel')
            self.line(2, f'{len(self.selected)} of {len(STEPS)} selected', self.accent)
            for i, step in enumerate(STEPS):
                mark = '[x]' if step.key in self.selected else '[ ]'
                title = 'Steam shortcuts' if step.key == 'steam' and self.options.preserve else step.title
                style = curses.A_REVERSE if self.index == i else 0
                self.line(4+i, f' {mark}  {title} '.ljust(self.width), style)
            path = self.options.downloads or 'Existing mount or ~/Downloads/CouchKit'
            self.line(11, 'Downloads   '+(path if 'services' in self.selected else 'Services deselected'))
            step = STEPS[self.index]
            hint = description(step, self.options) if self.selected else 'Select a component to continue.'
            for i, line in enumerate(textwrap.wrap(hint, self.width)):
                self.line(13+i, line)
            key = self.screen.get_wch()
            if key in ('\x1b', 'q', 'Q'):
                return False
            if key in (curses.KEY_UP, 'k'):
                self.index = (self.index-1) % len(STEPS)
            elif key in (curses.KEY_DOWN, 'j'):
                self.index = (self.index+1) % len(STEPS)
            elif key == ' ':
                self.selected.symmetric_difference_update({step.key})
            elif key in ('d','D') and 'services' in self.selected:
                self.folder()
            elif (key in ENTER or key == curses.KEY_ENTER) and self.selected:
                return True

    def checking(self, step):
        self.frame('Checking components', 'Read-only preview')
        self.line(4, step.title+'…', self.accent)
        self.screen.refresh()

    def review(self, plan):
        offset = 0
        pending = sum(item.status == 'Pending' for item in plan)
        ready = len(plan) - pending
        while True:
            self.frame('Review changes', '↑↓ Scroll    PgUp/PgDn    End Last    Esc Back    Q Cancel')
            lines = [part for line in review_lines(plan, self.options)
                     for part in (textwrap.wrap(line, self.width) or [''])]
            count = self.height-7
            last = max(0, len(lines)-count)
            offset = min(last, max(0, offset))
            for i, line in enumerate(lines[offset:offset+count]):
                self.line(2+i, line, self.accent if line.startswith('[') else 0)
            if offset < last:
                prompt = f'More below   {offset+count}/{len(lines)} lines'
            elif not ready:
                prompt = 'No steps ready. Esc to change your selection.'
            else:
                prompt = f'Y  Apply {ready} selected    N  Back'
            self.line(self.height-4, prompt, self.accent)
            notice = f'{pending} pending. These steps will be skipped.' if pending else 'Nothing has been changed.'
            self.line(self.height-3, notice)
            key = self.screen.get_wch()
            if key in ('q','Q'):
                return 'cancel'
            if key in ('\x1b','n','N'):
                return 'back'
            if key in ('y','Y') and ready and offset == last:
                return 'apply'
            offset += {curses.KEY_UP:-1, curses.KEY_DOWN:1, curses.KEY_PPAGE:-count,
                       curses.KEY_NPAGE:count, ' ' :count, curses.KEY_HOME:-last,
                       curses.KEY_END:last}.get(key, 0)

    def run(self, all_selected):
        while all_selected or self.select():
            all_selected = False
            plan = preview(self.selected, self.options, self.checking)
            choice = self.review(plan)
            if choice == 'apply':
                return plan
            if choice == 'cancel':
                break
        return None


def main():
    args = arguments()
    options = Options(args.downloads_dir, args.account, args.preserve_artwork)
    if args.check:
        plan = preview({s.key for s in STEPS}, options)
        print('CouchKit Setup — read-only preview\n')
        print('\n'.join(review_lines(plan, options)))
        return int(any(item.status == 'Pending' for item in plan))
    if curses is None:
        sys.exit('Python curses is unavailable. Use --check or the individual scripts in scripts/.')
    try:
        plan = curses.wrapper(lambda screen: Wizard(screen, options).run(args.all))
    except curses.error as exc:
        sys.exit(f'Cannot display setup in this terminal ({exc}). Try Konsole or use --check.')
    if not plan:
        print('Setup cancelled. No changes made.')
        return 0
    return summary(apply(plan, options), options)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit('Setup interrupted. Rerun ./setup.sh --check to inspect the current state.')
