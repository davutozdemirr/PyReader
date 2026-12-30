"""Build an unsigned x64 MSIX for Microsoft Store certification, without personal settings."""

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def package(args):
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", args.identity) or not args.publisher.startswith("CN="):
        raise ValueError("Use the exact package identity and publisher from Partner Center.")
    version = re.search(r"'ProductVersion','([0-9.]+)'", (ROOT / "version.txt").read_text()).group(1)
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"PyReader-{version}-x64.msix"
    with tempfile.TemporaryDirectory() as folder:
        stage = Path(folder)
        shutil.copyfile(args.exe, stage / "PyReader.exe")
        assets = stage / "Assets"
        assets.mkdir()
        with Image.open(ROOT / "client/art/PyReader.ico") as logo:
            for size in (44, 50, 150):
                logo.resize((size, size), Image.Resampling.LANCZOS).save(assets / f"Logo{size}.png")
        title = escape(args.title)
        manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
  xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
  xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
  IgnorableNamespaces="uap rescap">
  <Identity Name={quoteattr(args.identity)} Publisher={quoteattr(args.publisher)}
            Version="{version}.0" ProcessorArchitecture="x64"/>
  <Properties>
    <DisplayName>{title}</DisplayName>
    <PublisherDisplayName>{escape(args.publisher_name)}</PublisherDisplayName>
    <Logo>Assets\\Logo50.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0"/>
  </Dependencies>
  <Resources><Resource Language="en-US"/><Resource Language="tr-TR"/></Resources>
  <Applications>
    <Application Id="PyReader" Executable="PyReader.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName={quoteattr(args.title)} Description="Python process and bot manager"
        Square150x150Logo="Assets\\Logo150.png" Square44x44Logo="Assets\\Logo44.png" BackgroundColor="#111A29"/>
    </Application>
  </Applications>
  <Capabilities><rescap:Capability Name="runFullTrust"/></Capabilities>
</Package>"""
        (stage / "AppxManifest.xml").write_text(manifest, encoding="utf-8")
        subprocess.run([args.makeappx, "pack", "/d", stage, "/p", out, "/o"], check=True)
    with ZipFile(out) as package_file:
        if package_file.testzip() or package_file.read("PyReader.exe") != args.exe.read_bytes():
            raise ValueError("Packaged executable mismatch")
    print(out.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--publisher-name", required=True)
    parser.add_argument("--title", default="PyReader")
    parser.add_argument("--makeappx", default="MakeAppx.exe")
    parser.add_argument("--exe", type=Path, default=ROOT / "dist/PyReader.exe")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    package(parser.parse_args())
