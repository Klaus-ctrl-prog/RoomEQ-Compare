"""Initial window placement. Never move the window after the initial layout."""
from __future__ import annotations

import gc
import sys
import threading
import time
import tkinter as tk


def start_worker(target, *args):
    """Release cycles from earlier, destroyed Tk views on the Tk thread.

    Pass only plain data, events and queues. A worker must never own a widget,
    even indirectly through a bound method, a closure or an exception.
    """
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Start workers on the UI thread")
    gc.collect()
    thread = threading.Thread(target=target, args=args, daemon=False)
    thread.start()
    return thread


def work_area(win):
    width, height = win.winfo_screenwidth(), win.winfo_screenheight()
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):
            # SPI_GETWORKAREA returns the primary monitor excluding the taskbar.
            return (rect.left, rect.top, min(rect.right - rect.left, width),
                    min(rect.bottom - rect.top, height))
    return 0, 0, width, height


def wurzel(neu=None, melden=None, warten=time.sleep):
    """Open the main window. Retry once if Windows briefly cannot read the Tcl files."""
    neu = neu or tk.Tk
    for versuch in (1, 2):
        try:
            return neu()
        except tk.TclError as exc:
            if versuch == 1 and any(n in str(exc) for n in ("init.tcl", "tk.tcl")):
                warten(0.5)
                continue
            (melden or _startfehler)(str(exc))
            raise SystemExit(2) from exc


def _startfehler(grund):
    """Tk is unavailable here, so use the plain Windows message box."""
    text = ("RoomEQ-Compare konnte kein Fenster öffnen. Bitte noch einmal starten.\n"
            "RoomEQ-Compare could not open a window. Please start it again.\n\n" + grund[:400])
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "RoomEQ-Compare", 0x10)
    elif sys.stderr:
        print(text, file=sys.stderr)


def place(win, width, height, min_width, min_height):
    x, y, w, h = work_area(win)
    # Geometry uses client dimensions but the offset refers to the outer frame.
    scale = max(1.0, float(win.tk.call("tk", "scaling")) * 0.75)
    mw, mh = max(1, w - round(24 * scale)), max(1, h - round(62 * scale))
    win.minsize(min(min_width, mw), min(min_height, mh))
    win.geometry(f"{min(width, mw)}x{min(height, mh)}+{x}+{y}")


def hide_test_window(win):
    """Keep test windows withdrawn, including while Tk runs idle callbacks."""
    win.withdraw()
    win.attributes("-alpha", 0.0)
    if sys.platform == "win32":
        win.attributes("-disabled", True)
        win.attributes("-toolwindow", True)
        _init_hidden_host(win)
    if win.state() != "withdrawn" or float(win.attributes("-alpha")) != 0.0:
        raise RuntimeError("Hidden test window required")


def _init_hidden_host(host):
    """Let Tk initialise its first Windows wrapper inside an unmanaged frame."""
    # Even a withdrawn first window can be activated by Tk 8.6.15
    # (tkWinWm.c, UpdateWrapper). Defer the host until Tk has initialised
    # an embedded child instead. Its container is never packed or mapped.
    container = tk.Frame(host, container=True)
    child = tk.Toplevel(host, use=container.winfo_id())
    host.transient(child)
    host.update_idletasks()
    host.transient("")
    child.destroy()
    container.destroy()
    host.update_idletasks()
    if host.state() != "withdrawn" or host.winfo_ismapped():
        raise RuntimeError("Hidden test host required")
