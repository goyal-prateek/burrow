"""Shared terminal styles and action hit boxes."""
import curses

palette = {}


def ink(index):
    return palette.get(index, 0) | curses.A_BOLD


class Actions:
    def __init__(self, screen):
        self.screen = screen
        self.targets = []

    def add(self, y, x, label, key, focused=False, color=1):
        h, w = self.screen.getmaxyx()
        if y >= h or x + len(label) >= w:
            return
        style = ink(color) | (curses.A_REVERSE if focused else 0)
        self.screen.addstr(y, x, label, style)
        self.targets.append((y, x, x + len(label), key))

    def hit(self, x, y):
        return next((key for row, left, end, key in self.targets
                     if row == y and left <= x < end), None)


def move(index, key, count):
    step = -1 if key in (curses.KEY_UP, curses.KEY_LEFT, curses.KEY_BTAB) else 1
    return (index + step) % count


NAV = (9, curses.KEY_UP, curses.KEY_DOWN, curses.KEY_LEFT, curses.KEY_RIGHT, curses.KEY_BTAB)
