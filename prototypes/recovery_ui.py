"""Read recovery evidence without starting a connector or an app."""
import curses
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor


@lru_cache(maxsize=1)
def boot_id():
    result = subprocess.run(['/usr/sbin/sysctl', '-n', 'kern.bootsessionuuid'],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ''


def startup_status(root):
    try:
        job = subprocess.run(['/bin/launchctl', 'print', 'system/io.burrow.recovery'],
                             capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return 'Startup job unknown'
    if job.returncode:
        return 'Startup job not detected · see docs/cli.md'
    if str(root) not in job.stdout:
        return 'Startup job uses another home · see docs/cli.md'
    return 'Startup job loaded'


def read_state(root):
    def read(name):
        path = root / name
        return json.loads(path.read_text()) if path.exists() else {}
    return read('managed.json'), read('recovery.json')


def summary(state, host, url):
    plans, report = state
    plan = plans.get(host, {})
    managed = plan.get('origin') == url
    entry = report.get('apps', {}).get(host, {})
    if entry.get('origin') != url or not boot_id() or report.get('boot') != boot_id():
        return managed, 'Unchecked'
    if entry.get('plan', {}) != plan:
        return managed, 'Unchecked'
    if 'local' not in entry or 'public' not in entry:
        return managed, 'Checking'
    if entry['local'] is not True:
        return managed, 'Local fail' if entry['local'] is False else 'Error'
    if entry['public'] is not True:
        return managed, 'HTTPS fail' if entry['public'] is False else 'Error'
    return managed, 'Online'


def configure(root, host, mode, fields):
    cli = Path(__file__).resolve().parents[1] / 'burrow'
    cmd = [sys.executable, str(cli), '--root', str(root), 'recovery']
    if mode == 'detach':
        cmd.extend(['detach', host])
    elif mode == 'docker':
        cmd.extend(['manage', '--container', fields[0], host])
    else:
        cmd.extend(['manage', '--cwd', str(Path(fields[0]).expanduser()), host, '--', *shlex.split(fields[1])])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise ValueError((result.stderr or 'Could not save settings').strip().splitlines()[-1])


def panel(screen, root, host, url, parent='Apps'):
    """Return True to pop directly to the app list from nested details."""
    from .controls import Actions, NAV, ink, move
    choice = 0
    enter = (10, 13, curses.KEY_ENTER)
    mode = 'view'
    fields = []
    message = ''
    confirm = False
    pending = None
    pool = ThreadPoolExecutor(max_workers=1)
    startup = pool.submit(startup_status, root)
    try:
        while True:
            if pending and pending.done():
                try:
                    pending.result()
                    message = 'Saved. Running processes were left alone.'
                    mode = 'view'
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    message = str(exc)
                pending = None
            state = read_state(root)
            managed, status = summary(state, host, url)
            report = state[1]
            entry = report.get('apps', {}).get(host, {})
            h, w = screen.getmaxyx()
            screen.erase()

            def put(y, value, style=0, x=2):
                if y < h and x < w-1:
                    screen.addnstr(y, x, value, w-x-1, style)

            bold = curses.A_BOLD
            actions = Actions(screen)
            keys = [ord('x'), 27] if managed else [ord('n'), ord('d'), 27]
            if parent == 'Details':
                keys.append(ord('l'))
            choice = min(choice, len(keys)-1)
            put(1, 'Recovery  /  ' + host, ink(1))
            put(3, 'Burrow managed' if managed else 'External · health checks only')
            put(4, 'Latest recovery check this boot: ' + status, ink(2 if status == 'Online' else 4))
            if status != 'Unchecked':
                put(5, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(report['time'])) +
                    '   ' + entry.get('startup', 'external'))
            put(6, startup.result() if startup.done() else 'Checking startup job…', curses.A_DIM)
            if mode == 'view':
                if managed:
                    plan = state[0][host]
                    put(8, plan.get('container', plan.get('cwd', '')))
                    actions.add(9, 2, '[x Disable recovery]', ord('x'), choice == 0, 3)
                    put(11, 'Tab / arrows select   Enter run   Esc back', curses.A_DIM)
                else:
                    put(8, 'Choose how Burrow should start this app:')
                    actions.add(9, 2, '[n Native command]', ord('n'), choice == 0)
                    actions.add(9, 23, '[d Docker container]', ord('d'), choice == 1)
                    put(11, 'Tab / arrows select   Enter run   Esc back', curses.A_DIM)
                put(12, 'Check now: r in dashboard · see live health there.')
            else:
                put(8, 'Stop future launches? The app keeps running.' if mode == 'detach'
                    else 'Review startup settings. Keep secrets out of arguments.')
                for i, label in enumerate(labels):
                    put(9+i, label)
                    put(9+i, fields[i][-(w-18):].ljust(w-18),
                        curses.A_REVERSE if focus == i else curses.A_UNDERLINE, 16)
                actions.add(12, 2, '[Confirm]' if confirm else '[Review]', 10, focus == len(fields), 4 if confirm else 2)
                put(12, 'Tab move   Enter select   Esc cancel', curses.A_DIM, x=14)
            put(h-4, message, bold)
            if pending:
                put(h-2, 'Saving…', ink(4))
            else:
                if mode == 'view':
                    actions.add(h-2, 2, f'[Esc Back to {parent}]', 27, choice == keys.index(27))
                    if parent == 'Details':
                        actions.add(h-2, 27, '[l App list]', ord('l'), choice == keys.index(ord('l')))
                else:
                    actions.add(h-2, 2, '[Esc Cancel to Recovery]', 27, focus == len(fields)+1)
            if h < 18 or w < 55:
                screen.erase()
                put(0, 'Resize to 55 x 18. Esc returns.')
            screen.refresh()
            key = screen.getch()
            if key == -1 or pending:
                continue
            if key == curses.KEY_MOUSE:
                try:
                    _, x, y, _, button = curses.getmouse()
                except curses.error:
                    continue
                if not button & curses.BUTTON1_PRESSED:
                    continue
                if mode != 'view' and 2 <= x < w-2 and 9 <= y < 9 + len(fields):
                    focus = y-9
                    continue
                key = actions.hit(x, y)
                if key is None:
                    continue
                if mode == 'view':
                    choice = keys.index(key)
            elif mode == 'view':
                if key in NAV:
                    choice = move(choice, key, len(keys))
                    continue
                if key in enter:
                    key = keys[choice]
            elif key in enter and focus == len(fields)+1:
                key = 27
            if key in (27, 3):
                if mode == 'view':
                    return
                mode, message, confirm = 'view', '', False
                fields = []
                choice = keys.index(27)
                continue
            if h < 18 or w < 55:
                continue
            if mode == 'view':
                if key == ord('l') and parent == 'Details':
                    return True
                if managed and key == ord('x'):
                    mode, labels = 'detach', []
                elif not managed and key == ord('n'):
                    mode, labels = 'native', ['Folder', 'Command']
                elif not managed and key == ord('d'):
                    mode, labels = 'docker', ['Container']
                else:
                    continue
                fields = [''] * len(labels)
                focus, confirm, message = 0, False, ''
            elif key in (10, 13, curses.KEY_ENTER):
                if any(not field.strip() for field in fields):
                    message = 'Complete every field.'
                elif not confirm:
                    message = 'Confirm this startup change for ' + host + '?'
                    confirm = True
                else:
                    pending = pool.submit(configure, root, host, mode, fields.copy())
                    message, confirm = 'Saving…', False
            elif key in NAV:
                focus = move(focus, key, len(fields)+2)
            elif focus < len(fields) and (key in (127, 8, curses.KEY_BACKSPACE) or 32 <= key <= 126):
                confirm, message = False, ''
                fields[focus] = fields[focus][:-1] if key in (127, 8, curses.KEY_BACKSPACE) else fields[focus] + chr(key)
    finally:
        pool.shutdown(wait=False)
