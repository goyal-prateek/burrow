import curses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from prototypes import tui


class DashboardTest(unittest.TestCase):
    def test_mouse_and_keyboard(self):
        apps = [(f'app{i}.example.com', f'http://127.0.0.1:{3000+i}') for i in range(20)]
        screen = Mock()
        screen.getmaxyx.return_value = (24, 80)
        screen.getch.side_effect = [
            curses.KEY_DOWN, 9, 9, 9, 10, 27, curses.KEY_MOUSE, 9, 9, 9, curses.KEY_MOUSE, 10,
            curses.KEY_MOUSE, 9, 10, ord('q')]
        clicks = [(0, x, y, 0, curses.BUTTON1_PRESSED)
                  for x, y in [(3, 6), (48, 16), (3, 2)]]
        with tempfile.TemporaryDirectory() as directory, patch.multiple(
                curses, curs_set=Mock(), mouseinterval=Mock(), mousemask=Mock(),
                has_colors=lambda: False, getmouse=Mock(side_effect=clicks)), patch.multiple(
                tui, origin_ok=lambda url: True, public_ok=lambda host: True,
                mac_ok=lambda host: True), patch('prototypes.resources.describe', return_value=[]), \
                patch.object(tui, 'details') as details, patch('prototypes.recovery_ui.panel') as panel, \
                patch.object(tui, 'add_app', return_value=None) as add, patch.object(tui.subprocess, 'Popen') as preview:
            tui.dashboard(screen, apps, Path(directory), 'example.com', 'cloudflared')
            self.assertEqual(details.call_args.args[2], apps[1][0])
            # Enter repeats the clicked Recovery action, not the old Details focus.
            self.assertEqual(panel.call_count, 2)
            self.assertEqual(panel.call_args.args[2], apps[2][0])
            details.assert_called_once()
            add.assert_called_once()
            self.assertEqual(preview.call_args.args[0][-1], apps[2][0])


class ControlTests(unittest.TestCase):
    def test_button_edges(self):
        from prototypes.controls import Actions
        screen = Mock()
        screen.getmaxyx.return_value = (24, 80)
        actions = Actions(screen)
        actions.add(11, 2, '[d Set Docker limits]', ord('d'), True)
        self.assertEqual(actions.hit(2, 11), ord('d'))
        self.assertEqual(actions.hit(22, 11), ord('d'))
        self.assertIsNone(actions.hit(23, 11))
        self.assertIsNone(actions.hit(2, 12))
        self.assertTrue(screen.addstr.call_args.args[-1] & curses.A_REVERSE)

    def test_details_mouse_and_keyboard(self):
        screen = Mock()
        screen.getmaxyx.return_value = (24, 80)
        mouse = curses.KEY_MOUSE
        screen.getch.side_effect = [10, mouse, mouse, 9, 9, 9, 9, 10, mouse, 9, 9, 10]
        clicks = [(0, x, y, 0, curses.BUTTON1_PRESSED)
                  for x, y in [(13, 3), (22, 11), (6, 3)]]
        with tempfile.TemporaryDirectory() as directory, patch.object(
                curses, 'getmouse', side_effect=clicks), patch(
                'prototypes.recovery_ui.panel') as panel, patch(
                'prototypes.resources.describe', return_value=[]), patch(
                'prototypes.resources.save') as save:
            tui.details(screen, Path(directory), 'test.example.com', 'http://127.0.0.1:3000')
            self.assertEqual(panel.call_count, 3)
            save.assert_not_called()
            self.assertTrue(any(call.args[2] == '[Review]' for call in screen.addstr.call_args_list))


class RecoveryNavigationTest(unittest.TestCase):
    def test_mixed_cancel_back_and_list(self):
        from prototypes import recovery_ui
        screen = Mock()
        screen.getmaxyx.return_value = (24, 80)
        mouse = curses.KEY_MOUSE
        with tempfile.TemporaryDirectory() as d, patch.object(
                recovery_ui, 'startup_status', return_value='Inactive'), patch.object(
                recovery_ui, 'configure') as configure, patch.object(
                curses, 'getmouse', side_effect=[
                    (0, x, y, 0, curses.BUTTON1_PRESSED)
                    for x, y in [(28, 9), (5, 22), (4, 9), (29, 22)]]):
            screen.getch.side_effect = [mouse, mouse, 10]
            self.assertIsNone(recovery_ui.panel(screen, Path(d), 'a.example.com', 'http://127.0.0.1:3000'))
            screen.getch.side_effect = [mouse, 27, mouse]
            self.assertTrue(recovery_ui.panel(screen, Path(d), 'a.example.com',
                                              'http://127.0.0.1:3000', parent='Details'))
            configure.assert_not_called()
