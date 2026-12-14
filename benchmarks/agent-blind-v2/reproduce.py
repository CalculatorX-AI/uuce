"""Run the unchanged pre-registered grader against its original host wheel."""
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile
import compare


def main():
    lock = compare.load(compare.ROOT / "lock.json")
    wheel = compare.HOST / "uuce_verified_host-0.1.0-py3-none-any.whl"
    compare.check(wheel, lock[wheel.name])
    with TemporaryDirectory() as folder, ZipFile(wheel) as package:
        guard = Path(folder, "uuce_guard")
        guard.mkdir()
        for name in ("__init__.py", "intent.py", "units.py"):
            (guard / name).write_bytes(package.read("uuce_guard/" + name))
        compare.HOST = Path(folder)
        compare.main()


if __name__ == "__main__":
    main()
