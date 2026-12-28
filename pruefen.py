"""Check a clean, extracted RoomEQ-Compare tree and build the offline package."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
PY = (sys.executable, "-I", "-B", "-X", "utf8")


def main():
    dest = Path(sys.argv[1]).absolute()
    if dest.resolve().is_relative_to(ROOT):
        raise ValueError("Choose an empty destination outside the source tree")
    dest.mkdir()
    files = json.loads((ROOT / "Dateiliste.json").read_text("utf8")) + ["Dateiliste.json"]
    paths = list(ROOT.rglob("*"))
    if any(p.is_symlink() or getattr(p, "is_junction", lambda: False)() for p in paths):
        raise ValueError("Links in source tree")
    if sorted(files) != sorted(p.relative_to(ROOT).as_posix() for p in paths if p.is_file()):
        raise ValueError("Unexpected file set. Use a clean extracted copy")
    payload = {name: (ROOT / name).read_bytes() for name in sorted(files)}
    private = re.compile(rb"(?i)([A-Z]:[\\/]+Users[\\/]+|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
                         rb"DESKTOP-[A-Z0-9]{5,}|gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[a-z0-9]{20,}|"
                         rb"(?<!\d)\d{3}-\d{4}(?!\d))")
    for name, b in payload.items():
        if private.search(b):
            raise ValueError("Review before packaging: " + name)

    def run(*args):
        subprocess.run([*PY, *args], cwd=ROOT, check=True)

    run("-m", "unittest", "discover", "-s", "tests", "-v")
    run("bilder.py", dest / "images")
    for lang in ("de", "en"):
        if (dest / "images" / (lang + ".svg")).read_bytes() != payload["images/" + lang + ".svg"]:
            raise ValueError("Unexpected diagram")
        run("compare.py", "-o", dest / lang, *(["--en"] if lang == "en" else []))
        report = (dest / lang / "RoomEQ-Compare.html").read_bytes()
        if report != payload["Berichte/" + lang + ".html"]:
            raise ValueError("Example report does not match the input: " + lang)
    archive = dest / "RoomEQ-Compare-0.2.0.zip"
    with zipfile.ZipFile(archive, "x") as z:
        for n, data in payload.items():
            info = zipfile.ZipInfo("RoomEQ-Compare/" + n)
            info.create_system = 0
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or any(z.read("RoomEQ-Compare/" + n) != b for n, b in payload.items()):
            raise ValueError("ZIP mismatch")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    (dest / "SHA256.txt").write_text(checksum + "  " + archive.name + "\n", encoding="utf8")
    print(len(files), checksum)


if __name__ == "__main__":
    main()
