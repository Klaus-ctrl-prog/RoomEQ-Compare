"""Local raw table only. Never connects to REW or changes a measurement."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import klirr
from klirr.exceptions import RewDistortionError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--en", action="store_true")
    args = parser.parse_args()
    try:
        package = klirr.read(args.folder.absolute())
        text = klirr.summary(package, args.en)
    except (OSError, RewDistortionError, ValueError, OverflowError, RecursionError) as exc:
        code = exc.code if isinstance(exc, RewDistortionError) else "FILE_OR_DATA"
        print("Cannot read" if args.en else "Einlesen gesperrt", code, file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
