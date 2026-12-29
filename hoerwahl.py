"""One synthetic preference round. No device, microphone, real files or audio."""

from __future__ import annotations

import json
import secrets
from hashlib import sha256
from pathlib import Path

from lokalpfad import lokal

NONE = "none"
# Disjoint symbols for the two people, then a different set on the next round.
SIGNS = (("○", "△", "□"), ("◇", "☆", "＋"), ("♣", "♥", "♠"), ("☀", "☂", "☾"))
VERSIONS = ("0", "A", "B")


def _raw(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(data):
    return sha256(data).hexdigest()


def _verify(path, expected):
    with lokal(path).open("rb") as f:
        if f.read(len(expected) + 1) != expected:
            raise ValueError("changed")


def _save(path, data):
    with lokal(path).open("xb") as f:
        f.write(data)
    _verify(path, data)


class Turn:
    """Only the current participant can complete an individually started example."""

    def __init__(self, signs):
        self._signs = signs
        self._heard = set()
        self._pending = None
        self._ended = False

    @property
    def signs(self):
        return self._signs

    @property
    def heard(self):
        return frozenset(self._heard)

    @property
    def ready(self):
        return not self._ended and self._pending is None and set(self.signs) == self._heard

    def start(self, sign):
        if self._ended or self._pending is not None or sign not in self.signs:
            raise ValueError("start")
        self._pending = (secrets.token_hex(16), sign)
        return self._pending[0]

    def finish(self, token, completed):
        if self._pending is None or self._pending[0] != token or type(completed) is not bool:
            raise ValueError("completion")
        if completed:
            self._heard.add(self._pending[1])
        self._pending = None

    def close(self):
        if self._pending is not None or self._ended:
            raise ValueError("busy")
        self._ended = True


def _assignment(signs, role):
    # These are fingerprints of artificial descriptors only, never of heard audio.
    versions = secrets.SystemRandom().sample(VERSIONS[: len(signs)], len(signs))
    return {
        sign: {"version": v, "copy": _digest(_raw(["example", role, v, 42, 52]))}
        for sign, v in zip(signs, versions, strict=True)
    }


class Practice:
    """A commitment is the only persistent record until all turns are closed."""

    def __init__(self, root: Path, size: int, joint: bool, *, evidence=None, _previous=None):
        if type(size) is not int or size not in (2, 3) or type(joint) is not bool:
            raise ValueError("mode")
        self._previous = _previous
        self._evidence = evidence
        if evidence is not None:
            evidence.check(size)
        offset = 0 if _previous is None else 2 - _previous._offset
        self._offset = offset
        self._turns = [Turn(signs[:size]) for signs in SIGNS[offset : offset + 1 + joint]]
        self._index = 0
        self._votes = []
        self._files = {}
        self._draw = {
            "schema": "RoomEQ-Compare.practice.1",
            "nonce": secrets.token_hex(32),
            "place": "P01",
            "channels": ["L", "R"],
            "seconds": [42, 52],
            "synthetic": True,
            "sets": [_assignment(t.signs, i) for i, t in enumerate(self._turns)],
            "previous": None if _previous is None else _digest(_previous._files["Wahl.json"]),
        }
        if evidence is not None:
            self._draw["evidence"] = evidence.summary()
            for index, key in enumerate(self._draw["sets"]):
                clips = evidence.recordings if index else evidence.render.copies
                for value in key.values():
                    value["copy"] = clips[VERSIONS.index(value["version"])].digest
        self._commitment = (_digest(_raw(self._draw)) + "\n").encode()
        self.folder = lokal(root / secrets.token_hex(16))
        self.folder.mkdir(parents=True)
        _save(self.folder / "Start.sha256", self._commitment)

    @property
    def current(self):
        return self._turns[self._index] if self._index < len(self._turns) else None

    def anonymous(self):
        """In-memory second view. Never pass the session or its key to the second party."""
        if self._index != 1 or self.current is None or self._evidence is None:
            raise ValueError("not ready")
        self._check()
        key = self._draw["sets"][1]
        clips = self._evidence.recordings
        return {sign: (clips[VERSIONS.index(v["version"])].data, v["copy"]) for sign, v in key.items()}

    def _check(self):
        if self._evidence is not None and self._evidence.summary() != self._draw.get("evidence"):
            raise ValueError("evidence")
        _verify(self.folder / "Start.sha256", self._commitment)
        if (_digest(_raw(self._draw)) + "\n").encode() != self._commitment:
            raise ValueError("draw")
        for i, (vote, seal) in enumerate(self._votes):
            if _digest(_raw([self._draw["nonce"], i, vote])) != seal:
                raise ValueError("vote")
        for name, data in self._files.items():
            _verify(self.folder / name, data)

    def _submit(self, turn, vote):
        self._check()
        if turn is None or turn is not self.current:
            raise ValueError("turn")
        turn.close()
        seal = _digest(_raw([self._draw["nonce"], self._index, vote]))
        self._votes.append((vote, seal))
        self._index += 1

    def seal(self, turn, sign):
        if (
            turn is None
            or turn is not self.current
            or not turn.ready
            or sign not in (*turn.signs, NONE)
        ):
            raise ValueError("incomplete")
        record = self._draw["sets"][self._index]
        entry = record.get(sign, {"version": NONE, "copy": None})
        self._submit(turn, {"sign": sign, **entry, "heard": sorted(turn.heard)})

    def unavailable(self, turn):
        if self._index != 1:
            raise ValueError("first")
        self._submit(turn, None)

    def _completed(self):
        self._check()
        if "RoomEQ-Compare.html" not in self._files:
            raise ValueError("unfinished")
        return json.loads(self._files["Wahl.json"])

    def summary(self, *, en=False):
        data = self._completed()
        names = {
            "0": "No EQ" if en else "Ohne EQ",
            "A": "A",
            "B": "B",
            NONE: "No clear preference" if en else "Keine klare Vorliebe",
        }
        votes = data["votes"]
        lines = [("Your choice · " if en else "Deine Wahl · ") + names[votes[0]["version"]]]
        if len(votes) == 1:
            lines.append("Second opinion · Not collected" if en else "Zweites Urteil · Nicht erhoben")
        elif votes[1] is None:
            lines.append("Astra · Not auditioned" if en else "Astra · Nicht abgehört")
        else:
            lines.append(
                ("Second person · " if en else "Zweite Person · ") + names[votes[1]["version"]]
            )
        return "\n".join(lines)

    def repeat(self):
        data = self._completed()
        sets = data["draw"]["sets"]
        return Practice(
            self.folder.parent, len(sets[0]), len(sets) == 2, evidence=self._evidence, _previous=self
        )

    def reveal(self, *, en=False):
        import hoerblatt

        if self.current is not None or self._files or len(self._votes) != len(self._turns):
            raise ValueError("incomplete")
        self._check()
        old = None if self._previous is None else self._previous._completed()
        votes = [v for v, _ in self._votes]
        record = {"draw": self._draw, "votes": votes, "commitment": self._commitment.decode().strip()}
        comparison = None if old is None else old["votes"]
        page = hoerblatt.render(record, comparison, en).encode()
        self._files = {"Wahl.json": _raw(record), "RoomEQ-Compare.html": page}
        for name, data in self._files.items():
            _save(self.folder / name, data)
        self._check()
        self._previous = None
        return self.folder / "RoomEQ-Compare.html", _digest(page)
