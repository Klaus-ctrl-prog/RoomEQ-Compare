"""Silent, synthetic two-window exercise. No files, audio, or measurements."""
from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

import farben
import fenster
import vorpegel


@dataclass(frozen=True)
class Vergleich:
    pegel: float | None
    fehler: float | None
    spät: float | None
    art: str


def gültig(x):
    return type(x) in (float, int) and math.isfinite(x)


def auswerten(vor, nach, zeit=True):
    """Window levels in dB relative to the same early level target (0 dB)."""
    a, b = vor
    c, d = nach
    if not (gültig(a) and gültig(c)):
        return Vergleich(None, None, None, "offen")
    pegel, fehler = c - a, abs(c) - abs(a)
    if zeit is not True or not (gültig(b) and gültig(d)):
        return Vergleich(pegel, fehler, None, "offen")
    delta = (d - c) - (b - a)
    art = "gleich" if math.isclose(delta, 0, abs_tol=1e-9) else "weniger" if delta < 0 else "mehr"
    return Vergleich(pegel, fehler, delta, art)


def reserve():
    """Separate electrical example. It does not predict the example room levels."""
    return vorpegel.berechnen({s: ((55, 2, 1), (70, 2, 1)) for s in "LR"})


# Early and late band level, before and after. Deliberately synthetic examples.
PAARE = (((5, -7), (2, -10)), ((5, -7), (2, -14)),
         ((-1, -11), (-3, -13)), ((4, -9), (1, -10)))


class Ansicht:
    def __init__(self, win):
        self.win = win
        self.en = False
        self.farben = farben.palette()
        box = ttk.Frame(win, padding=14)
        box.pack(fill="both", expand=True)
        kopf = ttk.Frame(box)
        kopf.pack(fill="x")
        self.titel = ttk.Label(kopf, font=("Segoe UI", 13, "bold"))
        self.titel.pack(side="left")
        self.sprache = {}
        for lang in ("en", "de"):
            b = ttk.Button(kopf, text=lang.upper(), width=4,
                           command=lambda code=lang: self.wechsel(code))
            b.pack(side="right", padx=2)
            self.sprache[lang] = b
        self.intro = ttk.Label(box, wraplength=685)
        self.intro.pack(fill="x", pady=(6, 8))
        self.tabelle = ttk.Treeview(box, show="headings", height=4, selectmode="browse",
                                   columns=("ort", "pegel", "fehler", "fahne", "art"))
        for col, breite in zip(self.tabelle["columns"], (119, 128, 115, 132, 121)):
            self.tabelle.column(col, width=breite, anchor="center", minwidth=72)
        for i in range(len(PAARE)):
            self.tabelle.insert("", "end", iid=str(i))
        self.tabelle.selection_set("0")
        self.tabelle.focus("0")
        self.tabelle.pack(fill="x")
        self.tabelle.bind("<<TreeviewSelect>>", self.aktualisieren)
        self.diagramm = tk.Canvas(box, height=74, highlightthickness=0, bg=self.farben["field"])
        self.diagramm.pack(fill="x", pady=(8, 3))
        self.diagramm.bind("<Configure>", self.aktualisieren)
        self.erklaerung = tk.StringVar(win)
        self.text = ttk.Label(box, textvariable=self.erklaerung, wraplength=685)
        self.text.pack(fill="x")
        leiste = ttk.Frame(box)
        leiste.pack(fill="x", pady=7)
        self.zeitfehlt = tk.BooleanVar(win)
        self.bandfehlt = tk.BooleanVar(win)
        self.zeit = ttk.Checkbutton(leiste, variable=self.zeitfehlt, command=self.aktualisieren)
        self.band = ttk.Checkbutton(leiste, variable=self.bandfehlt, command=self.aktualisieren)
        self.zeit.pack(side="left")
        self.band.pack(side="left", padx=14)
        ttk.Separator(box).pack(fill="x")
        self.info = ttk.Label(box, wraplength=685)
        self.info.pack(fill="x", pady=6)
        self.schliessen = ttk.Button(box, command=win.destroy)
        self.schliessen.pack(anchor="e")
        self.wert = reserve()
        self.wechsel("de")
        win.bind("<Escape>", lambda _: win.destroy())
        win.bind("<Configure>", self.breite, add="+")

    def breite(self, event):
        if event.widget == self.win:
            for text in (self.intro, self.text, self.info):
                text.configure(wraplength=max(450, event.width - 36))

    def zahl(self, x):
        if x is None:
            return "—"
        zahl = f"{x:+.1f}" if x else "0.0"
        return (zahl if self.en else zahl.replace(".", ",")).replace("-", "−")

    def wechsel(self, lang):
        self.en = en = lang == "en"
        self.win.title("Bass · Practice" if en else "Bass · Übung")
        self.titel.configure(text="63 Hz   /   Synthetic practice" if en else "63 Hz   /   Synthetische Übung")
        self.intro.configure(text=(
            "Select a seat and channel. Compare early level and absolute error from the 0 dB target. "
            "A smaller error is better. Tail change is relative to the early level. All values in dB."
            if en else
            "Platz und Seite wählen. Der Zielfehler ist der Abstand des frühen Pegels von 0 dB. "
            "Kleiner ist besser. Der Nachlauf bezieht sich auf den frühen Pegel. Alle Werte in dB."))
        namen = (("Seat · side", "Early before → after", "Error before → after", "Tail change", "Relative tail")
                 if en else ("Platz · Seite", "Pegel vor → nach", "Fehler vor → nach", "Nachlauf Δ", "Nachlauf"))
        for col, name in zip(self.tabelle["columns"], namen):
            self.tabelle.heading(col, text=name)
        self.zeit.configure(text="Omit timing reference" if en else "Zeitbezug weglassen")
        self.band.configure(text="Omit late band level" if en else "Späten Bandpegel weglassen")
        self.schliessen.configure(text="Close" if en else "Schließen")
        self.sprache["de"].configure(style="TButton" if en else "Main.TButton")
        self.sprache["en"].configure(style="Main.TButton" if en else "TButton")
        vp = f"{self.wert['vorpegel_db']:.2f}".replace("-", "−")
        self.info.configure(text=(
            f"Separate example at 48 kHz · Two +2 dB filters at 55 and 70 Hz (Q 1) overlap. "
            f"Preamp for both channels {vp} dB, based on the combined response. Signal peaks remain unknown."
            if en else
            f"Eigenes Beispiel bei 48 kHz · Zwei Filter mit +2 dB bei 55 und 70 Hz (Güte 1) überlagern sich. "
            f"Aus der Summe folgt {vp.replace('.', ',')} dB Vorpegel für beide Seiten. Signalspitzen bleiben offen."))
        self.aktualisieren()

    def aktualisieren(self, event=None):
        en = self.en
        orte = (("Front · L", "Front · R", "Back · L", "Back · R") if en else
                ("Vorn · L", "Vorn · R", "Hinten · L", "Hinten · R"))
        labels = (dict(gleich="same", weniger="less", mehr="more", offen="open")
                  if en else dict(gleich="gleich", weniger="weniger", mehr="mehr", offen="offen"))
        fehlt = self.bandfehlt.get()
        zeit = not self.zeitfehlt.get()
        sel = int((self.tabelle.selection() or ("0",))[0])
        for i, (vor, nach) in enumerate(PAARE):
            a, b = vor
            c, d = nach
            v = auswerten(vor, (c, None if fehlt else d), zeit)
            zeile = (orte[i], f"{a} → {c}", f"{abs(a)} → {abs(c)}", self.zahl(v.spät), labels[v.art])
            self.tabelle.item(str(i), values=zeile)
            if i == sel:
                self.zeichnen(orte[i], vor, nach, v)

    def zeichnen(self, ort, vor, nach, v):
        en = self.en
        c = self.diagramm
        c.delete("all")
        p = self.farben
        titel = ("100–200 ms relative to 0–100 ms" if en else "100–200 ms bezogen auf 0–100 ms")
        if v.spät is None:
            grund = []
            if self.zeitfehlt.get():
                grund.append("timing reference" if en else "Zeitbezug")
            if self.bandfehlt.get():
                grund.append("late band level" if en else "später Bandpegel")
            meldung = ("Missing " if en else "Fehlt · ") + " + ".join(grund)
            c.create_text(14, 36, text=meldung, anchor="w", fill=p["text"])
            folge = "Relative tail open. No timing verdict." if en else "Nachlauf offen. Kein Zeiturteil."
        else:
            breite = max(1, c.winfo_width() - 190)
            for i, (früh, spät) in enumerate((vor, nach)):
                name = (("Before", "After") if en else ("Vorher", "Nachher"))[i]
                wert = spät - früh
                y = 21 + 31 * i
                c.create_text(14, y, anchor="w", text=name, fill=p["text"])
                c.create_rectangle(95, y-7, 95 + breite*(24+wert)/24, y+7,
                                   fill=p[("before", "after")[i]], outline="")
                c.create_text(105+breite, y, text=self.zahl(wert)+" dB", anchor="w", fill=p["text"])
            titel += f"   ·   {vor[1]} → {nach[1]} dB " + ("late level" if en else "später Pegel")
            if v.art == "gleich":
                folge = ("Both levels changed equally. The relative tail is unchanged." if en else
                         "Beide Pegel ändern sich gleich stark. Der relative Nachlauf bleibt gleich.")
            else:
                folge = ("The relative tail changed. This is not a decay time measurement." if en else
                         "Der relative Nachlauf ändert sich. Das ist keine Messung der Abklingzeit.")
        self.erklaerung.set(f"{ort} · {titel}\n{folge}")


def del_view(event, win):
    if event.widget is win:
        win.ansicht = None


def oeffnen(root):
    win = tk.Toplevel(root)
    win.withdraw()
    try:
        win.ansicht = Ansicht(win)
        # Break win -> view -> widgets -> win on every close path, including X.
        win.bind("<Destroy>", lambda event: del_view(event, win), add="+")
        win.update_idletasks()
        fenster.place(win, max(746, win.winfo_reqwidth()), max(515, win.winfo_reqheight()), 640, 460)
        win.deiconify()
    except Exception:
        win.destroy()
        raise
    return win
