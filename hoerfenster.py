"""Local guided practice inside the existing Compare window."""

import queue
import threading
import tkinter as tk
from tkinter import ttk

import farben
import hoerprobe
import hoerwahl as hw

NAMES = (
    ("Kreis", "Circle"),
    ("Dreieck", "Triangle"),
    ("Quadrat", "Square"),
    ("Raute", "Diamond"),
    ("Stern", "Star"),
    ("Plus", "Plus"),
    ("Kreuz", "Club"),
    ("Herz", "Heart"),
    ("Pik", "Spade"),
    ("Sonne", "Sun"),
    ("Schirm", "Umbrella"),
    ("Mond", "Moon"),
)
LABEL = dict(zip(sum(hw.SIGNS, ()), NAMES, strict=True))


class Ansicht:
    def __init__(self, root, main, folder, english, open_report):
        self.running = False
        self.main = main
        self.folder = folder / "Hoeruebung"
        self.english = english
        self.open_report = open_report
        self.joint = tk.BooleanVar(value=True)
        self.third = tk.BooleanVar(value=True)
        self.choice = tk.StringVar()
        self.status = tk.StringVar()
        self.session = self.report = None
        self.frame = f = ttk.Frame(root, padding=10)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        self.canvas = c = tk.Canvas(f, background=farben.palette()["base"], highlightthickness=0)
        c.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(f, orient="vertical", command=c.yview)
        bar.grid(row=0, column=1, sticky="ns")
        side = ttk.Scrollbar(f, orient="horizontal", command=c.xview)
        side.grid(row=1, column=0, sticky="ew")
        c.configure(yscrollcommand=bar.set, xscrollcommand=side.set)
        self.body = ttk.Frame(c, padding=6)
        c.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _: c.configure(scrollregion=c.bbox("all")))

    def _follow(self, event):
        c = self.canvas
        w = event.widget
        if not c.winfo_ismapped():
            return
        for pos, length, start, size, view in (
            (
                w.winfo_rooty() - c.winfo_rooty(),
                w.winfo_height(),
                c.canvasy(0),
                c.winfo_height(),
                c.yview_moveto,
            ),
            (
                w.winfo_rootx() - c.winfo_rootx(),
                w.winfo_width(),
                c.canvasx(0),
                c.winfo_width(),
                c.xview_moveto,
            ),
        ):
            if pos < 0 or pos + length > size:
                span = self.body.winfo_height() if view == c.yview_moveto else self.body.winfo_width()
                view(max(0, (start + pos - 10) / max(1, span)))

    def _t(self, de, en):
        return en if self.english.get() else de

    def _line(self, text, heading=False):
        opt = {"font": ("Segoe UI", 16, "bold")} if heading else {}
        ttk.Label(self.body, text=text, wraplength=540, **opt).pack(anchor="w", pady=3)

    def _button(self, parent, text, cmd, primary=False, disabled=False):
        def safe():
            try:
                cmd()
            except (OSError, ValueError):
                self.enter()
                self.status.set(
                    self._t(
                        "Gesperrt. Ablage oder Prüfsumme prüfen.",
                        "Blocked. Check the folder and checksum.",
                    )
                )

        button = ttk.Button(
            parent, text=text, command=safe, style="Main.TButton" if primary else "TButton"
        )
        if disabled:
            button.state(["disabled"])
        button.pack(side="left", padx=(0, 6), pady=4)
        self.buttons.append(button)
        return button

    def _row(self):
        row = ttk.Frame(self.body)
        row.pack(anchor="w", pady=3)
        return row

    def _page(self, title):
        for item in self.body.winfo_children():
            item.destroy()
        self.buttons = []
        self.choice.set("")
        self.status.set("")
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)
        self._line("4. RoomEQ-Compare    /    " + self._t("ÜBUNG OHNE TON", "SILENT PRACTICE"))
        self._line(title, True)

    def _footer(self):
        t = self._t
        self._line(
            t(
                "Die Übung kennt die Zuordnung. Beim echten Vergleich kennt sie nur Opus.",
                "This exercise knows the key. Only Opus holds the key in a real comparison.",
            )
        )
        self._button(self._row(), t("Zurück", "Back"), self.leave)
        ttk.Label(self.body, textvariable=self.status, wraplength=510).pack(anchor="w")

        def watch(parent):
            for w in parent.winfo_children():
                w.bind("<FocusIn>", self._follow)
                w.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-int(e.delta / 120), "units"))
                watch(w)

        watch(self.body)

    def leave(self):
        self.session = self.report = None
        self.choice.set("")
        self.frame.pack_forget()
        self.main.pack(fill="both", expand=True)

    def enter(self):
        self.main.pack_forget()
        self.frame.pack(fill="both", expand=True)
        self.session = self.report = None
        t = self._t
        self._page(t("Erst wählen, dann nachsehen", "Choose first, reveal later"))
        self._line(
            t(
                "Ohne EQ und mit Filter A. Beide Optionen vor dem Start festlegen.",
                "No EQ and filter A. Set both options before starting.",
            )
        )
        for label, var in (
            (t("Filter B hinzufügen", "Include filter B"), self.third),
            (t("Zweites Urteil einholen", "Collect a second opinion"), self.joint),
        ):
            ttk.Checkbutton(self.body, text=label, variable=var).pack(anchor="w", pady=4)
        self._line(
            t(
                "Nur künstliche Beispiele. Zurück beendet die Runde ohne Auswertung.",
                "Synthetic examples only. Back ends the round without scoring.",
            )
        )
        options = self._row()
        self._button(options, t("Übung starten", "Start practice"), self._start, True)
        self._button(options, t("Mit Player prüfen", "Check with Player"), self._player)
        self._footer()

    def _player(self):
        if self.running:
            return
        self.running = True
        self._page(self._t("Berechne die Pegelprobe …", "Calculating the level check …"))
        self._line(
            self._t(
                "Künstliche Daten im Arbeitsspeicher · keine Wiedergabe",
                "Synthetic data in memory · no playback",
            )
        )
        done = queue.SimpleQueue()
        size = 2 + int(self.third.get())

        def build():
            result = ("blocked", None)
            try:
                result = ("ok", hoerprobe.example(size=size))
            except (ImportError, AttributeError):
                result = ("missing", None)
            except (OSError, ValueError, TypeError, ArithmeticError, RuntimeError, MemoryError):
                pass
            finally:
                done.put(result)

        def poll():
            try:
                state, data = done.get_nowait()
            except queue.Empty:
                self.frame.after(50, poll)
                return
            self.running = False
            if state == "ok":
                try:
                    self._start(evidence=data)
                    return
                except (OSError, ValueError):
                    state = "blocked"
            self.enter()
            if state == "missing":
                self.status.set(
                    self._t(
                        "Player 0.6.0 mit Python-Paket fehlt. Die einfache Übung bleibt verfügbar.",
                        "Player 0.6.0 Python package missing. Basic practice remains available.",
                    )
                )
            else:
                self.status.set(
                    self._t(
                        "Player-Prüfung gesperrt. Ausgabe und Pegel prüfen.",
                        "Player check blocked. Verify output and levels.",
                    )
                )

        try:
            threading.Thread(target=build).start()
        except RuntimeError:
            done.put(("blocked", None))
        self.frame.after(50, poll)

    def _start(self, repeat=False, *, evidence=None):
        self.session = (
            self.session.repeat()
            if repeat
            else hw.Practice(
                self.folder, 2 + int(self.third.get()), self.joint.get(), evidence=evidence
            )
        )
        self.second = False
        self.report = None
        self._turn()

    def _turn(self):
        turn = self.session.current
        t = self._t
        self._page(
            t("Zweite Person · eigene Wahl", "Second listener · your choice")
            if self.second
            else t("Welche Fassung gefällt dir am besten?", "Which version do you prefer?")
        )
        self._line(
            t(
                "Couch Mitte · Stereo · 00:42–00:52 · Jede Fassung einmal abschließen.",
                "Centre seat · Stereo · 00:42–00:52 · Complete each version once.",
            )
        )

        def name(sign):
            return sign + " " + LABEL[sign][int(self.english.get())]

        row = self._row()
        for sign in turn.signs:
            self._button(
                row,
                ("✓ " if sign in turn.heard else "") + name(sign),
                lambda s=sign: self._simulate(turn, s, name(s)),
            )
        self._line(t("Abgeschlossen", "Completed") + f"   {len(turn.heard)} / {len(turn.signs)}")
        if turn.ready:
            row = self._row()
            for k in (*turn.signs, hw.NONE):
                if k == hw.NONE:
                    row = self._row()
                text = name(k) if k != hw.NONE else t("Keine klare Vorliebe", "No clear preference")
                ttk.Radiobutton(
                    row, text=text, variable=self.choice, value=k, command=self._selection
                ).pack(side="left", padx=(0, 10))
            self.lock = self._button(
                self._row(), t("Urteil festhalten", "Lock choice"), lambda: self._seal(turn), True, True
            )
        if self.second:
            self._button(
                self._row(),
                t("Kein Zugang · Nicht abgehört", "No access · Not auditioned"),
                lambda: self._seal(turn, True),
            )
        self._footer()

    def _selection(self):
        self.lock.state(["!disabled"])

    def _simulate(self, turn, sign, label):
        t = self._t
        token = turn.start(sign)
        self._page(label + "   ·   00:42–00:52")
        self._line(
            t(
                "Die Übung spielt keinen Ton ab. Wie endet diese Beispielwiedergabe?",
                "No sound is played. How does this simulated playback end?",
            )
        )

        def finish(done):
            turn.finish(token, done)
            self._turn()

        row = self._row()
        self._button(row, t("Vollständig", "Complete"), lambda: finish(True), True)
        self._button(row, t("Abbruch", "Interrupted"), lambda: finish(False))
        self._footer()

    def _seal(self, turn, missing=False):
        if missing:
            self.session.unavailable(turn)
        else:
            self.session.seal(turn, self.choice.get())
        if self.session.current is not None:
            self.second = True
            self._turn()
            return
        t = self._t
        self._page(t("Die Runde ist abgeschlossen", "Round complete"))
        self._line(
            t(
                "Alle vereinbarten Beiträge sind abgeschlossen. Die Auswahl bleibt fest.",
                "All planned contributions are closed. Choices are locked.",
            )
        )
        self._button(self._row(), t("Auflösen und speichern", "Reveal and save"), self._reveal, True)
        self._footer()

    def _open(self):
        self.session.summary(en=self.english.get())
        self.open_report(*self.report, self.status)

    def _reveal(self):
        self.report = self.session.reveal(en=self.english.get())
        t = self._t
        self._page(t("Lokal gespeichert", "Saved locally"))
        self._line(self.session.summary(en=self.english.get()))
        self._line(
            t(
                "Der Bericht zeigt Wahl, Auflösung und Beispielkurven für jeden Platz und Kanal.",
                "The report shows choices, the key and example curves for each seat and channel.",
            )
        )
        self._line(
            t(
                "Eine Wahl zeigt eine Vorliebe. Sie beweist keinen hörbaren Unterschied.",
                "A preference does not demonstrate audibility.",
            )
        )
        self._button(
            self._row(), t("Bericht in Brave öffnen", "Open report in Brave"), self._open, True
        )
        self._button(
            self._row(),
            t("Mit neuen Zeichen wiederholen", "Repeat with new symbols"),
            lambda: self._start(True),
        )
        self._footer()
