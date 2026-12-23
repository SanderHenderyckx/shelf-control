"""Optional styling for the command-line interface.

This module only formats text; the application also works in plain text.
"""

# Generated with ChatGPT Dot. I tested the terminal output but did not review the source code.

import atexit
import os
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def _enable_windows_colors():
    """Enable escape-sequence colors in the current Windows console only."""
    from ctypes import WinDLL, byref, wintypes
    from msvcrt import get_osfhandle

    try:
        handle = get_osfhandle(sys.stdout.fileno())
        kernel = WinDLL("kernel32")
        kernel.GetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.LPDWORD)
        kernel.GetConsoleMode.restype = wintypes.BOOL
        kernel.SetConsoleMode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.SetConsoleMode.restype = wintypes.BOOL
        previous = wintypes.DWORD()
        if not kernel.GetConsoleMode(handle, byref(previous)):
            return False

        # Process ordinary control characters and ANSI sequences.
        mode = previous.value | 0x0001 | 0x0004
        if mode == previous.value:
            return True
        if not kernel.SetConsoleMode(handle, mode):
            return False
    except (OSError, ValueError):
        return False

    atexit.register(kernel.SetConsoleMode, handle, previous.value)
    return True


def _accent(text, code):
    """Apply terminal styling only where it is supported."""
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return text
    if os.environ.get("TERM") == "dumb":
        return text
    if os.name == "nt" and not _enable_windows_colors():
        return text
    return f"\033[{code}m{text}\033[0m"


def format_heading(text):
    """Emphasize a screen title."""
    return _accent(text, 1)


def format_prompt(text):
    """Show an active input prompt in yellow."""
    return _accent(text, 33)


def format_error(text):
    """Show an error in red."""
    return _accent(text, 31)
