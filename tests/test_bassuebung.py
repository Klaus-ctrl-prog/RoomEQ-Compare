"""The lesson runs with no device, user data, or network."""
from pathlib import Path
import runpy
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import bassuebung as u
import fenster


class Bass(unittest.TestCase):
    def test_leiser_ist_keine_kuerzere_fahne(self):
        z = u.auswerten((5, -7), (2, -10))
        self.assertEqual((z.pegel, z.fehler, z.spät), (-3, -3, 0))
        self.assertEqual(z.art, "gleich")
        self.assertEqual(u.auswerten((5, -7), (2, -14)).art, "weniger")
        self.assertEqual(u.auswerten((5, -7), (2, -8)).art, "mehr")
        self.assertEqual(u.auswerten((-1, -7), (-3, -9)).fehler, 2)

    def test_luecken(self):
        for paar in ((None, -5), (0, None), (float("nan"), 0), (0, float("inf"))):
            with self.subTest(paar=paar):
                e = u.auswerten((1, -8), paar)
                self.assertIsNone(e.spät)
                self.assertEqual(e.art, "offen")
        e = u.auswerten((1, -8), (0, -11), zeit=False)
        self.assertEqual(e.pegel, -1)
        self.assertIsNone(e.spät)

    def test_gemeinsame_reserve(self):
        p = u.reserve()
        self.assertTrue(p["genau"])
        self.assertEqual(p["rate"], 48000)
        for s in p["seiten"].values():
            self.assertLessEqual(s["maximum_db"], -p["vorpegel_db"])
        self.assertGreater(-p["vorpegel_db"], 2)
        self.assertLess(-p["vorpegel_db"], 4)

    def test_echte_bedienwege(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        fenster.hide_test_window(root)
        main = runpy.run_path(str(ROOT / "RoomEQ-Compare.pyw"))["main"]

        def kinder(el):
            for k in el.winfo_children():
                yield k
                yield from kinder(k)

        def ablauf():
            start, = [k for k in kinder(root) if k.winfo_class() == "TButton"
                      and "Bass" in k.cget("text")]
            start.invoke()
            w, = [k for k in root.winfo_children() if isinstance(k, tk.Toplevel)]
            root.update_idletasks()
            self.assertFalse(w.winfo_ismapped())
            ansicht = w.ansicht
            for sprache, titel, offen in (("de", "Übung", "offen"), ("en", "Practice", "open")):
                ansicht.sprache[sprache].invoke()
                root.update_idletasks()
                self.assertIn(titel, w.title())
                self.assertEqual(len(ansicht.tabelle.get_children()), 4)
                self.assertNotIn(offen, ansicht.tabelle.item("0", "values"))
                for button in (ansicht.zeit, ansicht.band):
                    button.invoke()
                    self.assertIn(offen, ansicht.tabelle.item("0", "values"))
                    button.invoke()
                ansicht.tabelle.selection_set("1")
                ansicht.aktualisieren()
                self.assertIn("100", ansicht.erklaerung.get())
            ansicht.schliessen.invoke()
            self.assertFalse(w.winfo_exists())

        with patch.object(tk, "Tk", return_value=root), patch.object(tk.Toplevel, "deiconify"), \
             patch.object(root, "deiconify"), patch.object(root, "mainloop", side_effect=ablauf):
            main()
        for timer in root.tk.call("after", "info"):
            root.after_cancel(timer)
