"""Two local text files in an isolated preview panel."""
from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import fenster
import schleife
import textvergleich


class Vorschau:
    def __init__(self, root, main, folder, stop, english, open_report):
        self.main = main
        self.folder = folder / "Vorschau"
        self.stop = stop
        self.english = english
        self.open_report = open_report
        self.running = False
        self.paths: list[Path | None] = [None, None]
        self.result = queue.Queue()
        self.frame = f = ttk.Frame(root, padding=16)
        self.status = tk.StringVar()
        self.labels = [tk.StringVar(value="–"), tk.StringVar(value="–")]
        ttk.Label(f, text="UNGEPRÜFT / UNVERIFIED", font=("Segoe UI", 15, "bold")).pack(anchor="w")
        self.reader = ttk.Label(f, wraplength=480)
        self.reader.pack(anchor="w")
        ttk.Label(f, text="Ein Platz, ein Kanal. Zwei Einzeltexte wählen.\n"
                  "One seat, one channel. Choose two separate text exports.").pack(anchor="w", pady=6)
        self.controls = []
        for i, label in enumerate(("Vorher / Before", "Nachher / After")):
            row = ttk.Frame(f)
            row.pack(anchor="w", pady=3)
            b = ttk.Button(row, text=label, command=lambda k=i: self.select(k), width=19)
            b.pack(side="left")
            self.controls.append(b)
            ttk.Label(row, textvariable=self.labels[i]).pack(side="left", padx=8)
        line = ttk.Frame(f)
        line.pack(anchor="w", pady=6)
        self.swap = ttk.Button(line, text="Tauschen / Swap", command=self.reverse)
        self.swap.pack(side="left")
        lang = ttk.Checkbutton(line, text="English report", variable=english, command=self.update)
        lang.pack(side="left", padx=8)
        self.cancel = ttk.Button(line, text="Stopp / Stop", command=stop.set, style="Stop.TButton")
        self.cancel.pack(side="left")
        ttk.Label(f, textvariable=self.status, wraplength=500).pack(anchor="w", pady=6)
        output = ttk.Frame(f)
        output.pack(anchor="w", pady=4)
        self.show = ttk.Button(output, text="Bericht öffnen / Open report")
        self.show.pack(side="left")
        self.choice = ttk.Button(output, text="Im Standardbrowser öffnen / Open in default browser")
        back = ttk.Button(f, text="Zurück / Back", command=self.back)
        back.pack(anchor="w", pady=6)
        self.controls += [lang, back]

    def enter(self):
        self.main.pack_forget()
        self.frame.pack(fill="both", expand=True)
        self.paths = [None, None]
        self.update()

    def back(self):
        if not self.running:
            self.frame.pack_forget()
            self.main.pack(fill="both", expand=True)

    def select(self, i):
        title = ("Vorher / Before", "Nachher / After")[i]
        name = filedialog.askopenfilename(title=title, filetypes=[("REW", "*.txt *.frd")])
        if name:
            self.paths[i] = Path(name)
            self.update()

    def reverse(self):
        self.paths.reverse()
        self.update()

    def update(self):
        self.reader.configure(text=textvergleich.reader_status(self.english.get()))
        if self.running:
            return
        self.choice.pack_forget()
        self.show.configure(state="disabled")
        self.cancel.configure(state="disabled")
        for label, path in zip(self.labels, self.paths, strict=True):
            s = path.name if path else "–"
            label.set(s if len(s) <= 36 else s[:15] + "…" + s[-18:])
        a, b = self.paths
        if not a or not b:
            self.swap.configure(state="disabled")
            self.status.set("Beide Texte auswählen / Select both files")
            return
        self.stop.clear()
        self.running = True
        self.status.set("Prüfung läuft / Checking")
        for item in [*self.controls, self.swap]:
            item.configure(state="disabled")
        self.cancel.configure(state="normal")
        fenster.start_worker(
            self._worker, self.result, self.stop, self.folder, a, b, self.english.get()
        )
        self.frame.after(80, self._poll)

    @staticmethod
    def _worker(result, stop, folder, a: Path, b: Path, en: bool) -> None:
        try:
            path, digest = textvergleich.schreiben(a, b, folder, en, stop)
        except (ValueError, schleife.Halt) as exc:
            message = str(exc)
            if message in ("link", "local"):
                message = "Lokale Pfade ohne Verknüpfungen wählen / Use local paths without links"
            result.put((None, None, message))
        except (OSError, RuntimeError, ArithmeticError, MemoryError):
            # The worker must return control to Tk even for unexpected I/O failures.
            result.put((None, None, "Lokale Dateien und Ziel prüfen / Check local files and output"))
        else:
            result.put((path, digest, "Vorschau bereit / Preview ready"))

    def _poll(self):
        try:
            path, digest, message = self.result.get_nowait()
        except queue.Empty:
            self.frame.after(80, self._poll)
            return
        self.running = False
        self.cancel.configure(state="disabled")
        for item in [*self.controls, self.swap]:
            item.configure(state="normal")
        self.status.set(message)
        if path:
            self.show.configure(state="normal", command=lambda: self.open_report(
                path, digest, self.status, self.choice))
