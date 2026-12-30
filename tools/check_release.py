"""Fail closed for a first public snapshot. Never print suspicious bytes or paths."""

from pathlib import Path
import argparse
import hashlib
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = set(
    """
.gitattributes
LICENSE
SIGNING.md
tools/package_store.py
tools/verify_signature.ps1
.gitignore
README.md
PRIVACY.md
CONTRIBUTING.md
SECURITY.md
build.py
version.txt
requirements.txt
requirements-render.txt
model.frag
render.py
client/PyReader.py
client/motion.py
client/playback.py
native/player.c
compile_player.py
requirements-build.txt
tools/benchmark.py
tests/test_playback.py
client/telemetry.py
client/tray.py
client/fleet.py
client/hub.py
client/art/logo.png
prepare_assets.py
frames/models.00.part
frames/models.01.part
frames/models.02.part
frames/models.03.part
frames/models.04.part
frames/models.05.part
frames/models.06.part
frames/models.07.part
frames/models.08.part
frames/models.09.part
client/art/PyReader.ico
client/art/lz4-LICENSE
docs/README.en.md
examples/pulse_demo.py
tests/test_core.py
tools/check_release.py
tools/render_banner.py
.github/workflows/release.yml
README.tr.md
tests/test_language.py
tests/smoke_windows.py
installer.iss
client/language.py
docs/media/en/pyreader.gif
docs/media/tr/pyreader.gif
docs/media/en/dashboard.png
docs/media/tr/dashboard.png
docs/media/en/history.png
docs/media/tr/history.png
docs/media/en/profile.png
docs/media/tr/profile.png
""".split()
)
# Binary changes require a separate visual/content review.
ART = {
    "client/art/logo.png": "53105e0c9117146d31194c8c59783682e9792dcb7047125769b65f68f382f5bb",
    "frames/models.00.part": "433dc23b2a292e27f7b194d772ab2f752f180dffcaf7118ea0d090060a1b4003",
    "frames/models.01.part": "1bd83cd1cf6a897de9712bca0d54fa5eeaae9e5df3d7e18e2e90560c71cfb469",
    "frames/models.02.part": "dbdcdfa680ff7e49ecb268320c2d75083ba1555bdab53311ac3386c89713e9ab",
    "frames/models.03.part": "9a0e32d0ed3dea53e44f442dda33f37d1952597e7a1dcac83224e2a7fa3d58c9",
    "frames/models.04.part": "0a6f4b9093394c096f53722dca49513d229e240a16be3887c9f9e17d85a27d6c",
    "frames/models.05.part": "788bec31502631c793a9390a659873530830aa741d4ba3f5cd926dc8736c76f5",
    "frames/models.06.part": "d7df6aa43b0ac38cc9fb4406438ce62f1051208efce3e696d0841bb2c0c9553f",
    "frames/models.07.part": "22aa86de5a1941fea5f83311f7688249e8c3534167232deba7abc8f79a1edf5e",
    "frames/models.08.part": "d437aa46eebb292c4e32600b76892ba48ecd507265195963db5a78b919d1c60e",
    "frames/models.09.part": "393ad8f7bba311ac3ef3b7386ea2c57ccea26b36ac42672b119e2f77c2870ebf",
    "client/art/PyReader.ico": "fecb289ca118d8f8dea4cb899dac8d573c6ae87e81ac047dfc656629c99e3a5c",
    "docs/media/en/pyreader.gif": "07f77a81701872948dcfe1c75e6cb51d61fc4531e2074d3ff7c005d7c95bd307",
    "docs/media/tr/pyreader.gif": "d8096a082855a5ff275b74f6cb8d4eba13e88ed113c6e0d86483255e8ecb99ac",
    "docs/media/en/dashboard.png": "fe64b6abcfa0e9d5bdd5d786b3654be6b4057b261830dbdd8cc98cb6f6794e16",
    "docs/media/tr/dashboard.png": "dc5d2cba618dcfd82e59f9a71f1ad39a5fe2f6d1f6a0264ab1cbf29379807887",
    "docs/media/en/history.png": "bb8c3c242e904344a8b82e6c8cf1fe444005160943c9f50ab4e820de1d6697c0",
    "docs/media/tr/history.png": "046835bb4d0c5e949069b856b2a05c081858aad3f63891bcd2893446ea8e2050",
    "docs/media/en/profile.png": "9d0a32f2cd97dd2196a5bb3f49633c7757082af7941eec1e01a2270c306bf068",
    "docs/media/tr/profile.png": "b04af233271381dd93ae77b20a002cb28550a02f078fb56b6faa9e42f61838bc",
}
RULES = [
    (
        "home path",
        r"(?i)(?:[a-z]:[\\/]+(?:users|documents and settings)[\\/]+|/(?:home|users)/)[^\\/ \n]+",
    ),
    ("mail", r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b"),
    ("key block", r"-{5}BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY"),
    (
        "access key",
        r"\b(?:gh[pousr]_[\w]{28,}|github_pat_[\w]{22,}|AKIA[A-Z0-9]{16}|xox[bp]-[\w-]{16,}|sk-[\w-]{20,})\b",
    ),
    ("bot credential", r"(?<!\d)\d{7,12}:[\w-]{30,}"),
    ("credential URL", r"(?i)https?://\S+:\S+@"),
    (
        "credential value",
        r"""(?i)\b(?:token|secret|password|api[_-]?key|authorization|cookie)\s*[:=]\s*["'][\w.+/-]{14,}""",
    ),
]


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.DEVNULL)


def get_index():
    if not (ROOT / ".git").exists():
        raise ValueError("no index")
    result = set()
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        header, raw = row.split(b"\t", 1)
        mode, _, slot = header.split()
        if mode != b"100644" or slot != b"0":
            raise ValueError("unexpected git mode")
        result.add(raw.decode("utf8"))
    return result


def working_tree():
    result = set()
    for p in ROOT.rglob("*"):
        parts = p.relative_to(ROOT).parts
        if parts[0] == ".git":
            continue
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
            raise ValueError("links are not public files")
        if p.is_file():
            result.add(p.relative_to(ROOT).as_posix())
    return result


def verify(index):
    paths = get_index() if index else working_tree()
    missing, extra = PUBLIC_FILES - paths, paths - PUBLIC_FILES
    if missing or extra:
        print(
            f"STOP: {len(missing)} missing, {len(extra)} unreviewed files. Check the file list locally."
        )
        return 1
    failures = 0
    for name in sorted(paths):
        blob = git("show", ":" + name) if index else (ROOT / name).read_bytes()
        if name in ART:
            if hashlib.sha256(blob).hexdigest() != ART[name]:
                failures += 1
                print("Asset changed, review required:", name)
            continue
        text = blob.decode("utf-8-sig")
        for reason, pattern in RULES:
            match = re.search(pattern, text)
            if match:
                failures += 1
                print(name, "line", text.count("\n", 0, match.start()) + 1, reason)
        if "\0" in text:
            failures += 1
            print("Unexpected binary data:", name)
    if failures:
        print(f"STOP: {failures} review items.")
        return 1
    print(
        f"OK: {len(paths)} reviewed file names, {len(ART)} asset hashes, no configured pattern matches."
    )
    print("Also inspect any changes, commit identity and repository history before publishing.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--index", action="store_true", help="Read the complete Git index, including staged changes"
    )
    try:
        sys.exit(verify(parser.parse_args().index))
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit("STOP: Could not read the complete release. Check files and Git state.")
