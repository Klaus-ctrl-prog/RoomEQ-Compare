"""Interactive evidence checks in the Compare window. Worker threads never access Tk."""

from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from uuid import uuid4

import compare
import farben
import fenster
import pruefart
from lokalpfad import lokal


def _frage(info, en):
    if info["art"] == "Aufbau":
        title = (
            "Did you check the setup below at the device?"
            if en
            else "Hast du den unten genannten Aufbau am Gerät geprüft?"
        )
    else:
        title = (
            "Was this profile applied exactly once after the change, with no EQ before or during "
            "the repeat, and no second EQ anywhere?"
            if en
            else "War dieses Profil nach der Änderung genau einmal aktiv, vorher und bei der "
            "Wiederholung kein EQ und durchgehend keine zweite Filterung?"
        )
    lines = [title, ""]
    if info["synthetisch"]:
        lines.append("SYNTHETIC" if en else "SYNTHETISCH")
    if info["art"] == "Anwendung":
        lines.append(
            ("Check · " if en else "Prüfen · ")
            + ", ".join(pruefart.NAMES[k][int(en)] for k in info["offene_reihen"])
        )
        for ch in "LR":
            lines.append(f"{ch} · {info['filterquelle'][ch]} · {info['profilabgleich'][ch][:12]}")
            for f in info["filter"][ch]:
                lines.append(
                    "   " + " · ".join(f"{key} {v}" for key, v in f.items() if key not in ("enabled", "isAuto"))
                )
    lines.extend(f"{k} · {v}" for k, v in info["aufbau"].items())
    return "\n".join(lines)


class Ansicht:
    def __init__(self, root, main, folder, stop, practice, english, open_report):
        self.main = main
        self.folder = folder / "Reihen"
        self.stop = stop
        self.practice = practice
        self.english = english
        self.open_report = open_report
        self.frame = f = ttk.Frame(root, padding=14)
        self.running = False
        self.pending = None
        self.review = None
        self.events = queue.Queue()
        self.status = tk.StringVar()
        self.buttons = []
        self.answers = []

        def button(frame, label, cmd, style="TButton"):
            widget = ttk.Button(frame, text=label, command=cmd, style=style)
            widget.pack(side="left", padx=3)
            return widget

        ttk.Label(
            f, text="4. RoomEQ-Compare   /   Drei Reihen · Three runs", font=("Segoe UI", 16, "bold")
        ).pack(anchor="w")
        line = ttk.Frame(f)
        line.pack(anchor="w", pady=5)
        self.buttons.append(button(line, "Reihen prüfen / Check runs", self.select, "Main.TButton"))
        self.buttons.append(button(line, "Prüfstelle / Review", self.choose))
        self.buttons.append(button(line, "Gespeichert / Saved", lambda: self.select(saved=True)))
        row = ttk.Frame(f)
        row.pack(anchor="w")
        for label, var in (("Übung / Practice", practice), ("English report", english)):
            widget = ttk.Checkbutton(row, text=label, variable=var, command=self.reset)
            widget.pack(side="left", padx=4)
            self.buttons.append(widget)
        self.buttons.append(button(row, "Zurück / Back", self.back))
        self.cancel = button(row, "Stopp / Stop", self.stop.set, "Stop.TButton")
        bottom = ttk.Frame(f)
        bottom.pack(side="bottom", fill="x", pady=4)
        ttk.Label(bottom, textvariable=self.status, wraplength=505).pack(anchor="w")
        controls = ttk.Frame(bottom)
        controls.pack(anchor="w", pady=5)
        for label, value in (("Ja / Yes", "Ja"), ("Nein / No", "Nein"), ("Ungeklärt / Unsure", "Ungeklärt")):
            self.answers.append(button(controls, label, lambda k=value: self.answer(k)))
        self.show = button(controls, "Bericht / Report", None)
        area = ttk.Frame(f)
        area.pack(fill="both", expand=True, pady=5)
        palette = farben.palette()
        self.text = tk.Text(
            area,
            wrap="word",
            height=8,
            width=48,
            padx=10,
            pady=7,
            font=("Segoe UI", 10),
            background=palette["field"],
            foreground=palette["text"],
        )
        scroll = ttk.Scrollbar(area, command=self.text.yview)
        scroll.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(fill="both", expand=True)

    def enter(self):
        self.main.pack_forget()
        self.frame.pack(fill="both", expand=True)
        self.review = None
        self.buttons[1].configure(text="Prüfstelle / Review")
        self.reset()

    def back(self):
        if not self.running:
            self.frame.pack_forget()
            self.main.pack(fill="both", expand=True)

    def message(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def reset(self):
        self.cancel.configure(state="disabled")
        self.show.configure(state="disabled")
        for widget in self.answers:
            widget.configure(state="disabled")
        self.status.set(
            ("Prüfung / Review · " + self.review.name) if self.review else "Selbst prüfen / Self-check"
        )
        self.message(
            "Select the folder with Vergleichsplan.json, Aufnahme.json and three archives. "
            "For independent confirmation choose Review first, then Check runs. "
            "Saved verifies a saved report as of its issue date."
            if self.english.get()
            else "Reihen prüfen · Wähle den Ordner mit Vergleichsplan.json, Aufnahme.json und den drei Archiven.\n\n"
            "Für eine unabhängige Bestätigung zuerst unter Prüfstelle die getrennte Pruefung.json wählen. "
            "Danach die Reihen prüfen. Ohne diesen Nachweis bleibt der Vergleich selbst geprüft.\n\n"
            "Gespeichert · Wähle den vollständigen Berichtordner. Die Anzeige gilt für den damaligen Stand."
        )

    def choose(self):
        if self.review:
            self.review = None
        else:
            selected = filedialog.askopenfilename(
                title="Pruefung.json", filetypes=[("Pruefung", "Pruefung.json")]
            )
            if selected:
                self.review = Path(selected)
        self.buttons[1].configure(text="Entfernen / Clear" if self.review else "Prüfstelle / Review")
        self.reset()

    def select(self, saved=False):
        if self.running:
            return
        folder = filedialog.askdirectory(mustexist=True, title="Stand.json" if saved else "Aufnahme.json")
        if not folder:
            return
        self.stop.clear()
        self.running = True
        self.reset()
        self.message("Prüfung läuft / Checking")
        self.cancel.configure(state="normal")
        for w in self.buttons:
            w.configure(state="disabled")
        en = self.english.get()
        args = (Path(folder), saved, self.practice.get(), en, self.review)
        fenster.start_worker(self.worker, self.events, self.stop, self.folder, *args)
        self.frame.after(60, self.poll)

    @staticmethod
    def worker(events, stop, output, folder, saved, practice, en, review):
        def ask(info):
            gate = queue.Queue(maxsize=1)
            events.put(("frage", _frage(info, en), gate))
            while not stop.is_set():
                try:
                    return gate.get(timeout=0.1)
                except queue.Empty:
                    continue
            raise InterruptedError("Gestoppt / Stopped")

        try:
            if saved:
                page = pruefart.oeffnen(folder)
            else:
                local = lokal(output.absolute())
                if local.resolve().is_relative_to(lokal(folder.absolute()).resolve()):
                    raise ValueError("Getrennte Ordner wählen / Separate folders required")
                local.mkdir(exist_ok=True, parents=True)
                page = pruefart.auswerten(
                    folder,
                    local / uuid4().hex,
                    uebung=practice,
                    en=en,
                    pruefung=review,
                    fragen=ask,
                    stopp=stop.is_set,
                )
            info = compare.ende.lesen(page.parent / "Ergebnis" / "Abschluss.json")
            messages = compare.ende.messhinweise(info, en)
            if info["synthetisch"]:
                messages.insert(0, "SYNTHETIC" if en else "SYNTHETISCH")
            messages.append(str(page.parent))
            events.put(("ok", "\n\n".join(messages), (page, compare.digest(page))))
        except (ValueError, InterruptedError) as exc:
            events.put(("offen", str(exc), None))
        except (
            OSError,
            RuntimeError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
            ArithmeticError,
            MemoryError,
        ):
            events.put(("offen", "Dateien oder Ausgabe prüfen / Check source files and destination", None))

    def answer(self, value):
        if self.pending is not None:
            self.pending.put_nowait(value)
            self.pending = None
            for w in self.answers:
                w.configure(state="disabled")
            self.status.set("Prüfung läuft / Checking")

    def poll(self):
        try:
            kind, message, payload = self.events.get_nowait()
        except queue.Empty:
            self.frame.after(60, self.poll)
            return
        self.message(message)
        if kind == "frage":
            self.pending = payload
            self.status.set("Für diesen Stand entscheiden / Confirm this exact setup")
            for w in self.answers:
                w.configure(state="normal")
            self.frame.after(60, self.poll)
            return
        self.pending = None
        self.running = False
        self.review = None
        self.buttons[1].configure(text="Prüfstelle / Review")
        self.cancel.configure(state="disabled")
        for w in self.buttons:
            w.configure(state="normal")
        for w in self.answers:
            w.configure(state="disabled")
        if kind == "ok" and not self.stop.is_set():
            self.status.set("Geprüfter Stand / Checked result")
            self.show.configure(state="normal", command=lambda: self.open_report(*payload, self.status))
        else:
            self.status.set("Gestoppt / Stopped" if self.stop.is_set() else "Offen / No result")
