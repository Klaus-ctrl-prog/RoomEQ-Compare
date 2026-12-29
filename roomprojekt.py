"""Local exercise hand-offs. Data only, no imports from the project folder.

The checksums here detect accidental changes. They cannot establish
authenticity, physical routing or permissions. Every record is synthetic.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FORMAT = "RoomEQ-Übung-1"
MAX_ENTRY = 16 * 1024 * 1024
MAX_INDEX = 1024 * 1024
MAX_COUNT = 512
HEX = r"[0-9a-f]{64}"
KEY = r"[0-9a-f]{32}"
MSG = "Projekt beschädigt. Letzte vollständige Sicherung prüfen. / Check the project backup."
BUSY = "Projekt wird gerade gespeichert. Bitte neu öffnen. / Project is busy. Reopen it."
CHANGED = "Projekt geändert. Neu einlesen. / Project changed. Reload it."
LOCATION = "Lokalen Projektordner ohne Verknüpfung wählen. / Use an unlinked local folder."


def _need(ok, reason=MSG):
    if not ok:
        raise ValueError(reason)


def _key(s, pattern):
    _need(isinstance(s, str) and re.fullmatch(pattern, s) is not None)


def _node(s):
    _key(s, r"[a-z][a-z0-9_-]{0,30}(?:\.[a-z0-9_-]{1,30})?")


def _label(name):
    _need(
        isinstance(name, str)
        and name.isprintable()
        and 1 <= len(name) <= 80
        and name.strip() == name
        and not any(x in name for x in '/\\<>:"|?*'),
        "Projektname prüfen. / Check the project name.",
    )


def _reserved(name):
    check = getattr(os.path, "isreserved", None)
    return check(name) if check else Path(name).is_reserved()


def _local(p):
    _need(p.is_absolute() and ".." not in p.parts, LOCATION)
    if os.name == "nt":
        import ctypes

        _need(
            len(p.drive) == 2
            and p.drive.endswith(":")
            and all(
                ":" not in s and not s.endswith((" ", ".")) and not _reserved(s)
                for s in p.parts[1:]
            )
            and ctypes.windll.kernel32.GetDriveTypeW(p.anchor) in (2, 3),
            LOCATION,
        )
    for part in (*reversed(p.parents), p):
        try:
            info = part.lstat()
        except FileNotFoundError:
            break
        _need(
            not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (
                stat.S_ISDIR(info.st_mode)
                or (part == p and stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
            ),
            LOCATION,
        )
    return p


def location():
    if os.name == "nt":
        _need(bool(os.environ.get("LOCALAPPDATA")), LOCATION)
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return _local(base / "RoomEQ" / "Projekte")


def _project(key):
    _key(key, KEY)
    return _local(location() / key)


def _hash(buf):
    return hashlib.sha256(buf).hexdigest()


def _bytes(obj):
    try:
        return (
            json.dumps(
                obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            + "\n"
        ).encode()
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(MSG) from exc


def _load(f, limit, expected=None):
    try:
        with _local(f).open("rb") as stream:
            data = stream.read(limit + 1)
        _need(0 < len(data) <= limit)
        if expected is not None:
            _need(_hash(data) == expected)
        value = json.loads(data.decode("utf8"))
        _need(isinstance(value, dict) and _bytes(value) == data)
        return value, _hash(data)
    except PermissionError as exc:
        if getattr(exc, "winerror", None) in (32, 33):
            raise ValueError(BUSY) from exc
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError(MSG) from exc


def _same_index(path, expected):
    # A newer index is a normal race. A broken document still fails validation.
    doc, current = _load(path, MAX_INDEX)
    if current != expected:
        _need("projekt" in doc and doc.get("sha256") == _hash(_bytes(doc["projekt"])))
        raise ValueError(BUSY)


def _save(f, buf):
    with _local(f).open("xb") as stream:
        stream.write(buf)
        stream.flush()
        os.fsync(stream.fileno())
    _load(f, len(buf), _hash(buf))


@contextmanager
def _lock(folder):
    """A dead process releases the OS lock. Its temporary data stay unreferenced."""
    with _local(folder / "Schreiben.lock").open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(BUSY) from exc
        yield


def _publish(folder, meta, previous):
    encoded = _bytes({"projekt": meta, "sha256": _hash(_bytes(meta))})
    _need(len(encoded) <= MAX_INDEX)
    temporary = folder / (uuid.uuid4().hex + ".tmp")
    _save(temporary, encoded)
    target = _local(folder / "Projekt.json")
    if previous is None:
        _need(not os.path.lexists(target), CHANGED)
    else:
        _same_index(target, previous)
    # Windows readers can briefly prevent replacement of the open index.
    for attempt in range(4):
        try:
            os.replace(temporary, target)
            break
        except PermissionError as exc:
            if attempt == 3:
                raise ValueError(BUSY) from exc
            time.sleep(0.025)
            if previous is None:
                _need(not os.path.lexists(_local(target)), CHANGED)
            else:
                _same_index(target, previous)
    _same_index(target, _hash(encoded))


def _payload(data):
    _need(type(data) is dict)
    _need(json.loads(_bytes(data)) == data)
    pending = [data]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            _need(
                item.get("synthetisch", True) is True and item.get("freigabe", False) is False,
                "Nur Übungsdaten ohne Freigabe. / Practice data only.",
            )
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)


def _record(project, ref):
    _key(ref, HEX)
    row, _ = _load(project.folder / (ref + ".json"), MAX_ENTRY, ref)
    _need(set(row) == {"projekt", "schritt", "quellen", "daten", "synthetisch", "nr"})
    _need(row["projekt"] == project.key and row["synthetisch"] is True)
    _node(row["schritt"])
    _need(type(row["quellen"]) is dict and type(row["nr"]) is int)
    _payload(row["daten"])
    return row


@dataclass(frozen=True)
class Project:
    folder: Path
    name: str
    created: str
    checksum: str
    entries: tuple[tuple[str, str], ...]
    stale: tuple[str, ...]

    @property
    def key(self):
        return self.folder.name

    @property
    def label(self):
        return f"{self.name} · {self.created[:10]} {self.created[11:16]} · {self.key[:8]}"

    def history(self, node):
        return tuple(ref for name, ref in self.entries if name == node)

    def available(self, node):
        return node not in self.stale and bool(self.history(node))

    def ref(self, node):
        _node(node)
        _need(
            node not in self.stale, f"{node} ist veraltet. Vorgänger neu prüfen. / Outdated result."
        )
        refs = self.history(node)
        _need(refs, f"{node} fehlt. Vorigen Schritt abschließen. / Missing input.")
        return refs[-1]

    def read(self, node):
        current = open_project(self.key)
        _need(current == self, CHANGED)
        row = _record(current, current.ref(node))
        _same_index(self.folder / "Projekt.json", self.checksum)
        return row["daten"]

    def write(self, node, data, parents=()):
        _node(node)
        _payload(data)
        _need(type(parents) in (list, tuple) and all(isinstance(k, str) for k in parents))
        _need((node == "plan") == (not parents) and len(set(parents)) == len(parents))
        _need(self.folder == _project(self.key), LOCATION)
        with _lock(self.folder):
            current = open_project(self.key)
            _need(current == self, CHANGED)
            _need(len(self.entries) < MAX_COUNT, "Projekt voll. / Project full.")
            sources = {p: self.ref(p) for p in parents}
            latest = dict(self.entries)
            todo = list(parents)
            seen = set()
            while todo:
                part = todo.pop()
                _need(part != node, "Kreis im Projekt. / Circular dependency.")
                if part not in seen:
                    seen.add(part)
                    todo.extend(_record(current, latest[part])["quellen"])
            row = {
                "projekt": self.key,
                "synthetisch": True,
                "nr": len(self.entries) + 1,
                "schritt": node,
                "quellen": sources,
                "daten": data,
            }
            buf = _bytes(row)
            _need(len(buf) <= MAX_ENTRY, "Ergebnis zu groß. / Result too large.")
            ref = _hash(buf)
            dest = self.folder / (ref + ".json")
            if os.path.lexists(_local(dest)):
                _load(dest, MAX_ENTRY, ref)
            else:
                temporary = self.folder / (uuid.uuid4().hex + ".tmp")
                _save(temporary, buf)
                _need(not os.path.lexists(_local(dest)), CHANGED)
                os.replace(temporary, dest)
            _need(current == open_project(self.key), CHANGED)
            _need(_record(current, ref) == row)
            meta = _index(self.key, self.name, self.created, [h for _, h in self.entries] + [ref])
            _publish(self.folder, meta, self.checksum)
            new = open_project(self.key)
            _need(new.ref(node) == ref)
            return new


def _index(key, name, created, records):
    return {
        "format": FORMAT,
        "id": key,
        "name": name,
        "erstellt": created,
        "synthetisch": True,
        "staende": records,
    }


def create(name=None):
    now = datetime.now().astimezone()
    name = f"Übung {now:%d.%m.%Y %H-%M}" if name is None else name
    _label(name)
    key = uuid.uuid4().hex
    folder = _project(key)
    folder.mkdir(parents=True, exist_ok=False)
    _publish(folder, _index(key, name, now.isoformat(timespec="seconds"), []), None)
    return open_project(key)


def open_project(key):
    folder = _project(key)
    idx = folder / "Projekt.json"
    doc, h = _load(idx, MAX_INDEX)
    info = doc.get("projekt")
    _need(isinstance(info, dict) and set(doc) == {"projekt", "sha256"})
    _need(doc["sha256"] == _hash(_bytes(info)))
    name, created, records = (info.get(k) for k in ("name", "erstellt", "staende"))
    _label(name)
    _need(info == _index(key, name, created, records) and info["synthetisch"] is True)
    if not (
        isinstance(name, str)
        and isinstance(created, str)
        and isinstance(records, list)
        and len(records) <= MAX_COUNT
    ):
        raise ValueError(MSG)
    try:
        parsed = datetime.fromisoformat(created)
    except ValueError as exc:
        raise ValueError(MSG) from exc
    _need(parsed.tzinfo is not None and parsed.isoformat(timespec="seconds") == created)
    tmp = Project(folder, name, created, h, (), ())
    entries = []
    latest = {}
    deps = {}
    stale = set()
    for serial, ref in enumerate(records, 1):
        row = _record(tmp, ref)
        node, parents = row["schritt"], row["quellen"]
        _need(row["nr"] == serial and (node == "plan") == (not parents) and node not in parents)
        _need(
            all(
                parent in latest and latest[parent] == source and parent not in stale
                for parent, source in parents.items()
            )
        )
        ancestors = set(parents)
        for parent in parents:
            ancestors.update(deps[parent])
        _need(node not in ancestors)
        stale.update(k for k, keys in deps.items() if node in keys)
        stale.discard(node)
        latest[node] = ref
        deps[node] = ancestors
        entries.append((node, ref))
    _same_index(idx, h)
    return Project(folder, name, created, h, tuple(entries), tuple(sorted(stale)))


@dataclass(frozen=True)
class Choice:
    projects: tuple[Project, ...]
    matches: tuple[Project, ...]
    errors: tuple[str, ...]

    @property
    def offer(self):
        return self.matches[0] if len(self.matches) == 1 else None


def find(*required):
    for key in required:
        _node(key)
    root = location()
    items = []
    errors = []
    if root.exists():
        for folder in sorted(root.iterdir()):
            if not re.fullmatch(KEY, folder.name):
                continue
            try:
                items.append(open_project(folder.name))
            except (OSError, ValueError) as exc:
                reason = BUSY if str(exc) == BUSY else MSG
                errors.append(f"{folder.name[:8]} · {reason}")
    return Choice(
        tuple(items),
        tuple(p for p in items if all(p.available(k) for k in required)),
        tuple(errors),
    )


def check_routes(expected, used):
    """One (channel, filter ID) per application. Compare independently observed uses."""
    reason = "Filter fehlt, ist doppelt oder dem falschen Kanal zugeordnet. / Check filter routing."
    for route in (expected, used):
        _need(type(route) in (list, tuple) and route, reason)
        _need(
            all(
                type(r) in (tuple, list)
                and len(r) == 2
                and r[0] in ("L", "R", "Sub")
                and isinstance(r[1], str)
                and r[1].strip() == r[1]
                and r[1]
                for r in route
            ),
            reason,
        )
        _need(len(set(map(tuple, route))) == len(route), reason)
    _need(set(map(tuple, expected)) == set(map(tuple, used)), reason)
