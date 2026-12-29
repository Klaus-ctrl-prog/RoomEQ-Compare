"""RoomEQ-Compare. Read-only waveform view, no playback or device access."""

import math
import random
import struct
import sys
import tkinter as tk
import wave
from array import array
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, ttk

import farben
import fenster
from lokalpfad import lokal
from messwege.aufnahme import Impuls, Zeitreihe
from messwege.daten import Rolle
from messwege.zeitverlauf import impulsfenster, vergleichen

VERSION = "1.0"
LIMIT = 24 * 1024 * 1024


@dataclass(frozen=True)
class Ansicht:
    rate: int
    a: tuple
    b: tuple
    status: str
    grund: str
    stellen: tuple = ()
    impuls: Impuls | None = None


def pcm(raw):
    """Bounded PCM RIFF only. No metadata is interpreted as timing evidence."""
    if (
        type(raw) is not bytes
        or not 44 <= len(raw) <= LIMIT
        or raw[:4] != b"RIFF"
        or int.from_bytes(raw[4:8], "little") + 8 != len(raw)
        or raw[8:12] != b"WAVE"
    ):
        raise ValueError("WAV")
    i = 12
    form = frames = None
    while i < len(raw):
        if i + 8 > len(raw):
            raise ValueError("Chunk")
        art, n = struct.unpack_from("<4sI", raw, i)
        i += 8
        if i + n > len(raw):
            raise ValueError("Länge")
        if art == b"fmt ":
            if form is not None or n < 16:
                raise ValueError("Format")
            form = struct.unpack_from("<HHIIHH", raw, i)
        if art == b"data":
            if not form or frames is not None:
                raise ValueError("Daten")
            frames = n
        i += n + (n & 1)
    if not form or not frames or i != len(raw):
        raise ValueError("Format")
    tag, c, fs, tempo, block, bits = form
    if (
        tag not in (1, 65534)
        or c not in (1, 2)
        or bits not in (16, 24, 32)
        or not 8000 <= fs <= 192000
        or block != c * (bits // 8)
        or tempo != fs * block
        or frames % block
    ):
        raise ValueError("PCM")
    try:
        with wave.open(BytesIO(raw), "rb") as f:
            if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) != (
                c,
                bits // 8,
                fs,
                frames // block,
            ):
                raise ValueError("Header")
            buf = f.readframes(f.getnframes())
    except (wave.Error, EOFError, struct.error) as exc:
        raise ValueError("WAV") from exc
    if len(buf) != frames:
        raise ValueError("WAV")
    if bits == 24:
        # Sign extension via left alignment in a signed 32-bit word.
        wide = bytearray(len(buf) // 3 * 4)
        for k in range(3):
            wide[k + 1 :: 4] = buf[k::3]
        buf = wide
    data = array("h" if bits == 16 else "i")
    data.frombytes(buf)
    if sys.byteorder != "little":
        data.byteswap()
    scale = 2 ** (8 * data.itemsize - 1)
    return fs, tuple(array("f", (v / scale for v in data[k::c])) for k in range(c))


def vorschau(a, b):
    if a == b:
        raise ValueError("Kopie")
    r, x = pcm(a)
    s, y = pcm(b)
    if (r, len(x), len(x[0])) != (s, len(y), len(y[0])) or all(
        u == v for u, v in zip(x, y, strict=True)
    ):
        raise ValueError("Aufnahmen")
    return Ansicht(
        r,
        x,
        y,
        "offen",
        "Vorschau ab Dateianfang. Platz, Signal, Pegel und Zeitbezug unbelegt. Keine Bewertung.",
    )


def dateien(pfade):
    if len(pfade) != 2:
        raise ValueError("Zwei Aufnahmen")

    def lesen(p):
        q = lokal(Path(p))
        if q.suffix.lower() != ".wav" or not 0 < q.stat().st_size <= LIMIT:
            raise ValueError("Datei")
        with q.open("rb") as f:
            return f.read(LIMIT + 1)

    return vorschau(*map(lesen, pfade))


def probe(fall):
    if fall not in ("einmal", "ohne", "beide"):
        raise ValueError("Beispiel")

    def spur(i):
        rng = random.Random(42 + i)
        data = array("f")
        for j in range(48000):
            t = j / 48000
            x = 0.18 * math.sin(2 * math.pi * (60 * t + 150 * t * t)) + rng.uniform(-0.006, 0.006)
            if fall == "beide" or (fall == "einmal" and i == 0):
                u = (t - 0.44) / 0.12
                if 0 <= u <= 1:
                    x += 0.038 * math.sin(math.pi * u) ** 2 * math.cos(2 * math.pi * 42 * t)
            data.append(x)
        if sys.byteorder != "little":
            data.byteswap()
        roh = data.tobytes()
        return Zeitreihe(
            Rolle("P01", "L", "Modell", str(i)),
            roh,
            sha256(roh).hexdigest(),
            48000,
            0,
            48000,
            "Modell 60–360 Hz",
            "Modell 0 bis 1 s",
            "a" * 64,
        )

    return spur(0), spur(1)


def gebunden(a, b):
    info = vergleichen(a, b)
    if info.status == "offen":
        raise ValueError(info.grund)

    def werte(x):
        return (array("f", x.werte(x.start, x.ende)),)

    return Ansicht(a.rate, werte(a), werte(b), info.status, info.grund, info.stellen)


def impulsansicht(x, vor, nach):
    abschnitt = impulsfenster(x, vor, nach)
    if abschnitt is None or max(map(abs, x.werte)) > 1:
        raise ValueError("Direktindex oder Fenster fehlt")
    return Ansicht(
        x.rate,
        (x.werte,),
        (),
        "Impulsantwort",
        "Markiert ist das IR-Fenster relativ zur belegten ersten Ankunft. Keine Abklingbewertung.",
        (((x.direkt - vor) / x.rate, (x.direkt + nach) / x.rate),),
        x,
    )


def beispiel_ir():
    x = [0.0] * 4800
    x[480] = 0.72
    x[864] = -0.42
    x[2160] = 0.22
    return Impuls(tuple(x), 48000, 480, Decimal("-10"))


def malen(c, blatt, kanal, zentrum, zoom):
    c.delete("all")
    pal = farben.palette()
    w, h = c.winfo_width(), c.winfo_height()
    if w < 150 or h < 100:
        return
    x = blatt.a[kanal]
    y = blatt.b[kanal] if blatt.b else None
    n = len(x)
    dauer = min(n, max(16, int(n / zoom)))
    lo = max(0, min(n - dauer, round(n * zentrum / 100 - dauer / 2)))
    hi = lo + dauer
    u = w - 80

    def px(i):
        return 46 + (i - lo) * u / dauer

    offset = blatt.impuls.direkt if blatt.impuls else 0
    for i in range(5):
        j = lo + dauer * i / 4
        c.create_text(
            px(j), h - 13, text=f"{(j - offset) * 1000 / blatt.rate:.2f}", fill=pal["muted"]
        )
    c.create_text(w - 12, h - 13, text="ms", fill=pal["muted"])
    for a, b in blatt.stellen:
        if b * blatt.rate >= lo and a * blatt.rate < hi:
            c.create_rectangle(
                px(max(lo, a * blatt.rate)),
                6,
                px(min(hi, b * blatt.rate)),
                h - 30,
                fill=pal["button"],
                outline=pal["edge"],
            )
    if blatt.impuls and lo <= offset < hi:
        c.create_line(px(offset), 0, px(offset), h - 30, fill=pal["focus"], dash=(3, 3))

    def kurve(values, farbe, mitte, hoehe, skala, strich=None, sub=None):
        pts = []
        for i in range(min(dauer, u)):
            a = i * dauer // min(dauer, u)
            b = (i + 1) * dauer // min(dauer, u)
            teil = values[lo + a : lo + b]
            if sub is not None:
                teil = [i - j for i, j in zip(teil, sub[lo + a : lo + b], strict=True)]
            oben = max(teil)
            unten = min(teil)
            pts.extend(
                [
                    px(lo + a),
                    mitte - hoehe * oben / skala,
                    px(lo + a),
                    mitte - hoehe * unten / skala,
                ]
            )
        c.create_line(*pts, fill=pal.get(farbe, pal["text"]), dash=strich, width=1.5)

    basis = (h - 42) / (2 if y is not None else 1)
    delta = (
        2.0
        if blatt.status == "offen" or y is None
        else max(0.05, math.ceil(20 * max(abs(i - j) for i, j in zip(x, y, strict=True))) / 20)
    )
    for idx, label in enumerate(["A / B", "A − B"] if y is not None else ["IR"]):
        mitte = 6 + basis * (idx + 0.5)
        c.create_line(46, mitte, w - 34, mitte, fill=pal["edge"])
        c.create_text(22, mitte, text=label, fill=pal["text"])
        wert = f"{delta:g}" if idx else "1"
        c.create_text(22, mitte - 0.37 * basis, text="+" + wert, fill=pal["muted"])
        c.create_text(22, mitte + 0.37 * basis, text="−" + wert, fill=pal["muted"])
    kurve(x, "left", 6 + 0.5 * basis, 0.37 * basis, 1.0)
    if y is not None:
        kurve(y, "right", 6 + 0.5 * basis, 0.37 * basis, 1.0, (4, 3))
        kurve(x, "after", 6 + 1.5 * basis, 0.37 * basis, delta, sub=y)


# Only display text changes here. The analyser's decisions stay in German.
HINWEISE = {
    "offen": (
        "Pending",
        "Preview from file start. Seat, signal, level and timing unverified. No assessment.",
    ),
    "auffällig": ("Difference detected", "Check both recordings at the marked times."),
    "unauffällig": ("No clear difference", "Interference in both recordings can stay hidden."),
    "Impulsantwort": (
        "Impulse response",
        "The IR window refers to the verified first arrival. Decay is not assessed.",
    ),
}


def einrichten(win):
    win.title("RoomEQ-Compare · 6. Zeitverlauf / Waveforms")
    f = ttk.Frame(win, padding=12)
    f.pack(expand=True, fill="both")
    info = tk.StringVar(
        win,
        value=(
            "Zwei lokale PCM-WAVs oder ein Modell wählen. Keine Wiedergabe.\n"
            "Choose two local PCM WAV files or an example. No playback."
        ),
    )
    bar = ttk.Frame(f)
    bar.pack(anchor="w")
    ttk.Label(f, textvariable=info, wraplength=610).pack(anchor="w", pady=8)
    c = tk.Canvas(f, bg=farben.palette()["base"], height=245, width=420, highlightthickness=0)
    ort = tk.DoubleVar(win, 50)
    zoom = tk.DoubleVar(win, 1)
    kanal = tk.IntVar(win, 0)
    blatt = None
    pending = None

    def neu(*_):
        nonlocal pending
        if pending is not None:
            c.after_cancel(pending)

        def bild():
            nonlocal pending
            pending = None
            if blatt is not None:
                malen(c, blatt, kanal.get(), ort.get(), zoom.get())

        pending = c.after(45, bild)

    spuren = (
        "A durchgezogen · B gestrichelt · Differenz unten · Vollaussteuerung\n"
        "A solid · B dashed · difference below · relative to full scale"
    )
    impuls = (
        "IR · Strichlinie bei 0 ms · Fläche zeigt das Zeitfenster\n"
        "IR · dashed line at 0 ms · shading marks the time window"
    )
    legende = tk.StringVar(win, value=spuren)

    def zeigen(w, typ):
        nonlocal blatt
        blatt = w
        legende.set(impuls if w.impuls else spuren)
        kanal.set(0)
        rechts.configure(state="normal" if len(w.a) > 1 else "disabled")
        ort.set(50)
        zoom.set(1)
        stelle = " · ".join(f"{a:.3f}–{b:.3f} s" for a, b in w.stellen[:2]) if not w.impuls else ""
        state, reason = HINWEISE[w.status]
        info.set(f"{typ} · {w.rate} Hz · {w.status} / {state} {stelle}\n{w.grund}\n{reason}")
        neu()

    def laden():
        nonlocal blatt
        pfade = filedialog.askopenfilenames(
            parent=win,
            title="Zwei abgeschlossene Aufnahmen / Two complete recordings",
            filetypes=[("WAV", "*.wav")],
        )
        if not pfade:
            return
        blatt = None
        kanal.set(0)
        rechts.configure(state="disabled")
        legende.set(spuren)
        c.delete("all")
        try:
            zeigen(
                dateien(pfade),
                "A · " + Path(pfade[0]).name[:28] + "   B · " + Path(pfade[1]).name[:28],
            )
        except (ValueError, OSError, OverflowError):
            info.set(
                "Offen · Zwei verschiedene PCM-WAVs mit gleicher Rate, Länge und Kanalzahl. Je bis 24 MiB.\n"
                "Pending · Choose two different PCM WAVs with matching rate, length and channel count. Up to 24 MiB each."
            )

    def demo(fall, label):
        zeigen(gebunden(*probe(fall)), "Modell / Model · " + label)

    ttk.Button(bar, width=0, text="Zwei WAVs\nTwo WAVs", command=laden).pack(side="left")
    for de, en, fall in (
        ("Einmal", "One only", "einmal"),
        ("In beiden", "Both", "beide"),
        ("Ohne", "Neither", "ohne"),
    ):
        ttk.Button(
            bar,
            width=0,
            text=f"{de}\n{en}",
            command=lambda k=fall, label=f"{de} / {en}": demo(k, label),
        ).pack(side="left", padx=2)
    for ms in (5, 50):
        ttk.Button(
            bar,
            width=0,
            text=f"IR {ms} ms",
            command=lambda n=ms: zeigen(
                impulsansicht(beispiel_ir(), 96, n * 48),
                f"Modell / Model · IR {n} ms (−2 … +{n} ms)",
            ),
        ).pack(side="left", padx=2)
    ttk.Label(f, textvariable=legende, wraplength=610).pack(anchor="w")
    row = ttk.Frame(f)
    row.pack(side="bottom", fill="x")
    c.pack(fill="both", expand=True)
    ttk.Radiobutton(row, text="1", variable=kanal, value=0, command=neu).pack(side="left")
    rechts = ttk.Radiobutton(row, text="2", variable=kanal, value=1, command=neu, state="disabled")
    rechts.pack(side="left")
    for label, var, ab, bis in (("Zeit / Time", ort, 0, 100), ("Zoom", zoom, 1, 64)):
        ttk.Label(row, text=label).pack(side="left", padx=6)
        ttk.Scale(row, from_=ab, to=bis, variable=var, command=neu).pack(
            side="left", expand=True, fill="x"
        )

    def verlassen(_):
        nonlocal pending
        if pending is not None:
            c.after_cancel(pending)
            pending = None

    c.bind("<Destroy>", verlassen)
    c.bind("<Configure>", neu)
    return zeigen


def oeffnen(root):
    win = tk.Toplevel(root)
    win.withdraw()
    try:
        einrichten(win)
        fenster.place(win, 850, 540, 650, 480)
        win.deiconify()
    except Exception:
        win.destroy()
        raise
