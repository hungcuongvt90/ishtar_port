"""Build the opposite-slot Skyward package with a target-slot recovery image."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

import recovery_pack as rp
from recovery_layout import render, replace_stored
from update import digest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path(__file__).with_name("update-binary.skyward.in")
RECOVERY = ROOT / "skyward-src/recovery/skyward-v0.5.2-ishtar-coloros17-legacy-lz4fix.img"
LABEL_OLD = b"R8_RECOVERY_SKYWARD_V5"
LABEL_NEW = b"R8_RECOVERY_SKYWARD_V7"


def append_recovery(path: Path) -> tuple[int, int, str]:
    with zipfile.ZipFile(path, "a", allowZip64=True) as z:
        if "images/recovery_a.img" in z.namelist():
            raise ValueError("recovery image already present")
        info = zipfile.ZipInfo("images/recovery_a.img", (2026, 12, 28, 0, 0, 0))
        info.compress_type = zipfile.ZIP_STORED
        info.external_attr = 0o100644 << 16
        h = hashlib.sha256()
        length = RECOVERY.stat().st_size
        with RECOVERY.open("rb") as src, z.open(info, "w", force_zip64=True) as dst:
            offset = z.fp.tell()
            while block := src.read(4 << 20):
                h.update(block)
                dst.write(block)
        actual = z.getinfo(info.filename)
        if actual.file_size != length:
            raise ValueError("recovery image length changed while appending")
        return offset, length, h.hexdigest()


def build(source: Path, helper_path: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    helper = helper_path.read_bytes()
    if helper[:6] != b"\x7fELF\x02\x01" or helper[18:20] != b"\xb7\x00" or b"preflight" not in helper:
        raise ValueError("expected Android arm64 helper with preflight")
    if RECOVERY.stat().st_size != 104857600:
        raise ValueError("unexpected Skyward recovery size")
    with zipfile.ZipFile(source) as z:
        old = z.read(rp.MANIFEST)
        rows = rp.read_manifest(old)
        if len(rows) != 14 or "recovery_a" in rows:
            raise ValueError("expected V5 manifest with 13 images")
        count = z.getinfo("helper").file_size
        if len(helper) > count:
            raise ValueError("helper exceeds reservation")
        helper = helper.ljust(count, b"\0")
        title = old.splitlines()[0].removeprefix(b"title=")
        title = title.replace(LABEL_OLD, LABEL_NEW)
        if LABEL_OLD not in old:
            raise ValueError("source is not V5")
        rows["helper"] = (rows["helper"][0], rows["helper"][1], hashlib.sha256(helper).hexdigest())

    folder = output.parent
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / ("." + output.name + ".building")
    if tmp.exists() or tmp.is_symlink():
        raise FileExistsError(tmp)
    if os.uname().sysname == "Darwin":
        subprocess.run(["cp", "-c", str(source.resolve()), str(tmp.resolve())], check=True)
    else:
        shutil.copyfile(source, tmp)
    try:
        recovery_offset, recovery_size, recovery_hash = append_recovery(tmp)
        rows["recovery_a"] = (recovery_offset, recovery_size, recovery_hash)
        manifest_lines = [b"title=" + title]
        for name, (offset, size, sha) in rows.items():
            if name == "helper":
                member = "helper"
            else:
                member = "images/" + name + ".img"
            with zipfile.ZipFile(tmp) as z:
                if member not in z.namelist():
                    raise ValueError("missing member " + member)
            manifest_lines.append(f"{name}={offset},{size},{sha}".encode("ascii"))
        manifest = b"\n".join(manifest_lines) + b"\n"
        if len(manifest) > 4096:
            raise ValueError("manifest exceeds fixed reservation")
        manifest = manifest.ljust(4096, b" ")
        script = render(manifest, None, tmp.stat().st_size) if False else None
        # render() obtains the helper row from the manifest and accepts the
        # actual manifest offset. It needs the offset from this private copy.
        with zipfile.ZipFile(tmp) as z:
            moff = rp.data_offset(z, z.getinfo(rp.MANIFEST))
        script = render(manifest, moff, tmp.stat().st_size)
        replace_stored(tmp, {
            "helper": helper,
            rp.MANIFEST: manifest,
            rp.INSTALLER: script,
        })
        rp.audit(tmp, verify_hashes=True, require_full_physical=True)
        with zipfile.ZipFile(tmp) as z:
            if z.read("helper") != helper or z.read(rp.MANIFEST) != manifest or z.read(rp.INSTALLER) != script:
                raise IOError("install components failed readback")
            if z.read("images/recovery_a.img") != RECOVERY.read_bytes():
                raise IOError("recovery image failed readback")
        pin = digest(tmp)
        tmp.replace(output)
        output.with_suffix(".zip.sha256").write_text(pin + "  " + output.name + "\n")
        print("Global V7", output, output.stat().st_size, pin, flush=True)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("helper", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    build(args.source, args.helper, args.output)
