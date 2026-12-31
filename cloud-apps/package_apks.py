"""Identify standalone Gradle APKs by their actual native libraries."""
from pathlib import Path
import shutil
import sys
import zipfile

ABIS = {"arm64-v8a", "armeabi-v7a", "x86", "x86_64"}


def package(source, dest):
    found = set()
    for path in source.rglob("*.apk"):
        with zipfile.ZipFile(path) as apk:
            files = set(apk.namelist())
        abis = {name.split("/")[1] for name in files if name.startswith("lib/") and name.endswith(".so")}
        if not abis <= ABIS or (len(abis) != 1 and abis != ABIS):
            raise ValueError(f"{path} has unexpected ABIs {abis}")
        for abi in abis:
            for lib in ("libcloud.so", "libgh.so"):
                if f"lib/{abi}/{lib}" not in files:
                    raise ValueError(f"{path} lacks {abi}/{lib}")
        name = "universal" if abis == ABIS else next(iter(abis))
        if name in found:
            raise ValueError(f"Duplicate APK for {name}")
        found.add(name)
        shutil.copyfile(path, dest / f"MangaCloud-Android-{name}.apk")
    if found != ABIS | {"universal"}:
        raise ValueError(f"Expected four ABI builds and one universal APK, got {found}")


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
