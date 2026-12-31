"""Generate metadata after packaging for the Cloud update check."""
import hashlib
import json
from pathlib import Path
import sys


def build(version, directory):
    props = dict(line.strip().split("=", 1) for line in version.read_text().splitlines() if "=" in line)
    names = [f"MangaCloud-Android-{abi}.apk" for abi in ("arm64-v8a", "armeabi-v7a", "x86", "x86_64", "universal")]
    names.extend(f"MangaCloud-Windows-{arch}.zip" for arch in ("x64", "x86"))
    names.extend(f"MangaCloud-Linux-{arch}.tar.gz" for arch in ("x64", "arm64", "armhf"))
    assets = {}
    for name in names:
        path = directory / name
        size = path.stat().st_size
        if not 0 < size <= 240 << 20:
            raise ValueError(f"Unexpected package size for {name}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        assets[name] = {"size": size, "sha256": digest}
    return {"versionCode": int(props["versionCode"]), "versionName": props["versionName"], "assets": assets}


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
