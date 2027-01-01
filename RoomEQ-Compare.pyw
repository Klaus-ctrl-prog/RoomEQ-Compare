"""RoomEQ-Compare · Local folder picker. No service or unattended startup."""
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk
import subprocess
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import fenster
import beobachten
import belegfenster
import hoerfenster
import projektfenster
import schleife
import farben
import tkfarben
import textfenster
from lokalpfad import lokal


def brave_exe():
    """Use absolute installation paths only. Never search PATH or the working directory."""
    roots = [Path.home() / "AppData" / "Local"]
    for name in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(name)
        if value and Path(value).is_absolute():
            roots.append(Path(value))
    for root in dict.fromkeys(roots):
        try:
            exe = lokal(root / "BraveSoftware/Brave-Browser/Application/brave.exe")
            if exe.is_file():
                return exe
        except (OSError, ValueError):
            continue
    return None


def bericht_oeffnen(html, digest, status, wahl=None, *, standard=False):
    if wahl is not None:
        wahl.pack_forget()
    try:
        if (html.name != "RoomEQ-Compare.html" or not digest
                or compare.digest(lokal(html)) != digest):
            raise ValueError("changed")
    except (OSError, ValueError):
        status.set("Bericht fehlt oder wurde geändert / Report missing or changed")
        return
    try:
        exe = brave_exe()
        if standard:
            if exe is not None:
                status.set("Brave ist verfügbar. Bericht erneut öffnen / Brave available. Reopen report")
                return
            try:
                if webbrowser.open(html.as_uri()):
                    status.set("An Browser übergeben / Sent to browser")
                    return
            except (OSError, webbrowser.Error):
                pass
            status.set("Browser startet nicht. Bericht gespeichert / Cannot start browser. Report saved")
            return
        if exe is None:
            status.set("Brave fehlt. Bericht gespeichert / Brave not found. Report saved")
            if wahl is not None:
                wahl.configure(command=lambda: bericht_oeffnen(
                    html, digest, status, wahl, standard=True))
                wahl.pack(side="left", padx=8)
            return
        subprocess.Popen([str(exe), html.as_uri()])
        status.set("An Brave übergeben / Sent to Brave")
    except OSError:
        status.set("Brave startet nicht. Bericht gespeichert / Cannot start Brave. Report saved")


def main():
    root = fenster.wurzel()
    root.withdraw()
    tkfarben.apply(root, farben.palette())
    root.title("RoomEQ-Compare 0.4.0 · Vorabversion / Pre-release")
    status = tk.StringVar(value="Beispiel starten oder Ordner wählen / Run Demo or choose a folder")
    files = tk.StringVar()
    q = queue.Queue()
    stopp = threading.Event()
    task = None
    arbeit = None
    closing = False
    ablage = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "RoomEQ-Compare"
    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="4. RoomEQ-Compare", font=("Segoe UI", 21, "bold")).pack(anchor="w")
    ttk.Label(frame, text="10 s · max. 360 Prüfungen / checks · 1 h · 2 gleiche Fehler stoppen / two identical errors stop").pack(anchor="w", pady=8)
    ttk.Label(frame, text="Für Messungen getrennten Beleg wählen. Übung nur mit künstlichen Daten.\nSelect independent receipt for measurements. Practice uses artificial data only.").pack(anchor="w")
    zeile = ttk.Frame(frame)
    zeile.pack(anchor="w", pady=12)
    uebung = tk.BooleanVar()
    en = tk.BooleanVar()
    quelle = receipt = None

    def anzeigen():
        files.set((quelle.name if quelle else "–") + "   /   " + (receipt.name if receipt else "–"))

    def ordner():
        nonlocal quelle, receipt
        f = filedialog.askdirectory(mustexist=True)
        if f:
            quelle, receipt = Path(f), None
            anzeigen()

    def beleg():
        nonlocal receipt
        f = filedialog.askopenfilename()
        if f:
            receipt = Path(f)
            anzeigen()

    def worker(job: beobachten.Ordner, demo: bool):
        try:
            def update(code, text):
                report = (job.bericht, job.blatt_hash) if job.bericht else None
                q.put((code, text, job.frage, report))

            code = schleife.lauf(ablage, job.name, job, stopp, update, einmal=demo)
            q.put(("fertig", code, None, None))
        except Exception as e:
            q.put(("fertig", str(e), None, None))

    def start(demo=False):
        nonlocal task, arbeit
        if task is not None:
            return
        if not demo and not quelle:
            ordner()
            if not quelle:
                return
        if not demo and not receipt:
            beleg()
            if not receipt:
                return
        try:
            arbeit = beobachten.Ordner(compare.BASIS/"Beispiel" if demo else quelle,
                                       None if demo else receipt, ablage,
                                       uebung=demo or uebung.get(), en=en.get())
        except (OSError, ValueError) as exc:
            status.set(str(exc))
            return
        stopp.clear()
        for w in buttons:
            w.configure(state="disabled")
        stop.configure(state="normal")
        show.configure(state="disabled")
        wahl.pack_forget()
        task = fenster.start_worker(worker, arbeit, demo)
        status.set("Prüfung läuft / Checking")

    def zustimmen(stand):
        try:
            arbeit.zustimmen(stand)
            status.set("Wird erneut geprüft / Rechecking")
        except ValueError as e:
            status.set(str(e))
        yes.configure(state="disabled")

    seat_windows = set()

    def beenden():
        nonlocal closing
        closing = True
        stopp.set()
        for window in tuple(seat_windows):
            window.close()

    view = textfenster.Vorschau(root, frame, ablage, stopp, en, bericht_oeffnen)

    reihen = belegfenster.Ansicht(root, frame, ablage, stopp, uebung, en, bericht_oeffnen)

    hoeren = hoerfenster.Ansicht(root, frame, ablage, en, bericht_oeffnen)

    projekte = projektfenster.Ansicht(root, frame, ablage, en, bericht_oeffnen)

    def tick():
        nonlocal task
        while not q.empty():
            code, meldung, frage, bericht = q.get()
            yes.configure(state="disabled")
            if code == "fertig":
                if meldung not in ("abbruch", "ende"):
                    status.set("Stopp / Stopped" if meldung == "stopp" else meldung)
                for w in buttons:
                    w.configure(state="normal")
                stop.configure(state="disabled")
                task = None
            else:
                status.set(("Stopp · " if code == "abbruch" else "") + meldung)
                if frage:
                    yes.configure(state="normal", command=lambda k=frage: zustimmen(k))
                wahl.pack_forget()
                if bericht:
                    show.configure(state="normal",
                                   command=lambda b=bericht: bericht_oeffnen(b[0], b[1], status, wahl))
                else:
                    show.configure(state="disabled")
        if closing and not seat_windows and task is None and not view.running and not reihen.running and not hoeren.running and not projekte.running:
            root.destroy()
        else:
            root.after(100, tick)

    buttons = [ttk.Button(zeile, text="Ordner / Folder", command=ordner),
               ttk.Button(zeile, text="Beleg / Receipt", command=beleg),
               ttk.Checkbutton(zeile, text="Übung / Practice", variable=uebung),
               ttk.Checkbutton(zeile, text="English report", variable=en)]
    for w in buttons:
        w.pack(side="left", padx=4)
    ttk.Label(frame, textvariable=files).pack(anchor="w")
    row = ttk.Frame(frame)
    row.pack(anchor="w", pady=10)
    buttons += [ttk.Button(row, text="Drei Reihen / Three runs", command=reihen.enter),
                ttk.Button(row, text="REW-Texte / REW files", command=view.enter),
                ttk.Button(row, text="Start", command=start),
                ttk.Button(row, text="Beispiel / Demo", command=lambda: start(True))]
    stop = ttk.Button(row, text="Stopp / Stop", command=stopp.set, state="disabled", style="Stop.TButton")
    for w in [*buttons[-4:], stop]:
        w.pack(side="left", padx=4)
    def zeit():
        try:
            import zeitansicht
            zeitansicht.oeffnen(root)
        except (ImportError, OSError, ValueError, tk.TclError):
            status.set("Zeitansicht fehlt oder ist nicht verfügbar / Waveform view unavailable")

    extras = ttk.Frame(frame)
    extras.pack(anchor="w")
    zeitstart = ttk.Button(extras, text="6. Zeitverlauf / Waveforms", command=zeit)
    zeitstart.pack(side="right", padx=4)
    buttons.append(zeitstart)
    hoerstart = ttk.Button(extras, text="Hörvergleich · Übung / Listening practice", command=hoeren.enter)
    hoerstart.pack(side="left", padx=4)
    buttons.append(hoerstart)
    def bass():
        try:
            import bassuebung
            bassuebung.oeffnen(root)
        except (ImportError, OSError, ValueError, tk.TclError):
            status.set("Bassübung nicht verfügbar / Bass practice unavailable")

    training = ttk.Frame(frame)
    training.pack(anchor="w")
    bassstart = ttk.Button(training, text="Bass · Übung / Practice", command=bass,
                           style="Main.TButton")
    bassstart.pack(side="right", padx=4)
    buttons.append(bassstart)
    projektstart = ttk.Button(training, text="Player-Projekt auswerten / Analyse Player project",
                              command=projekte.enter)
    projektstart.pack(anchor="w", padx=4, pady=3)
    buttons.append(projektstart)
    def seats():
        if closing:
            return
        try:
            import platzfenster
            window = platzfenster.Seats(
                root, ablage, en.get(), bericht_oeffnen, on_close=seat_windows.discard
            )
            seat_windows.add(window)
        except (ImportError, OSError, ValueError, tk.TclError):
            status.set("Platzvergleich nicht verfügbar / Seat comparison unavailable")

    mehr = ttk.Button(frame, text="Mehrere Plätze · REW / Multiple seats", command=seats,
                      style="Main.TButton")
    mehr.pack(anchor="w", padx=4, pady=3)
    buttons.append(mehr)
    ttk.Label(frame, textvariable=status, wraplength=520).pack(anchor="w", pady=8)
    yes = ttk.Button(frame, text="Aufbau am Gerät geprüft / Setup verified at device", state="disabled")
    yes.pack(anchor="w", pady=4)
    ausgabe = ttk.Frame(frame)
    ausgabe.pack(anchor="w")
    show = ttk.Button(ausgabe, text="Bericht öffnen / Open report", state="disabled")
    show.pack(side="left")
    wahl = ttk.Button(ausgabe, text="Im Standardbrowser öffnen / Open in default browser")
    root.protocol("WM_DELETE_WINDOW", beenden)
    root.bind("<Escape>", lambda _: stopp.set())
    root.update_idletasks()
    fenster.place(root, max(730, root.winfo_reqwidth()), max(480, root.winfo_reqheight()), 580, 445)
    root.deiconify()
    tick()
    root.mainloop()


if __name__ == "__main__":
    main()
