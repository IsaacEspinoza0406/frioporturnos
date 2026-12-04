"""Empaqueta una revisión Git, no el árbol de trabajo ni su caché."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "FrioPorTurnos-local"
HISTORICAL_USED = {
    "search_original_historical.json", "search_reference_historical.json",
    "search_compare_historical.json", "search_demo_reference_historical.json",
    "search_compare_synthetic.json",
}
ROOT_FILES = {"README.md", "pyproject.toml"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def entry(archive, name, data):
    member = tarfile.TarInfo(f"{PREFIX}/{name}")
    member.size = len(data)
    member.mtime = 0
    member.mode = 0o644
    archive.addfile(member, io.BytesIO(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", default="HEAD")
    args = parser.parse_args()
    rev = git("rev-parse", "--verify", f"{args.revision}^{{commit}}").decode().strip()
    source = git("archive", "--format=tar", rev)
    with tarfile.open(fileobj=io.BytesIO(source)) as archive:
        data = {m.name: archive.extractfile(m).read() for m in archive if m.isfile()}
    active = {f"{Path(path).parent}/{json.loads(data[path])['file']}" for path in data
              if path.startswith("data/climate/capitals/") and path.endswith("/current.json")}
    files = {}
    for name, buf in data.items():
        p = Path(name)
        if name in ROOT_FILES or name.startswith(("examples/", "frioporturnos/", "tests/", "scripts/")):
            files[name] = buf
        elif name.startswith("docs/"):
            files[name] = buf
        elif p.parent == Path("results") and p.name in HISTORICAL_USED:
            files[name] = buf
        elif name.startswith("data/") and (not name.startswith("data/climate/capitals/") or
                                            name in active or name.endswith("/current.json")):
            files[name] = buf
    missing = {f"results/{name}" for name in HISTORICAL_USED} | active
    if missing - files.keys():
        raise SystemExit(f"Faltan dependencias: {sorted(missing - files.keys())}")
    metadata = {"revision": rev, "algorithm": "SHA-256", "files": [
        {"path": name, "sha256": hashlib.sha256(buf).hexdigest(), "bytes": len(buf)}
        for name, buf in sorted(files.items())],
        "historical_reports": sorted(f"results/{name}" for name in HISTORICAL_USED)}
    files["MANIFIESTO.json"] = (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as stream, \
            tarfile.open(mode="w", fileobj=stream, format=tarfile.PAX_FORMAT) as archive:
        for name, buf in sorted(files.items()):
            entry(archive, name, buf)
    print(f"{args.output.absolute()} · {len(files)} archivos · {rev}")


if __name__ == "__main__":
    main()
