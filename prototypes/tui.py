"""Route dashboard and app details for Burrow."""
import curses
import os
from pathlib import Path
import socket
import sys
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from .controls import Actions, NAV, ink, move, palette
from .verify_dns import lookup, probe


HEALTH_INTERVAL = 30


def routes(lines):
    apps = []
    host = None
    for line in lines:
        field = line.strip()
        if field.startswith('- hostname:'):
            host = field.split()[-1]
        elif host and field.startswith('service:'):
            apps.append((host, field.split()[-1]))
            host = None
    return apps


def origin_ok(url):
    return subprocess.run(['curl', '-fsS', '--max-time', '4', '-o', '/dev/null', '--', url],
                          capture_output=True).returncode == 0


def public_ok(host):
    for server in ('1.1.1.1', '8.8.8.8'):
        addresses = lookup(server, host, 'A')[1]
        if addresses:
            return any(probe(host, ip) for ip in addresses)
    return False


def mac_ok(host):
    try:
        return bool(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
    except socket.gaierror:
        return False


def dashboard(screen, apps, root, domain, binary):
    from .recovery_ui import panel, read_state, summary
    snapshot = ({}, {})
    next_read = 0
    # Distinguish a lone Escape from an arrow or mouse sequence promptly.
    if hasattr(curses, 'set_escdelay') and 'ESCDELAY' not in os.environ:
        curses.set_escdelay(80)
    curses.curs_set(0)
    # ncurses can defer refresh when another input is already queued.
    # Finish painting the active pane before dispatching the next click.
    if hasattr(curses, 'typeahead'):
        try:
            curses.typeahead(-1)
        except curses.error:
            pass
    screen.timeout(120)
    curses.mouseinterval(0)
    curses.mousemask(curses.BUTTON1_PRESSED)
    palette.clear()
    colors = palette
    if curses.has_colors() and 'NO_COLOR' not in os.environ:
        curses.use_default_colors()
        for i, color in enumerate([curses.COLOR_CYAN, curses.COLOR_GREEN,
                                   curses.COLOR_RED, curses.COLOR_YELLOW], 1):
            curses.init_pair(i, color, -1)
            colors[i] = curses.color_pair(i)

    def draw(y, x, value, style=0):
        if 0 <= y < height and x < width - 1:
            screen.addnstr(y, x, value, width - x - 1, style)

    pool = ThreadPoolExecutor(max_workers=9)
    jobs = {}
    selected = start = 0
    previews = {}
    messages = {}
    from .resources import describe, settings
    metrics = {}
    readings = ThreadPoolExecutor(max_workers=1)
    reading = reading_host = None
    refresh_at = 0
    focus = -1

    def measure(host, url):
        if not root:
            return ['Sample app · simulated readings', 'CPU: 0.03 cores', 'RAM: 18 MiB']
        return describe(settings(root, host, url), url)

    def open_app(host):
        if host in previews:
            return
        cli = Path(__file__).resolve().parents[1] / 'burrow'
        try:
            previews[host] = subprocess.Popen(
                [sys.executable, str(cli), 'open', host], start_new_session=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            messages[host] = 'Opening https://' + host + '…'
        except OSError:
            messages[host] = 'Could not launch preview. Try burrow open ' + host


    def record_finish(job):
        job.finished_at = time.monotonic()

    def check(index):
        if index in jobs and any(not job.done() for job in jobs[index][0]):
            return
        host, url = apps[index]
        if root:
            checks = [pool.submit(origin_ok, url), pool.submit(public_ok, host), pool.submit(mac_ok, host)]
        else:
            checks = [pool.submit(bool, value) for value in (True, index != 2, True)]
        jobs[index] = (checks, time.monotonic())
        for job in jobs[index][0]:
            job.add_done_callback(record_finish)

    try:
        while True:
            now = time.monotonic()
            for index in range(len(apps)):
                if index not in jobs or now - jobs[index][1] >= HEALTH_INTERVAL:
                    check(index)
            height, width = screen.getmaxyx()
            screen.erase()
            cyan = colors.get(1, 0) | curses.A_BOLD
            if now >= next_read and root:
                try:
                    snapshot = read_state(root)
                except (ValueError, OSError) as exc:
                    draw(2, 2, str(exc))
                next_read = now + 2
            for name, process in list(previews.items()):
                if process.poll() is not None:
                    del previews[name]
                    messages[name] = 'Browser session finished' if not process.returncode else 'Preview failed'
            split = min(42, width-33, max(29, width // 3))
            right = split + 3
            count = max(1, height - 7)
            start = max(min(start, selected), selected-count+1)
            controls = Actions(screen)
            draw(1, 2, 'Burrow', cyan)
            draw(1, 11, f'{len(apps)} apps', curses.A_DIM)
            draw(3, 2, 'APPS', curses.A_DIM)
            draw(3, split-9, 'HTTPS', curses.A_DIM)
            if root:
                controls.add(2, 2, '[+ Add app]', ord('a'))
            else:
                draw(2, 2, 'DEMO · read only', curses.A_BOLD)
            for y in range(1, height-2):
                draw(y, split, '│', curses.A_DIM)

            def status(job, pos):
                if not job.done():
                    return 'Checking', 4
                if job.exception():
                    return 'Error', 3
                if job.result():
                    return ['Up', 'Live', 'Ready'][pos], 2
                return ['Down', 'Failed', 'Failed'][pos], 3

            for index in range(start, min(start+count, len(apps))):
                name = apps[index][0]
                y = 4 + index-start
                active = selected == index
                style = curses.A_REVERSE if active else 0
                if active:
                    screen.hline(y, 0, ' ', split, style)
                label, color = status(jobs[index][0][1], 1)
                draw(y, 0, ('> ' if active else '  ') + name[:split-12], style)
                draw(y, split-9, label, style or colors.get(color, 0))

            host, url = apps[selected] if apps else ('', '')
            actions = []
            if apps:
                managed, recovery_status = summary(snapshot, host, url)
                checks, started = jobs[selected]
                draw(1, right, host, cyan)
                draw(2, right, url, curses.A_DIM)
                for pos, title in enumerate(('Origin', 'Public HTTPS', 'Mac DNS')):
                    label, color = status(checks[pos], pos)
                    draw(4+pos, right, title)
                    draw(4+pos, right+16, label, colors.get(color, 0) | curses.A_BOLD)
                draw(7, right, ('Burrow managed' if managed else 'External') if root else 'Demo')
                draw(7, right+16, recovery_status + ' this boot' if root else 'Read only')
                if all(hasattr(job, 'finished_at') for job in checks):
                    age = int(now - max(job.finished_at for job in checks))
                    stamp = f'Last checked {max(0,age)}s ago'
                else:
                    stamp = 'Checking health…'
                draw(8, right, stamp + f' · Every {HEALTH_INTERVAL}s', curses.A_DIM)
                if reading and reading.done():
                    try:
                        data = reading.result()
                    except (OSError, ValueError, subprocess.SubprocessError) as exc:
                        data = ['Usage unavailable · listener offline'] if str(exc).startswith('Command failed: lsof') else [str(exc)]
                    if reading_host == host:
                        metrics[host] = data
                    reading = None
                if not reading and (reading_host != host or now >= refresh_at):
                    reading_host = host
                    refresh_at = now + 4
                    reading = readings.submit(measure, host, url)
                for offset, value in enumerate(metrics.get(host, ['Reading usage…'])):
                    draw(10+offset, right, value)
                actions = [('Open', 'o'), ('Check', 'r')] if root else [('Check', 'r')]
                if root:
                    actions += [('Details', 'e'), ('Recovery', 'b')]
                for i, (label, action) in enumerate(actions):
                    controls.add(15+i//2, right + (i%2)*15, f'[{action} {label}]', ord(action), focus == i)
                draw(height-3, right, messages.get(host, ''), colors.get(4, 0))
            else:
                draw(4, right, 'Press a to publish your first app.', cyan)
            draw(height-2, 2, '↑↓ Select  Tab Focus  Enter Run  Esc List  q Quit' +
                 ('   a Add  o Open  r Check  b Recovery' if width >= 91 and root else ''), curses.A_BOLD)
            if width < 60 or height < 20:
                screen.erase()
                draw(0, 0, 'Resize to 60 x 20 or larger. q quits.')
            screen.refresh()
            key = screen.getch()
            if key in (ord('q'), 3):
                break
            if width < 60 or height < 20 or key == -1:
                continue
            if key == curses.KEY_MOUSE:
                try:
                    _, x, y, _, pressed = curses.getmouse()
                except curses.error:
                    continue
                if not pressed & curses.BUTTON1_PRESSED:
                    continue
                if x < split and 4 <= y < 4 + min(count, len(apps)-start):
                    selected = start + y - 4
                    focus = -1
                    check(selected)
                    continue
                key = controls.hit(x, y)
                if key is None:
                    continue
                focus = next((i for i, (_, shortcut) in enumerate(actions)
                              if ord(shortcut) == key), -1)
            if key in (ord('a'), ord('A')) and root:
                result = add_app(screen, root, domain, binary, apps)
                if result:
                    selected = len(apps)-1
                    messages[apps[selected][0]] = result
                focus = -1
                continue
            if not apps:
                continue
            if key in (10, 13, curses.KEY_ENTER):
                key = ord(actions[focus][1] if focus >= 0 else ('e' if root else 'r'))
            if key in (27, curses.KEY_LEFT):
                focus = -1
            elif key in (9, curses.KEY_BTAB):
                step = 1 if key == 9 else -1
                focus = (focus + 1 + step) % (len(actions)+1) - 1
            elif key == curses.KEY_RIGHT:
                focus = 0 if focus < 0 else min(len(actions)-1, focus+1)
            elif ord('1') <= key <= ord('9') and key-ord('1') < len(apps):
                selected, focus = key-ord('1'), -1
            elif key in (curses.KEY_UP, ord('k'), curses.KEY_DOWN, ord('j')):
                step = -1 if key in (curses.KEY_UP, ord('k')) else 1
                if focus >= 0:
                    focus = (focus + step) % len(actions)
                else:
                    selected = max(0, min(len(apps)-1, selected+step))
            elif key == ord('e') and root:
                details(screen, root, host, url)
                next_read = refresh_at = 0
            elif key in (ord('b'), ord('B')) and root:
                panel(screen, root, host, url)
                next_read = 0
                check(selected)
            elif key in (ord('o'), ord('O')) and root:
                open_app(host)
            elif key == ord('r'):
                check(selected)
    finally:
        readings.shutdown(wait=False, cancel_futures=True)
        pool.shutdown(wait=False, cancel_futures=True)


def run(lines, root, domain, binary):
    apps = routes(lines)
    try:
        curses.wrapper(dashboard, apps, root, domain, binary)
    except KeyboardInterrupt:
        pass


def publish_port(root, binary, host, port):
    cli = Path(__file__).resolve().parents[1] / 'burrow'
    result = subprocess.run([sys.executable, str(cli), '--root', str(root), '--binary', binary,
                             'publish', host, str(port)], capture_output=True, text=True)
    if result.returncode and 'Published https://' + host not in result.stdout:
        raise ValueError((result.stderr or result.stdout or 'Publish failed').strip().splitlines()[-1])
    return 'Published' if not result.returncode else 'Published · verification pending'


def add_app(screen, root, domain, binary, apps):
    """Collect a new route independently of the selected app."""
    import re
    from urllib.parse import urlsplit

    fields = ['', '']
    focus = 0
    review = False
    error = ''
    enter = (10, 13, curses.KEY_ENTER)
    while True:
        h, w = screen.getmaxyx()
        screen.erase()

        def put(y, x, value, style=0):
            if y < h and x < w-1:
                screen.addnstr(y, x, value, w-x-1, style)

        actions = Actions(screen)
        put(1, 2, 'Burrow  /  Add app', ink(1))
        put(3, 2, 'Start your app locally, then enter its HTTP port.')
        for i, label in enumerate(['Local port', 'Subdomain']):
            put(5+i, 2, label)
            put(5+i, 16, fields[i][-(w-19):].ljust(w-19),
                curses.A_REVERSE if focus == i else curses.A_UNDERLINE)
        host = fields[1].lower() + '.' + domain
        put(8, 2, 'https://' + host if fields[1] else 'Example: blog.' + domain)
        put(9, 2, '→ http://127.0.0.1:' + fields[0])
        put(11, 2, 'Create public DNS and publish this app?' if review else error, ink(4 if review else 3))
        actions.add(13, 2, '[Publish]' if review else '[Review]', 10, focus == 2, 4 if review else 2)
        actions.add(13, 15, '[Cancel]', 27, focus == 3)
        put(13, 26, 'Tab move   Enter select', curses.A_DIM)
        if h < 15 or w < 52:
            screen.erase()
            put(0, 0, 'Resize to 52 x 15. Esc cancels.')
        screen.refresh()
        key = screen.getch()
        if key in (27, 3):
            return
        if key == -1 or h < 15 or w < 52:
            continue
        if key == curses.KEY_MOUSE:
            try:
                _, x, y, _, button = curses.getmouse()
            except curses.error:
                continue
            if not button & curses.BUTTON1_PRESSED:
                continue
            if y in (5, 6) and 2 <= x < w-3:
                focus = y-5
                continue
            key = actions.hit(x, y)
            if key is None:
                continue
        elif key in enter and focus == 3:
            key = 27
        if key == 27:
            return
        if key in NAV:
            focus = move(focus, key, 4)
            continue
        if focus >= 2 and key not in enter:
            continue
        if key in enter:
            if not fields[0].isdigit() or not 1 <= int(fields[0]) <= 65535:
                error, focus = 'Enter a port from 1 to 65535.', 0
            elif not fields[1]:
                focus, error = 1, 'Enter a name such as blog.'
            elif not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', fields[1].lower()):
                error, focus = 'Enter only the subdomain label.', 1
            elif any(name == host for name, _ in apps):
                error, focus = 'This hostname is already published.', 1
            elif any(urlsplit(url).port == int(fields[0]) for _, url in apps):
                error, focus = 'This port is already published.', 0
            elif not review:
                review = True
            else:
                put(11, 2, 'Publishing…'.ljust(w-3))
                screen.refresh()
                try:
                    status = publish_port(root, binary, host, int(fields[0]))
                    apps.append((host, f'http://127.0.0.1:{int(fields[0])}'))
                    return status
                except (ValueError, OSError) as exc:
                    error, review = str(exc), False
        elif key in (127, 8, curses.KEY_BACKSPACE):
            fields[focus] = fields[focus][:-1]
            review, error = False, ''
        elif 32 <= key <= 126 and len(fields[focus]) < (63 if focus else 5):
            if focus or 48 <= key <= 57:
                fields[focus] += chr(key)
                review, error = False, ''


def details(screen, root, host, url):
    from .resources import describe, settings, save


    choice = 0
    mode = 'view'
    fields = []
    stats = ['Reading usage…']
    message = ''
    confirmed = False
    focus = 0
    fresh = True
    pool = ThreadPoolExecutor(max_workers=2)
    reading = pending = None
    refresh = 0
    enter = (10, 13, curses.KEY_ENTER)
    try:
        while True:
            if pending and pending.done():
                try:
                    message = pending.result()
                    message = 'Limits updated'
                    mode = 'view'
                    refresh = 0
                    reading = None
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    message = str(exc)
                pending = None
            item = settings(root, host, url)
            if reading and reading.done():
                try:
                    stats = reading.result()
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    stats = [str(exc)]
                reading = None
            if reading is None and time.monotonic() >= refresh:
                reading = pool.submit(describe, item, url)
                refresh = time.monotonic() + 4
            h, w = screen.getmaxyx()
            screen.erase()

            def put(y, x, value, style=0):
                if y < h and x < w-1:
                    screen.addnstr(y, x, value, w-x-1, style)

            bold = curses.A_BOLD
            actions = Actions(screen)
            put(1, 2, 'Burrow  /  ' + host, ink(1))
            put(2, 2, url, curses.A_DIM)
            if mode == 'view':
                actions.add(3, 2, '[b Recovery]', ord('b'), choice == 0)
                put(3, 17, 'Startup settings', curses.A_DIM)
            for i, line in enumerate(stats):
                title, sep, value = line.partition(': ')
                if sep and title in ('CPU', 'RAM', 'Storage'):
                    put(5+i, 2, title, ink(1))
                    put(5+i, 13, value, ink(3) if 'OVER' in line else ink(2) if value[:1].isdigit() else curses.A_DIM)
                else:
                    put(4+i, 2, line, ink(4) if 'unavailable' in line.lower() else bold)
            if mode == 'view':
                put(9, 2, 'Docker limits' if item.get('docker') else 'Read-only usage · CPU and RAM caps require Docker.')
                label = '[d Edit Docker limits]' if item.get('docker') else '[d Set Docker limits]'
                actions.add(11, 2, label, ord('d'), choice == 1)
                put(12, 2, 'For a local container serving this port.', curses.A_DIM)
                put(13, 2, 'Tab / arrows select   Enter run   Esc back', curses.A_DIM)
            else:
                put(9, 2, 'Docker limits for this port · DNS stays unchanged')
                for i, label in enumerate(labels):
                    put(10+i, 2, label)
                    put(10+i, 16, fields[i][-(w-19):].ljust(w-19),
                        curses.A_REVERSE if focus == i else curses.A_UNDERLINE)
                actions.add(13, 2, '[Confirm]' if confirmed else '[Review]', 10,
                            focus == len(fields), 4 if confirmed else 2)
                put(13, 14, 'Tab move   Enter select   Esc cancel', curses.A_DIM)
            if len(message) > w-3:
                put(h-4, 2, message[:w-3], bold)
                put(h-3, 2, message[w-3:], bold)
            else:
                put(h-3, 2, message, bold)
            if pending:
                put(h-2, 2, 'Working…', ink(4))
            else:
                actions.add(h-2, 2, '[Esc Back]' if mode == 'view' else '[Esc Cancel]', 27,
                            choice == 2 if mode == 'view' else focus == len(fields)+1)

            if h < 18 or w < 55:
                screen.erase()
                put(0, 0, 'Resize to 55 x 18 or larger. Esc returns.')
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
                if mode != 'view' and 2 <= x < w-3 and 10 <= y < 10 + len(fields):
                    focus, fresh = y-10, True
                    continue
                key = actions.hit(x, y)
                if key is None:
                    continue
                if mode == 'view':
                    choice = (ord('b'), ord('d'), 27).index(key)
            elif mode == 'view':
                if key in NAV:
                    choice = move(choice, key, 3)
                    continue
                if key in enter:
                    key = (ord('b'), ord('d'), 27)[choice]
            elif key in enter and focus == len(fields)+1:
                key = 27
            if key in (27, 3) or (mode == 'view' and key == ord('q')):
                if mode == 'view':
                    return
                mode, message, confirmed = 'view', '', False
                continue
            if h < 18 or w < 55:
                continue
            if mode == 'view':
                if key == ord('b'):
                    from .recovery_ui import panel
                    if panel(screen, root, host, url, parent='Details') is True:
                        return
                    continue
                if key == ord('d'):
                    mode, labels = 'docker', ['Container', 'CPU cores', 'RAM MiB']
                    fields = [item.get('docker', '')] + [str(v) for v in item.get('values', [])[:2]]
                    if len(fields) == 1:
                        fields.extend(['', ''])
                else:
                    continue
                focus, fresh, confirmed, message = 0, True, False, ''
            elif key in enter:
                try:
                    if not all(fields):
                        raise ValueError('Enter container, CPU and RAM')
                    message = 'RAM cap may kill app. Swap included. Confirm?'
                    if not confirmed:
                        confirmed = True
                        continue
                    values = [fields[1], fields[2], item.get('values', [0]*3)[2]]
                    pending = pool.submit(save, root, host, url, values, item.get('directory', ''), fields[0])
                    message, confirmed = 'Applying changes…', False
                except ValueError as exc:
                    message = str(exc)
            elif key in NAV:
                focus = move(focus, key, len(fields)+2)
                fresh = True
            elif focus < len(fields) and (key in (127, 8, curses.KEY_BACKSPACE) or 32 <= key <= 126):
                confirmed, message = False, ''
                if key in (127, 8, curses.KEY_BACKSPACE):
                    fields[focus] = fields[focus][:-1]
                else:
                    fields[focus] = ('' if fresh else fields[focus]) + chr(key)
                fresh = False
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def welcome(screen, root):
    """Show first-run choices without creating tunnel state or querying DNS."""
    curses.curs_set(0)
    curses.mousemask(curses.BUTTON1_PRESSED)
    while True:
        h, w = screen.getmaxyx()
        screen.erase()
        actions = Actions(screen)
        if h >= 15 and w >= 55:
            screen.addstr(1, 2, 'Welcome to Burrow', curses.A_BOLD)
            screen.addstr(3, 2, 'Publish local apps from your Mac over HTTPS.')
            screen.addstr(5, 2, 'No routes configured in ' + str(root)[:w-28])
            actions.add(7, 2, '[Enter Explore demo]', 10, True)
            screen.addstr(9, 2, 'To publish your first app, run burrow setup.')
            screen.addstr(10, 2, 'Demo data stays local. No credentials required.', curses.A_DIM)
            actions.add(12, 2, '[q Quit]', ord('q'))
        else:
            screen.addnstr(0, 0, 'Resize to 55 x 15. q quits.', max(0, w-1))
        screen.refresh()
        key = screen.getch()
        if key == curses.KEY_MOUSE:
            try:
                _, x, y, _, pressed = curses.getmouse()
            except curses.error:
                continue
            if not pressed & curses.BUTTON1_PRESSED:
                continue
            key = actions.hit(x, y)
        if key in (ord('q'), 27, 3):
            return False
        if key in (10, 13, curses.KEY_ENTER) and h >= 15 and w >= 55:
            return True
