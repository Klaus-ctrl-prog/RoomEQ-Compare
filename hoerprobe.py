"""Run the optional Player bridge with synthetic arrays. It never plays or records audio."""

import hashlib
import sys
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def example(*, rate=48000, device=False, size=3):
    import numpy as np
    import soundfile as sf
    from kefplayer import dsp

    import hoerbeleg as hb
    import hoerplayer

    # Synthetic stereo with known frequencies, history and a clean tail.
    t = np.arange(53 * rate) / rate
    source = np.stack(
        [0.46 * np.sin(2 * np.pi * f * t) + 0.23 * np.sin(2 * np.pi * 733 * t) for f in (69, 105)],
        axis=1,
    )
    source[:rate] = 0
    source[52 * rate :] = 0
    profiles = (
        dsp.Profile(filters=[dsp.Filter("PK", 69, -3, 1.2)]),
        dsp.Profile(filters=[dsp.Filter("PK", 105, -4, 2.0)]),
    )[: size - 1]
    digital = hoerplayer.prepare(source, rate, profiles, device=device)

    def marker(key):
        return hashlib.sha256(("practice." + key).encode()).hexdigest()

    def artificial_return(index, clip):
        data, fs = sf.read(BytesIO(clip.data), always_2d=True)
        hb.check(fs == rate, "rate")
        if device and index:
            data = dsp.apply_source(data, fs, profiles[index - 1])[0]
        return data * np.array([0.63, 0.57])[None, :]

    received = hoerplayer.recordings(
        tuple(artificial_return(i, c) for i, c in enumerate(digital.copies)), rate
    )
    controls = tuple(
        hb.Control(
            v, marker("before"), marker("chain"), marker(v), digital.profiles[i], "P01", "LR", False
        )
        for i, v in enumerate("AB"[: size - 1], 1)
    )
    rows = tuple(
        hb.Proof(
            v,
            digital.copies[i].digest,
            None if device else digital.profiles[i],
            digital.profiles[i] if device else None,
            received[i].digest,
            marker("seat." + v),
            True,
            True,
            True,
        )
        for i, v in enumerate("0AB"[:size])
    )
    return hb.Evidence(digital, controls, received, rows)


def run(folder, *, rate=48000, device=False, size=3):
    import hoerbeleg as hb
    import hoerwahl

    evidence = example(rate=rate, device=device, size=size)
    trial = hoerwahl.Practice(folder, size, True, evidence=evidence)
    for index in range(2):
        turn = trial.current
        if index:
            copies = trial.anonymous()
            hb.check(
                set(copies) == set(turn.signs)
                and all(hashlib.sha256(raw).hexdigest() == key for raw, key in copies.values()),
                "copies",
            )
        for sign in turn.signs:
            turn.finish(turn.start(sign), True)
        trial.seal(turn, hoerwahl.NONE)
    hb.check([p.name for p in trial.folder.iterdir()] == ["Start.sha256"], "unexpected file")
    page, digest = trial.reveal(en=size == 2)
    return evidence, page, digest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("hoerprobe.py OUTPUT")
    target = Path(sys.argv[1]).absolute()
    print(run(target)[1])
