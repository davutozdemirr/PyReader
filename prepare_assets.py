"""Restore the frame archive from the ten parts tracked in Git."""
import hashlib
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIGEST = "2bab10821d91e2932dd5f1a4e0d79773d05a7a6d4711109c93d35b54f7facfd5"


def prepare():
    target = ROOT / "client/art/models.zip"
    if target.is_file():
        # Keep local artwork created by render.py.
        return
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        with temp.open("wb") as out:
            for i in range(10):
                data = (ROOT / "frames" / f"models.{i:02}.part").read_bytes()
                digest.update(data)
                out.write(data)
        if digest.hexdigest() != DIGEST:
            raise ValueError("Frame archive checksum mismatch. Check the files in frames/.")
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    prepare()
