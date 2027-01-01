"""Choose local REW exports and resolve incomplete assignments without typing."""

import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Event
from tkinter import filedialog, ttk

import fenster
import platzblatt as report
import platzdaten as data
import platzvergleich as compare
from schleife import Halt


class Seats:
    def __init__(self, root, output, en, opener, *, hidden=False, on_close=None):
        self.en, self.output, self.opener = en, output, opener
        self.folder = self.target = self.batch = self.result = self.report = None
        self.roles, self.labels, self.busy = [], {}, False
        self.q, self.stop = Queue(), Event()
        self.gaps = []
        self.closed = False
        self.on_close = on_close
        self.thread = None
        w = self.win = tk.Toplevel(root)
        w.withdraw()
        if hidden:
            fenster.hide_test_window(w)
        t = self.t
        w.title("RoomEQ-Compare · " + t("Mehrere Plätze", "Multiple seats"))
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.stop.set())
        self.msg = tk.StringVar(w)
        self.confirm = tk.BooleanVar(w)
        self.location = tk.StringVar(w)
        self.summaries = [tk.StringVar(w) for _ in range(2)]
        self.controls = []
        self.mode = tk.StringVar(w, value="")
        body = ttk.Frame(w, padding=(18, 12))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(4, weight=1)

        def line(index, gap=4):
            frame = ttk.Frame(body)
            frame.grid(row=index, column=0, sticky="ew", pady=gap)
            return frame

        def button(host, text, command, main=False):
            b = ttk.Button(
                host,
                text=text,
                command=command,
                style="Main.TButton" if main else "TButton",
            )
            b.pack(side="left", padx=(0, 7))
            self.controls.append(b)
            return b

        bar = line(0)
        ttk.Label(
            bar,
            text=t("Meine Plätze im Vergleich", "My seats compared"),
            font=("Segoe UI", 17, "bold"),
        ).pack(side="left")
        ttk.Label(bar, text=t("01   /   Messkurve", "01   /   Response")).pack(
            side="right"
        )
        files = line(1)
        button(files, t("Ordner wählen", "Choose folder"), self.select, True)
        button(files, t("Zielkurve wählen", "Choose target"), self.goal)
        button(files, t("Ohne Ziel", "No target"), self.no_goal)
        button(files, t("Beispiel", "Example"), self.example)
        button(files, t("Neu lesen", "Reload"), self.reload)
        ttk.Label(line(2, 1), textvariable=self.location).pack(side="left")
        self.detail = tk.StringVar(w)
        ttk.Label(line(3, 2), textvariable=self.detail).pack(anchor="w")
        center = line(4)
        center.grid_configure(sticky="nsew")
        center.columnconfigure(0, weight=1)
        center.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            center,
            columns=("file", "seat", "ch", "phase", "role", "state"),
            show="headings",
            selectmode="browse",
            height=7,
        )
        for k, width, title in zip(
            self.tree["columns"],
            (210, 80, 62, 134, 115, 198),
            (
                t("Datei", "File"),
                t("Platz", "Seat"),
                t("Kanal", "Ch."),
                t("Messphase", "Phase"),
                t("Gruppe", "Group"),
                t("Prüfung", "Check"),
            ),
        ):
            self.tree.column(k, width=width, minwidth=50, anchor="w")
            self.tree.heading(k, text=title, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        y = ttk.Scrollbar(center, orient="vertical", command=self.tree.yview)
        y.grid(row=0, column=1, sticky="ns")
        x = ttk.Scrollbar(center, orient="horizontal", command=self.tree.xview)
        x.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.tree.bind("<<TreeviewSelect>>", self.highlight)
        edit = line(5)
        self.fields = []
        for title, width in (
            (t("Platz", "Seat"), 10),
            (t("Kanal", "Ch."), 5),
            (t("Phase", "Phase"), 15),
            (t("Gruppe", "Group"), 12),
        ):
            ttk.Label(edit, text=title).pack(side="left", padx=(0, 3))
            box = ttk.Combobox(edit, state="readonly", width=width)
            box.pack(side="left", padx=(0, 9))
            self.fields.append(box)
            box.bind("<<ComboboxSelected>>", self.assign)
        group = line(6)
        button(group, t("Als Hauptplatz", "Set main seat"), self.main)
        button(group, t("Übrige nah", "Rest near"), self.near)
        button(group, t("Nächste Lücke", "Next issue"), self.next_gap)
        button(group, t("Datei auslassen", "Skip file"), self.skip)
        self.choice = line(7, 1)
        self.raw = ttk.Radiobutton(
            self.choice,
            text=t("Zielwerte absolut", "Absolute target values"),
            variable=self.mode,
            value="absolute",
            command=self.invalidate,
        )
        self.offset = ttk.Radiobutton(
            self.choice, variable=self.mode, value="offset", command=self.invalidate
        )
        self.raw.pack(side="left", padx=(0, 16))
        self.offset.pack(side="left")
        self.choice.grid_remove()
        self.check = ttk.Checkbutton(
            line(8),
            variable=self.confirm,
            command=self.invalidate,
            text=t(
                "Gleicher Aufbau, Signalweg, Pegelbezug und Fenster. Vorher unabhängig und unverändert wiederholt.",
                "Same setup, signal path, level reference and window. Independent repeat of the unchanged before state.",
            ),
        )
        self.check.pack(anchor="w")
        self.controls.append(self.check)
        run = line(9)
        self.go = button(run, t("Auswerten", "Compare"), self.run, True)
        self.show = button(run, t("Bericht öffnen", "Open report"), self.open_report)
        self.abort = ttk.Button(run, text=t("Stopp", "Stop"), command=self.stop.set)
        self.abort.pack(side="left", padx=4)
        ttk.Button(run, text=t("Schließen", "Close"), command=self.close).pack(
            side="right"
        )
        values = line(10)
        for summary in self.summaries:
            ttk.Label(values, textvariable=summary, font=("Segoe UI", 11, "bold")).pack(
                anchor="w"
            )
        self.note = ttk.Label(line(11), textvariable=self.msg, wraplength=860)
        self.note.pack(anchor="w")
        body.bind(
            "<Configure>",
            lambda e: self.note.configure(wraplength=max(260, e.width - 40)),
        )
        self.reset()
        w.update_idletasks()
        fenster.place(
            w,
            max(w.winfo_reqwidth() + 20, 935),
            max(645, w.winfo_reqheight() + 20),
            740,
            555,
        )
        if not hidden:
            w.deiconify()

    def t(self, de, en):
        return en if self.en else de

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        self.win.withdraw()
        # Keep the poll callback and the view alive until the worker exits.
        # Closing must never block Tk, publish a late result or leave a timer.
        if not self.busy:
            self._dispose()

    def _dispose(self):
        self.win.destroy()
        if self.on_close is not None:
            self.on_close(self)

    def reset(self):
        self.batch = None
        self.labels, self.roles, self.gaps = {}, [], []
        self.tree.delete(*self.tree.get_children())
        self.mode.set("")
        self.choice.grid_remove()
        self.confirm.set(False)
        self.location.set(
            self.t(
                "REW-Texte · Vorher, Wiederholung, Nachher",
                "REW files · Before, repeat, after",
            )
        )
        self.detail.set(
            self.t(
                "Je Platz und Kanal eine Datei pro Phase. Ziel ist optional.",
                "One file per phase, seat and channel. Target is optional.",
            )
        )
        self.invalidate()
        self.msg.set(
            self.t(
                "Ordner wählen oder künstliches Beispiel prüfen.",
                "Choose a folder or try the synthetic example.",
            )
        )

    def target_options(self):
        self.choice.grid_remove()
        self.mode.set("")
        if not self.batch or not self.batch.target or not self.batch.target.curve:
            return
        target = self.batch.target.curve
        if not compare.gridlib.relative(target):
            return
        groups, _, _ = data.grouped(self.batch, self.roles)
        level = compare.gridlib.anchor(
            c for g in groups.values() for part in g.values() for c in part
        )
        self.choice.grid()
        self.raw.configure(
            state="disabled"
            if target.meta.get("ref") in ("relative", "relativ")
            else "normal"
        )
        if level is None:
            self.offset.configure(
                state="disabled",
                text=self.t(
                    "Kein gemeinsamer REW-Zielpegel", "No shared REW target level"
                ),
            )
        else:
            self.offset.configure(
                state="normal",
                text=self.t(
                    "Hauskurve · Zielpegel addieren ", "House curve · Add target level "
                )
                + report.num(level, self.en)
                + " dB",
            )

    def state(self):
        for b in self.controls:
            b.configure(state="disabled" if self.busy else "normal")
        for field in self.fields:
            field.configure(
                state="disabled" if self.busy or not self.batch else "readonly"
            )
        self.go.configure(state="disabled" if self.busy or not self.batch else "normal")
        self.show.configure(
            state="normal" if self.report and not self.busy else "disabled"
        )
        self.abort.configure(state="normal" if self.busy else "disabled")

    def invalidate(self):
        self.result = self.report = None
        for s in self.summaries:
            s.set("")
        self.state()
        if self.batch:
            self.msg.set(
                self.t(
                    "Auswerten speichert einen lokalen Bericht. Ohne Bestätigung nur Differenzen.",
                    "Compare saves a local report. Without confirmation, differences only.",
                )
            )

    def select(self):
        folder = filedialog.askdirectory(parent=self.win, mustexist=True)
        if folder:
            self.load(Path(folder))

    def goal(self):
        if not self.folder:
            self.msg.set(
                self.t("Zuerst einen Ordner wählen.", "Select a folder first.")
            )
            return
        name = filedialog.askopenfilename(
            parent=self.win,
            initialdir=self.folder,
            filetypes=[("REW", ("*.txt", "*.frd"))],
        )
        if name:
            self.load(self.folder, Path(name))

    def no_goal(self):
        if self.folder:
            self.load(self.folder)

    def reload(self):
        if self.folder:
            self.load(self.folder, self.target)

    def example(self):
        folder = Path(__file__).resolve().parent / "Seat-demo" / self.t("DE", "EN")
        self.load(folder, folder / self.t("Ziel.txt", "Target.txt"), True)

    def load(self, folder, target=None, demo=False):
        if self.busy:
            return
        self.keep = {}
        self.prior = {}
        if self.batch and folder == self.folder and not demo:
            self.keep = {
                (s.path, s.curve.digest): r
                for s, r in zip(self.batch.items, self.roles)
                if s.curve
            }
            self.prior = dict(self.labels)
        self.reset()
        self.folder, self.target = folder, target
        stop = self.stop
        self.work(lambda: ("load", data.load(folder, target, stop), demo))

    def loaded(self, batch, demo):
        self.batch = batch
        self.roles = [
            self.keep.get((r.path, r.curve.digest), r.role) if r.curve else r.role
            for r in batch.items
        ]
        self.labels = self.prior
        demo = demo and data.is_demo(batch, self.en)
        if demo:
            self.labels = {"p01": "Hauptplatz", "p02": "nah", "p03": "nah"}
            self.confirm.set(True)
        mark = self.t("KÜNSTLICH  ·  ", "SYNTHETIC  ·  ") if demo else ""
        self.location.set(
            mark
            + batch.folder.name
            + "    /    "
            + self.t("Ziel · ", "Target · ")
            + (batch.target.path.name if batch.target else "—")
        )
        self.options()
        self.target_options()
        self.redraw(0)
        self.invalidate()
        if demo:
            self.run()

    def options(self):
        places = {r.seat for r in self.roles if r.seat}
        places.update(
            item.curve.meta["seat"]
            for item in self.batch.items
            if item.curve and "seat" in item.curve.meta
        )
        seats = sorted(places | {f"p{i:02d}" for i in range(1, len(self.roles) + 1)})
        self.opts = [
            ("", *seats),
            ("", *data.CHANNELS),
            ("", *data.PHASES, data.SKIP),
            ("", *compare.rule.GRUPPEN),
        ]
        for i, (box, opts) in enumerate(zip(self.fields, self.opts)):
            labels = [
                report.word(k, self.en) if i > 1 else report.seat(k) if k else "—"
                for k in opts
            ]
            box.configure(values=labels)

    def selection(self):
        ids = self.tree.selection()
        return int(ids[0]) if ids and self.batch else None

    def highlight(self, event=None):
        i = self.selection()
        if i is None:
            return
        role = self.roles[i]
        item = self.batch.items[i]
        values = (role.seat, role.channel, role.phase, self.labels.get(role.seat, ""))
        for b, opts, key in zip(self.fields, self.opts, values):
            b.current(opts.index(key))
        self.detail.set(item.path.name + "   ·   " + self.statuses[i])

    def assign(self, event):
        i = self.selection()
        if i is None or self.busy:
            return
        idx = self.fields.index(event.widget)
        if event.widget.current() < 0:
            return
        value = self.opts[idx][event.widget.current()]
        r = self.roles[i]
        if idx == 3:
            if r.seat:
                self.labels[r.seat] = value
        else:
            values = [r.seat, r.channel, r.phase]
            values[idx] = value
            self.roles[i] = data.Role(*values)
        self.edited(i)

    def edited(self, i):
        self.target_options()
        self.confirm.set(False)
        self.invalidate()
        self.redraw(i)

    def main(self):
        i = self.selection()
        if i is not None and self.roles[i].seat:
            self.labels = {k: v for k, v in self.labels.items() if v != "Hauptplatz"}
            self.labels[self.roles[i].seat] = "Hauptplatz"
            self.edited(i)

    def near(self):
        i = self.selection()
        if i is not None:
            for r in self.roles:
                if r.seat and not self.labels.get(r.seat):
                    self.labels[r.seat] = "nah"
            self.edited(i)

    def skip(self):
        i = self.selection()
        if i is not None:
            r = self.roles[i]
            self.roles[i] = data.Role(r.seat, r.channel, data.SKIP)
            self.edited(i)

    def next_gap(self):
        if self.gaps:
            i = self.selection()
            j = next((x for x in self.gaps if i is None or x > i), self.gaps[0])
            self.tree.selection_set(str(j))
            self.tree.see(str(j))

    def redraw(self, index):
        t = self.t
        groups, unknown, _ = data.grouped(self.batch, self.roles)
        self.statuses, self.gaps = [], []
        self.tree.delete(*self.tree.get_children())
        for i, (item, r) in enumerate(zip(self.batch.items, self.roles)):
            role = self.labels.get(r.seat, "")
            g = groups.get((r.channel, r.seat), {})
            issue = True
            if r.phase == data.SKIP:
                msg = report.word(data.SKIP, self.en)
                issue = False
            elif item.error:
                msg = t("Kein REW-Einzelexport", "Invalid REW file")
            elif item.path in unknown and data.conflict(item):
                msg = t(
                    "Dateiname und Titel widersprechen sich",
                    "File name and title disagree",
                )
            elif item.path in unknown:
                meta = item.curve.meta
                expected = (
                    report.seat(meta.get("seat", "")) + " " + meta.get("channel", "")
                )
                msg = t("Zuordnung prüfen ", "Check labels ") + expected.strip()
            elif any(len(v) > 1 for v in g.values()):
                msg = t("Doppelte Rolle", "Duplicate role")
            elif not all(k in g for k in data.PHASES):
                msg = t("Reihe unvollständig", "Incomplete series")
            elif not role:
                msg = t("Gruppe wählen", "Choose group")
            else:
                issue = False
                msg = t("Zugeordnet", "Assigned")
            self.statuses.append(msg)
            if issue:
                self.gaps.append(i)
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    item.path.name,
                    report.seat(r.seat) or "—",
                    r.channel or "—",
                    report.word(r.phase, self.en),
                    report.word(role, self.en),
                    msg,
                ),
            )
        self.tree.selection_set(str(index))
        self.tree.see(str(index))
        self.highlight()

    def work(self, fn):
        self.busy = True
        self.offset.state(["disabled"])
        self.raw.state(["disabled"])
        self.stop.clear()
        self.state()
        cancel = self.t("Angehalten.", "Stopped.")
        err = self.t(
            "Dateien oder Ordner prüfen und neu lesen.",
            "Check files and folder, then reload.",
        )
        self.msg.set(self.t("Prüfe Dateien …", "Checking files …"))

        events, en = self.q, self.en

        def worker():
            answer = ("error", err)
            try:
                answer = fn()
            except Halt:
                answer = ("error", cancel)
            except (OSError, ValueError, ArithmeticError, MemoryError) as exc:
                text = str(exc).split(" / ")
                answer = (
                    "error",
                    text[int(en)]
                    if isinstance(exc, ValueError) and len(text) == 2
                    else err,
                )
            finally:
                events.put(answer)

        try:
            self.thread = fenster.start_worker(worker)
        except RuntimeError:
            self.q.put(("error", err))
        self.win.after(50, self.poll)

    def poll(self):
        if self.thread is not None and self.thread.is_alive():
            self.win.after(50, self.poll)
            return
        self.thread = None
        if self.closed:
            self.busy = False
            self._dispose()
            return
        try:
            event, *args = self.q.get_nowait()
        except Empty:
            self.win.after(50, self.poll)
            return
        self.busy = False
        if self.batch:
            prior = self.mode.get()
            self.target_options()
            self.mode.set(prior)
        self.state()
        if event == "error":
            self.msg.set(args[0])
        elif event == "load":
            self.loaded(*args)
        else:
            self.result, self.report = args
            self.state()
            for var, side in zip(self.summaries, self.result.sides):
                var.set(report.summary(side, self.en))
            issues = [r.reason for s in self.result.sides for r in s.seats if r.reason]
            if not issues:
                issues = [
                    s.reason
                    for s in self.result.sides
                    if not s.threshold or s.reason == "roles"
                ]
            if issues:
                self.msg.set(report.why(issues[0], self.en))
            else:
                self.msg.set(
                    self.t(
                        "Bericht gespeichert. Details je Platz im Bericht öffnen.",
                        "Report saved. Open it for details by seat.",
                    )
                )
            if self.result.unknown:
                self.msg.set(
                    self.t("Offene Zuordnungen prüfen.", "Resolve unassigned files.")
                )
            elif not self.result.sides:
                self.msg.set(self.t("Keine Paare gewählt.", "No pairs selected."))

    def run(self):
        if self.busy or not self.batch:
            return
        self.invalidate()
        batch, roles, labels = self.batch, tuple(self.roles), dict(self.labels)
        confirmed, en, mode = self.confirm.get(), self.en, self.mode.get()

        stop, output = self.stop, self.output

        def calculate():
            result = compare.evaluate(batch, roles, labels, confirmed, stop, mode)
            return (
                "saved",
                result,
                report.save(batch, result, output, en, stop),
            )

        self.work(calculate)

    def open_report(self):
        if self.report:
            self.opener(*self.report, self.msg)
