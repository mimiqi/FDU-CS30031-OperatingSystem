"""Build a temporary xv6 copy. Check filesystem state between commands.
Requires Python 3 and pexpect. --screens additionally uses GTK3 and VTE.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time

import pexpect
from bitmap import counts, snapshot

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--screens', action='store_true', help='capture the demonstration cases only')
args = parser.parse_args()
name = args.source.name
out = args.output.resolve()
out.mkdir(exist_ok=True, parents=True)
prefix = name + ('-demo' if args.screens else '')


class Console:
    def __init__(self, logfile):
        self.logfile = logfile
        if args.screens:
            import gi
            gi.require_version('Gtk', '3.0')
            gi.require_version('Vte', '2.91')
            from gi.repository import Gtk, Vte, Pango
            self.gtk = Gtk
            self.window = Gtk.OffscreenWindow()
            self.terminal = Vte.Terminal()
            self.terminal.set_font(Pango.FontDescription('DejaVu Sans Mono 15'))
            style = Gtk.CssProvider()
            style.load_from_data(b'vte-terminal {padding: 12px 16px;}')
            self.terminal.get_style_context().add_provider(style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self.window.add(self.terminal)
            self.window.show_all()
            self.draw()
            cols, rows = {'fsinfo': (35, 24), 'symlink': (51, 16), 'largefile': (38, 19)}[name]
            self.terminal.set_size_request(cols * self.terminal.get_char_width() + 32,
                                           rows * self.terminal.get_char_height() + 24)
            self.draw()
            assert self.terminal.get_column_count() >= cols
            assert self.terminal.get_row_count() >= rows

    def draw(self):
        for _ in range(15):
            while self.gtk.events_pending():
                self.gtk.main_iteration_do(False)
            time.sleep(.01)

    def write(self, data):
        self.logfile.write(data)
        if args.screens:
            self.terminal.feed(data.replace('\r\n', '\n').replace('\n', '\r\n').encode())

    def flush(self):
        self.logfile.flush()

    def capture(self, tag):
        if args.screens:
            self.draw()
            self.window.get_pixbuf().savev(str(out / (tag + '.png')), 'png', [], [])


def command(line, suffix='$ '):
    print(name, line, flush=True)
    guest.sendline(line)
    guest.expect_exact([suffix, 'panic:', 'FAIL'])
    if guest.after != suffix:
        raise RuntimeError(guest.before[-500:] + guest.after)
    return guest.before


def check_fsinfo():
    for stage in ('before', 'created', 'deleted'):
        if stage == 'created':
            command('echo hello > fstest')
        elif stage == 'deleted':
            command('rm fstest')
        result = command('fsinfo')
        actual = tuple(map(int, re.findall(r':\s*(\d+)', result)))
        state = snapshot('fs.img')
        assert actual == counts(state), (result, counts(state))
        if stage == 'before':
            initial = state
        elif stage == 'created':
            a, b, c, d = counts(initial)
            assert actual == (a, b - 1, c, d - 1)
        else:
            assert state == initial
        console.capture('fsinfo-' + stage)
    assert 'PASS' in command('fsinfo test')


def check_large():
    initial = snapshot('fs.img')
    if not args.screens:
        check_bitmap(initial)
    for n in (11, 12, 15, 267, 268, 3940):
        assert f'PASS {n} blocks' in command(f'bigcheck {n}')
    assert snapshot('fs.img') == initial
    console.capture('largefile')


def check_bitmap(initial):
    with (out / 'largefile-bitmap.log').open('w', buffering=1) as audit:
        print('blocks  free_before  free_written  free_deleted  index  bitmap+types', file=audit)
        for n in (11, 12, 15, 267, 268, 523, 524, 3940, 65803):
            command(f'bigcheck {n} pause', 'enter to unlink')
            written = snapshot('fs.img')
            assert f'PASS {n} blocks' in command('')
            deleted = snapshot('fs.img')
            index = int(n > 11) + (1 + (n - 267 + 255) // 256 if n > 267 else 0)
            before, during, after = [counts(x)[1] for x in (initial, written, deleted)]
            assert before - during == n + index
            assert counts(written)[3] == counts(initial)[3] - 1
            assert deleted == initial
            print(f'{n:6} {before:12} {during:13} {after:13} {index:6}  identical', file=audit)


def run():
    guest.expect_exact('$ ')
    if name == 'largefile':
        check_large()
    elif name == 'fsinfo':
        check_fsinfo()
    else:
        initial = snapshot('fs.img')
        assert 'ALL TESTS PASSED' in command('symlinkcheck')
        assert snapshot('fs.img') == initial
        console.capture(name)
        assert 'ALL TESTS PASSED' in command('symlinkcheck')
    if not args.screens:
        assert 'ALL TESTS PASSED' in command('usertests -q')
    print(name, 'OK', flush=True)


with tempfile.TemporaryDirectory() as tmp:
    shutil.copytree(args.source, Path(tmp) / 'xv6', ignore=shutil.ignore_patterns('.git'))
    os.chdir(Path(tmp) / 'xv6')
    with (out / (prefix + '-build.log')).open('w') as build:
        for opts in (['clean'], ['-j3', 'kernel/kernel', 'fs.img']):
            subprocess.run(['make', *opts], stdout=build, stderr=subprocess.STDOUT, check=True)
    line = subprocess.check_output(['make', '-n', 'CPUS=3', 'qemu'], text=True).splitlines()[-1]
    opts = shlex.split(line)
    with (out / (prefix + '-qemu.log')).open('w') as log:
        console = Console(log)
        guest = pexpect.spawn(opts[0], opts[1:], encoding='utf-8', codec_errors='replace',
                              timeout=1800)
        guest.logfile_read = console
        try:
            run()
            guest.sendcontrol('a')
            guest.send('x')
            guest.expect(pexpect.EOF, timeout=10)
        finally:
            guest.close(force=True)
