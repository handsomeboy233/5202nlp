"""Reconstruct a reviewed correction in a fresh folder from an exact release."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verify(root, expected):
    for name, digest in expected.items():
        path = root / name
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a regular release file at {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected release content in {name}")


def rebuild(source, destination):
    source = source.resolve(strict=True)
    if destination.is_symlink() or destination.exists():
        raise ValueError("Choose a new output directory")
    destination = destination.resolve()
    if destination.is_relative_to(source):
        raise ValueError("Choose an output outside the input release")
    manifest = json.loads((HERE / "digests.json").read_text())
    verify(source, manifest["before"])
    with tempfile.TemporaryDirectory(dir=destination.parent) as td:
        output = Path(td) / "release"
        for name in manifest["before"]:
            (output / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, output / name)
        subprocess.run(
            ["git", "apply", "--no-index", "--unidiff-zero", str(HERE / "correction.patch")],
            cwd=output,
            check=True,
        )
        verify(output, manifest["after"])
        destination.mkdir()
        try:
            for item in output.iterdir():
                item.rename(destination / item.name)
        except OSError:
            shutil.rmtree(destination)
            raise
    verify(source, manifest["before"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    opts = parser.parse_args()
    rebuild(opts.source, opts.destination)
