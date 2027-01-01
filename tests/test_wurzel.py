"""Program start when Windows briefly cannot read the Tcl files. No real window."""
import tkinter as tk
import unittest

import fenster

LESEN = "Can't find a usable init.tcl in the following directories: couldn't read file"


class Wurzel(unittest.TestCase):
    def lauf(self, *folge):
        rest, gemeldet, pausen = list(folge), [], []

        def neu():
            x = rest.pop(0)
            if isinstance(x, Exception):
                raise x
            return x

        try:
            o = fenster.wurzel(neu, gemeldet.append, pausen.append)
        except SystemExit as e:
            o = e.code
        return o, gemeldet, pausen, len(rest)

    def test_normal_ohne_warten(self):
        self.assertEqual(self.lauf("Fenster", "zu viel"), ("Fenster", [], [], 1))

    def test_kurz_gesperrt(self):
        self.assertEqual(self.lauf(tk.TclError(LESEN), "Fenster"), ("Fenster", [], [0.5], 0))

    def test_dauerhaft_mit_meldung(self):
        o = self.lauf(tk.TclError(LESEN), tk.TclError(LESEN), "zu viel")
        self.assertEqual(o, (2, [LESEN], [0.5], 1))

    def test_anderer_fehler_ohne_zweiten_versuch(self):
        o = self.lauf(tk.TclError("no display name"), "zu viel")
        self.assertEqual(o, (2, ["no display name"], [], 1))


if __name__ == "__main__":
    unittest.main()
