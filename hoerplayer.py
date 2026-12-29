"""Optional, synthetic-only bridge to the offline modules of RoomEQ-Player 0.6.0.

No input file, device, persistent key, playback or recording. Compare itself only
imports the standard-library evidence checker. Do not use this practice key for a
real comparison.
"""

from hashlib import sha256
from io import BytesIO

import numpy as np
import soundfile as sf
from kefplayer import compare, dsp, hearing, true_peak

import vergleichspegel
from hoerbeleg import Copy, Render, check, matched


def _samples(x, rate):
    check(type(rate) is int and rate in (44100, 48000, 96000), "Abtastrate")
    check(
        isinstance(x, np.ndarray)
        and x.ndim == 2
        and x.shape[1] == 2
        and x.dtype.kind == "f"
        and len(x) > 0
        and np.isfinite(x).all(),
        "Endliche Stereowerte erforderlich",
    )


def _peak(x):
    return dsp.lin_to_db(vergleichspegel.maximum(x, true_peak.estimate(x)))


def _pcm(samples, rate, gain, eq):
    scaled = samples * dsp.db_to_lin(gain)
    check(gain <= 0 and np.abs(scaled).max() < 1, "Spitzenreserve fehlt")
    integers = np.rint(scaled * 2**23).astype(np.int32)
    buf = BytesIO()
    sf.write(buf, integers << 8, rate, format="WAV", subtype="PCM_24")
    data = buf.getvalue()
    actual, fs = sf.read(BytesIO(data), dtype="float64", always_2d=True)
    check(fs == rate and np.array_equal(actual, integers / 2**23), "PCM-Rückprüfung")
    clip = hearing.Clip(
        data,
        sha256(data).hexdigest(),
        eq,
        compare.integrated(actual, fs),
        gain,
        _peak(actual),
    )
    clip.validate()
    return Copy(clip.data, clip.sha256, clip.lufs, clip.peak_dbtp, clip.gain_db)


def _match(arrays, rate, *, plain=False):
    # Generalise Player's pair calculation over all versions at once.
    check(len(arrays) in (2, 3), "Zwei oder drei Fassungen nötig")
    for x in arrays:
        _samples(x, rate)
        check(len(x) == 10 * rate, "Zehn Sekunden je Fassung erforderlich")
    levels = [compare.integrated(x, rate) for x in arrays]
    gains = [min(levels) - level for level in levels]
    peaks = [_peak(x) for x in arrays]
    shared = vergleichspegel.common_db(peaks, gains)
    check(np.isfinite([*levels, *gains, *peaks, shared]).all(), "Ungültiger Abgleich")
    copies = tuple(_pcm(x, rate, gains[i] + shared, i != 0 and not plain) for i, x in enumerate(arrays))
    matched(copies, rate, 10 * rate, identical=plain)
    return copies


def _cut(x, rate):
    # Same soft edges as Player. The input retains the history of the complete title.
    return _fade(x[42 * rate : 52 * rate], rate)


def _fade(data, rate):
    segment = data.copy()
    edge = round(0.015 * rate)
    ramp = np.sin(np.linspace(0, np.pi / 2, edge)) ** 2
    segment[:edge] *= ramp[:, None]
    segment[-edge:] *= ramp[::-1, None]
    return segment


def prepare(source, rate, profiles, *, device=False):
    """Full synthetic title in, verified PCM24 for the same 10 s passage out."""
    _samples(source, rate)
    check(
        len(source) >= 52 * rate and np.abs(source).max() < 1,
        "Ausschnitt fehlt oder Eingang übersteuert",
    )
    check(len(profiles) in (1, 2) and type(device) is bool, "Anzahl oder Signalweg unklar")
    x = np.array(source, dtype="<f8", order="C", copy=True)
    signature = sha256(x.tobytes()).hexdigest()
    ids = [None]
    versions = [_cut(x, rate)]
    for profile in profiles:
        check(
            isinstance(profile, dsp.Profile) and not profile.is_neutral(), "Aktives Profil erforderlich"
        )
        ids.append(hearing.fingerprint(profile))
        # Check the full synthetic title even in the device example. Never put
        # filtered samples in the device path.
        filtered, info = dsp.apply_source(x, rate, profile)
        check(
            not info["warnings"] and not any(info["delay_samples"]) and filtered.shape == x.shape,
            "Kanal, Laufzeit oder Aussteuerung prüfen",
        )
        versions.append(versions[0] if device else _cut(filtered, rate))
    copies = _match(versions, rate, plain=device)
    check(
        signature == sha256(x.tobytes()).hexdigest()
        and ids[1:] == [hearing.fingerprint(p) for p in profiles],
        "Quelle oder Filter verändert",
    )
    result = Render(signature, rate, 42 * rate, 10 * rate, tuple(ids), copies, device)
    result.check(len(copies))
    return result


def recordings(aligned, rate):
    """Artificial aligned returns only. Alignment and acoustic level need separate proof."""
    check(len(aligned) in (2, 3), "Zwei oder drei Aufnahmen erforderlich")
    for x in aligned:
        _samples(x, rate)
        check(len(x) == rate * 10, "Abschnitt prüfen")
    # A device filter can keep ringing beyond the original fade. If any
    # captured sample ends abruptly, apply identical edges to the whole set.
    if any(np.any(x[[0, -1]]) for x in aligned):
        aligned = tuple(_fade(x, rate) for x in aligned)
    return _match(aligned, rate)
