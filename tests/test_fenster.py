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
