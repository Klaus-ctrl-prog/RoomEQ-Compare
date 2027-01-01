"""Check the real layout while preventing activation of the test window."""
import runpy
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch


class Fenster(unittest.TestCase):
    def test_arbeitsbereich(self):
        path = Path(__file__).resolve().parents[1] / "RoomEQ-Compare.pyw"
        main = runpy.run_path(str(path))["main"]
        import fenster

        root = tk.Tk()
        self.addCleanup(root.destroy)
        fenster.hide_test_window(root)
        seen = []

        def layout():
            root.update()
            self.assertEqual(float(root.attributes("-alpha")), 0.0)
            self.assertFalse(root.winfo_ismapped())
            self.assertEqual(root.state(), "withdrawn")
            self.assertGreater(root.winfo_width(), 1)
            if root.tk.call("tk", "windowingsystem") == "win32":
                import ctypes

                user = ctypes.WinDLL("user32")
                user.GetActiveWindow.restype = ctypes.c_void_p
                self.assertIsNone(user.GetActiveWindow())
            self.assertTrue(root.geometry().endswith("+32+40"), root.geometry())
            self.assertLessEqual(root.winfo_rootx() + root.winfo_width(), 32 + 840)
            self.assertLessEqual(root.winfo_rooty() + root.winfo_height(), 40 + 575)
            self.assertFalse(root.attributes("-topmost"))
            root.geometry("+48+72")
            root.update()
            self.assertTrue(root.geometry().endswith("+48+72"))
            seen.append(True)

        with (patch.object(tk, "Tk", return_value=root),
              patch.object(fenster, "work_area", return_value=(32, 40, 840, 575)),
              patch.object(root, "deiconify") as show,
              patch.object(root, "mainloop", side_effect=layout)):
            main()
            show.assert_called_once_with()
        # The main loop was mocked. Do not leave Tk timers for the next window.
        for timer in root.tk.call("after", "info"):
            root.after_cancel(timer)
        self.assertEqual(seen, [True])

    def test_cycles_are_released_on_owner_before_worker(self):
        import gc
        import threading

        import fenster

        owner = threading.get_ident()
        disposed = []
        ran = []

        class Cycle:
            def __del__(self):
                disposed.append(threading.get_ident())

        def collect():
            ran.append(threading.get_ident())
            gc.collect()

        cycle = Cycle()
        cycle.ref = cycle
        del cycle
        task = fenster.start_worker(collect)
        task.join(timeout=10)
        self.assertFalse(task.is_alive())
        self.assertEqual(len(ran), 1)
        self.assertNotEqual(ran[0], owner)
        self.assertEqual(disposed, [owner])

    def test_close_reopen_and_quit_during_evaluation(self):
        import gc
        import threading
        import time

        import fenster
        import platzfenster

        root = tk.Tk()
        fenster.hide_test_window(root)
        main = runpy.run_path(str(Path(__file__).resolve().parents[1] / "RoomEQ-Compare.pyw"))["main"]
        views = []
        errors = []
        root.report_callback_exception = lambda *exc: errors.append(exc[0])
        real = platzfenster.Seats
        entered, release = threading.Event(), threading.Event()

        def make(*args, **kwargs):
            view = real(*args, **kwargs, hidden=True)
            views.append(view)
            return view

        def hold(*args):
            entered.set()
            if not release.wait(timeout=15):
                raise ValueError("timeout")
            gc.collect()
            raise platzfenster.Halt()

        def wait(done):
            end = time.monotonic() + 12
            while not done():
                root.update()
                self.assertLess(time.monotonic(), end)
                time.sleep(0.01)

        def buttons(node):
            for w in node.winfo_children():
                if w.winfo_class() == "TButton":
                    yield w
                yield from buttons(w)

        def run():
            launch, = [b for b in buttons(root) if "Multiple seats" in b.cget("text")]
            launch.invoke()
            first, = views
            with patch.object(platzfenster.data, "load", hold):
                first.example()
                wait(entered.is_set)
                first.close()
                first.close()
                self.assertTrue(first.stop.is_set())
                self.assertFalse(first.win.winfo_ismapped())
                launch.invoke()
                second = views[1]
                self.assertIsNot(second.stop, first.stop)
                release.set()
                wait(lambda: not first.win.winfo_exists())
            self.assertIsNone(first.thread)
            self.assertIsNone(first.batch)
            second.example()
            wait(lambda: not second.busy)
            self.assertTrue(second.batch)
            entered.clear()
            release.clear()
            with patch.object(platzfenster.compare, "evaluate", hold):
                second.run()
                wait(entered.is_set)
                root.tk.call(root.protocol("WM_DELETE_WINDOW"))
                self.assertTrue(second.stop.is_set())
                self.assertTrue(second.thread.is_alive())
                release.set()
                wait(lambda: not second.busy)
                self.assertIsNone(second.thread)
                self.assertIsNone(second.report)
                wait(lambda: not root.children)

        try:
            with (patch.object(fenster, "wurzel", return_value=root),
                  patch.object(root, "deiconify"),
                  patch.object(platzfenster, "Seats", make),
                  patch.object(root, "mainloop", run)):
                main()
            self.assertEqual(errors, [])
            self.assertFalse(root.children)
        finally:
            release.set()
            if root.children:
                for v in views:
                    if not v.closed:
                        v.close()
                    if v.thread is not None:
                        v.thread.join(timeout=15)
                for timer in root.tk.call("after", "info"):
                    root.after_cancel(timer)
                root.destroy()
