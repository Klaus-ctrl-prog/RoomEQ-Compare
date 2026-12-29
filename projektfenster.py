"""Choose a practice by name and date. No automatic browser launch."""

import queue
import threading
import tkinter as tk
from tkinter import ttk

import projektvergleich as pv
import roomprojekt as rp


def _work(out, project, folder, en):
    try:
        if project is None:
            out.put(("list", rp.find("player")))
        else:
            q = pv.auswerten(project)
            out.put(("done", (q, *pv.sichern(q, folder, en))))
    except ValueError as exc:
        out.put(("error", str(exc)))
    except (OSError, RuntimeError, MemoryError, LookupError, TypeError, ArithmeticError):
        out.put(("error", "Projekt und Speicherort prüfen. / Check project and destination."))


class Ansicht:
    def __init__(self, root, main, folder, english, open_report):
        self.root = root
        self.main = main
        self.folder = folder / "Projekte"
        self.english = english
        self.open_report = open_report
        self.running = False
        self.inbox = queue.Queue()
        self.frame = ttk.Frame(root, padding=18)
        self.title = ttk.Label(self.frame, font=("Segoe UI", 17, "bold"))
        self.title.pack(anchor="w")
        self.note = ttk.Label(self.frame, wraplength=512)
        self.note.pack(anchor="w", pady=6)
        self.choice = ttk.Combobox(self.frame, state="readonly")
        self.choice.pack(fill="x", pady=6)
        self.choice.bind("<<ComboboxSelected>>", self.select)
        row = ttk.Frame(self.frame)
        row.pack(anchor="w", pady=5)
        self.start = ttk.Button(row, command=self.run)
        self.show = ttk.Button(row, command=self.open)
        self.back = ttk.Button(row, command=self.leave)
        for w in (self.start, self.show, self.back):
            w.pack(side="left", padx=(0, 7))
        self.status = tk.StringVar(root)
        self.notice = tk.StringVar(root)
        for value in (self.status, self.notice):
            ttk.Label(self.frame, textvariable=value, wraplength=512, justify="left").pack(
                anchor="w", pady=5
            )

    def tr(self, de, en):
        return en if self.english.get() else de

    def leave(self):
        if not self.running:
            self.frame.pack_forget()
            self.main.pack(fill="both", expand=True)

    def enter(self):
        if self.running:
            return
        self.main.pack_forget()
        self.frame.pack(fill="both", expand=True)
        self.title.configure(text=self.tr("Übung aus dem Player", "Practice from Player"))
        self.note.configure(
            text=self.tr(
                "Nur künstliche Kurven. Vorher und nachher je Platz und Kanal. Keine Aufnahme.",
                "Synthetic data only. Before and after by seat and channel. No recording.",
            )
        )
        self.start.configure(text=self.tr("Auswerten", "Calculate"))
        self.show.configure(text=self.tr("Bericht öffnen", "Open report"))
        self.back.configure(text=self.tr("Zurück", "Back"))
        self.projects = ()
        self.choice.set("")
        self.choice.configure(values=())
        self.notice.set("")
        self.submit(None)

    def submit(self, project):
        self.running = True
        self.saved = None
        self.status.set(self.tr("Prüfung läuft …", "Checking …"))
        for w in (self.choice, self.start, self.show, self.back):
            w.configure(state="disabled")
        threading.Thread(
            target=_work, args=(self.inbox, project, self.folder, self.english.get()), daemon=True
        ).start()
        self.root.after(65, self.poll)

    def poll(self):
        try:
            kind, data = self.inbox.get_nowait()
        except queue.Empty:
            self.root.after(65, self.poll)
            return
        self.running = False
        self.back.configure(state="normal")
        if kind == "error":
            self.status.set(data)
        elif kind == "done":
            self.saved = data
            self.status.set(
                self.tr(
                    "Gesichert. Der Bericht zeigt, wo der Zielfehler sinkt und wo er steigt. "
                    "Kontrollmessung und Hörurteil fehlen.",
                    "Saved. The report shows where target error decreases or increases. "
                    "Follow-up measurements and listening verdicts are missing.",
                )
            )
            self.show.configure(state="normal")
        else:
            self.projects = data.matches
            warnings = list(data.errors)
            for p in data.projects:
                if p.stale:
                    warnings.append(
                        p.name + self.tr(" · Veraltet · ", " · Outdated · ") + ", ".join(p.stale)
                    )
            self.notice.set("\n".join(warnings[:2]))
            if not self.projects:
                self.status.set(
                    self.tr(
                        "Kein aktuelles Ergebnis. Die Rechenprobe in RoomEQ-Player abschließen.",
                        "No current results. Complete the RoomEQ-Player calculation.",
                    )
                )
                return
            self.choice.configure(values=[p.label for p in self.projects], state="readonly")
            if data.offer:
                self.choice.current(0)
                self.select()
            else:
                self.status.set(
                    self.tr(
                        "Projekt nach Name und Datum wählen.", "Choose a project by name and date."
                    )
                )

    def select(self, event=None):
        if not self.running and self.choice.current() >= 0:
            self.start.configure(state="normal")
            self.status.set(
                self.tr(
                    "Bereit. Die Rechnung startet mit deinem Klick.",
                    "Ready. Choose Calculate to start.",
                )
            )

    def run(self):
        if not self.running and self.choice.current() >= 0:
            self.submit(self.projects[self.choice.current()])

    def open(self):
        if self.running or not self.saved:
            return
        project, path, digest = self.saved
        try:
            if rp.open_project(project.key) != project:
                raise ValueError(rp.CHANGED)
        except (OSError, ValueError):
            self.show.configure(state="disabled")
            self.status.set(rp.CHANGED)
            return
        self.open_report(path, digest, self.status)
