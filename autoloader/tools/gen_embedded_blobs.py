#!/usr/bin/env python3
"""Generate embedded PS5 HEN Autoloader blobs + assembler .incbin file.

The installer ELF embeds:
  - two preconfigured unified-autoloader ELFs, so the page can select the HEN
    without any post-exploit filesystem writes:
      * autoload_nexhen.elf    -> searches /data/ps5_autoloader_webkit/autoload.txt
      * autoload_aniketos.elf  -> entry-point id patched "webkit" -> "anikk"
      * autoload_pldmgr.elf    -> entry-point id patched "webkit" -> "pldmg"
                                  (kstuff + Payload Manager + ShadowMount)
  - the payload chain (kstuff-ng-fastrace, nexHEN, ShadowMountPlus,
    AniketosHEN daemon + util, Payload Manager v0.6.7)
  - all autoload.txt configs, pre-written by the installer.

Payload binaries are raw-DEFLATE compressed (level 9) and stored through
`.incbin` in a tiny assembly file, so clang never has to parse a >100 MB C
source array. The installer inflates them with the vendored puff inflater.

Outputs (all relative to the autoloader directory):
  - include/embedded_blobs.h
  - include/embedded_blobs.c
  - build/embedded_blobs.S
  - build/blobs/blob_<i>.bin
"""

import os
import sys
import zlib

AUTOLOADER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(AUTOLOADER_DIR)

NEXHEN_CONFIG = """\
# PS5 HEN Autoloader - nexHEN + ShadowMountPlus
# kstuff-ng-fastrace -> 20 s -> nexHEN v2.00 -> 5 s -> ShadowMountPlus 1.17beta13b
/data/hen_autoloader/kstuff-ng-fastrace.elf
!20000
/data/hen_autoloader/nexHEN-PS5.elf
!5000
/data/hen_autoloader/shadowmountplus.elf
"""

ANIKETOS_CONFIG = """\
# PS5 HEN Autoloader - AniketosHEN + ShadowMountPlus
# kstuff-ng-fastrace -> 20 s -> AniketosHEN daemon -> 10 s -> util -> 5 s -> ShadowMountPlus 1.17beta13b
/data/hen_autoloader/kstuff-ng-fastrace.elf
!20000
/data/hen_autoloader/aniketos-daemon.elf
!10000
/data/hen_autoloader/aniketos-util.elf
!5000
/data/hen_autoloader/shadowmountplus.elf
"""

PLDMGR_CONFIG = """\
# PS5 HEN Autoloader - kstuff + Payload Manager + ShadowMountPlus (kein HEN)
# kstuff-ng-fastrace -> 20 s -> Payload Manager v0.6.7 -> 5 s -> ShadowMountPlus 1.17beta13b
/data/hen_autoloader/kstuff-ng-fastrace.elf
!20000
/data/hen_autoloader/pldmgr_v0.6.7.elf
!5000
/data/hen_autoloader/shadowmountplus.elf
"""

AUTOLOAD_SRC = "autoloader/payloads/autoload.elf"


def make_patched_autoload(raw, tag):
    """Patch a copy of the bundled unified-autoloader for a 5-char config tag.

    Both patches are same-length byte replacements in the already-built ELF:
      1) handle_browser_app sets g_entry_point_id = "webkit" (movabs "webkit\\0\\0")
         -> "<tag>\\0\\0\\0" so it searches ps5_autoloader_<tag>/autoload.txt.
      2) generic fallback string "ps5_autoloader/autoload.txt" -> "<tag>/autoload.txt"
         (null-padded) so it also finds /data/<tag>/autoload.txt without a
         running browser.
    """
    if len(tag) != 5 or not tag.isalnum():
        raise SystemExit(f"invalid autoloader tag: {tag!r}")
    tag_b = tag.encode("ascii")
    generic_old = b"ps5_autoloader/autoload.txt\x00"
    generic_new_name = tag_b + b"/autoload.txt\x00"
    generic_new = generic_new_name + b"\x00" * (len(generic_old) - len(generic_new_name))
    patches = (
        (b"webkit\x00\x00", tag_b + b"\x00" * 3),
        (generic_old, generic_new),
    )
    out = raw
    for old, new in patches:
        if len(old) != len(new):
            raise SystemExit("internal error: patch length mismatch")
        count = out.count(old)
        if count != 1:
            raise SystemExit(
                f"autoload.elf patch expected 1 occurrence of {old!r}, found {count}"
            )
        out = out.replace(old, new)
    if len(out) != len(raw):
        raise SystemExit("patched autoload ELF size changed")
    return out


def load_sources():
    """Return list of (dest_path, bytes, label)."""
    entries = []

    with open(os.path.join(REPO_ROOT, AUTOLOAD_SRC), "rb") as f:
        autoload_raw = f.read()
    if autoload_raw[:4] != b"\x7fELF":
        raise SystemExit("payloads/autoload.elf is not an ELF")
    entries.append((
        "/data/hen_autoloader/autoload_nexhen.elf",
        autoload_raw,
        AUTOLOAD_SRC,
    ))
    entries.append((
        "/data/hen_autoloader/autoload_aniketos.elf",
        make_patched_autoload(autoload_raw, "anikk"),
        AUTOLOAD_SRC + " (webkit->anikk patch)",
    ))
    entries.append((
        "/data/hen_autoloader/autoload_pldmgr.elf",
        make_patched_autoload(autoload_raw, "pldmg"),
        AUTOLOAD_SRC + " (webkit->pldmg patch)",
    ))

    payloads = (
        ("/data/hen_autoloader/kstuff-ng-fastrace.elf", "artifacts/kstuff/kstuff-ng-fastrace.elf"),
        ("/data/hen_autoloader/nexHEN-PS5.elf", "artifacts/nexhen/nexHEN-PS5.elf"),
        ("/data/hen_autoloader/shadowmountplus.elf", "artifacts/shadowmountplus/shadowmountplus.elf"),
        ("/data/hen_autoloader/aniketos-daemon.elf", "artifacts/aniketoshen-1400/daemon_1400.elf"),
        ("/data/hen_autoloader/aniketos-util.elf", "artifacts/aniketoshen-1400/util_1400.elf"),
        ("/data/hen_autoloader/pldmgr_v0.6.7.elf", "artifacts/payloadmanager/pldmgr_v0.6.7.elf"),
    )
    for dest, rel in payloads:
        src = os.path.join(REPO_ROOT, rel)
        if not os.path.isfile(src):
            raise SystemExit(f"Missing embedded blob source: {src}")
        with open(src, "rb") as f:
            raw = f.read()
        if len(raw) < 4 or raw[:4] != b"\x7fELF":
            raise SystemExit(f"Not an ELF file: {src}")
        entries.append((dest, raw, rel))

    configs = (
        ("/data/ps5_autoloader_webkit/autoload.txt", NEXHEN_CONFIG, "default nexHEN config"),
        ("/data/ps5_autoloader/autoload.txt", NEXHEN_CONFIG, "generic nexHEN config"),
        ("/data/ps5_autoloader_anikk/autoload.txt", ANIKETOS_CONFIG, "default AniketosHEN config"),
        ("/data/anikk/autoload.txt", ANIKETOS_CONFIG, "generic AniketosHEN config"),
        ("/data/ps5_autoloader_pldmg/autoload.txt", PLDMGR_CONFIG, "default Payload Manager config"),
        ("/data/pldmg/autoload.txt", PLDMGR_CONFIG, "generic Payload Manager config"),
    )
    for dest, text, label in configs:
        entries.append((dest, text.encode("utf-8"), label))

    return entries


def compress_raw(data):
    if len(data) < 64:
        return data, False
    co = zlib.compressobj(level=9, wbits=-15)
    packed = co.compress(data) + co.flush()
    if len(packed) >= len(data):
        return data, False
    return packed, True


def main():
    inc_dir = os.path.join(AUTOLOADER_DIR, "include")
    build_dir = os.path.join(AUTOLOADER_DIR, "build")
    blobs_dir = os.path.join(build_dir, "blobs")
    os.makedirs(inc_dir, exist_ok=True)
    os.makedirs(blobs_dir, exist_ok=True)

    entries = []  # (dest_path, orig_size, stored_size, compressed, blob_index)
    asm_lines = [".section .rodata"]

    for idx, (dest, raw, label) in enumerate(load_sources()):
        stored, compressed = compress_raw(raw)
        bin_path = os.path.join(blobs_dir, f"blob_{idx}.bin")
        with open(bin_path, "wb") as f:
            f.write(stored)
        rel_bin = os.path.relpath(bin_path, AUTOLOADER_DIR).replace(os.sep, "/")
        asm_lines += [
            f".global blob_{idx}_start",
            f".global blob_{idx}_end",
            f"blob_{idx}_start:",
            f'.incbin "{rel_bin}"',
            f"blob_{idx}_end:",
        ]
        entries.append((dest, len(raw), len(stored), compressed, idx))
        print(
            f"  [{idx}] {dest}: raw={len(raw)} stored={len(stored)} "
            f"compressed={int(compressed)} ({label})"
        )

    asm_path = os.path.join(build_dir, "embedded_blobs.S")
    with open(asm_path, "w", encoding="utf-8") as f:
        f.write("\n".join(asm_lines) + "\n")

    header_path = os.path.join(inc_dir, "embedded_blobs.h")
    with open(header_path, "w", encoding="utf-8") as f:
        f.write(
            "/* Auto-generated by tools/gen_embedded_blobs.py - do not edit. */\n"
            "#ifndef EMBEDDED_BLOBS_H\n"
            "#define EMBEDDED_BLOBS_H\n\n"
            "typedef struct {\n"
            "    const char *path;\n"
            "    const unsigned char *data;\n"
            "    unsigned int size;\n"
            "    unsigned int orig_size;\n"
            "    int compressed;\n"
            "} EmbeddedBlob;\n\n"
            "extern const EmbeddedBlob embedded_blobs[];\n"
            "extern const unsigned int embedded_blobs_count;\n\n"
            "#endif /* EMBEDDED_BLOBS_H */\n"
        )

    source_path = os.path.join(inc_dir, "embedded_blobs.c")
    with open(source_path, "w", encoding="utf-8") as f:
        f.write("/* Auto-generated by tools/gen_embedded_blobs.py - do not edit. */\n\n")
        f.write('#include "embedded_blobs.h"\n\n')
        for _dest, _orig, _stored, _compressed, i in entries:
            f.write(f"extern const unsigned char blob_{i}_start[];\n")
            f.write(f"extern const unsigned char blob_{i}_end[];\n")
        f.write("\nconst EmbeddedBlob embedded_blobs[] = {\n")
        for dest, orig, stored, compressed, i in entries:
            f.write(
                f'    {{ "{dest}", blob_{i}_start,\n'
                f'      {stored}U, {orig}U, '
                f'{1 if compressed else 0} }},\n'
            )
        f.write("};\n\n")
        f.write(
            "const unsigned int embedded_blobs_count =\n"
            "    sizeof(embedded_blobs) / sizeof(embedded_blobs[0]);\n"
        )

    total_orig = sum(e[1] for e in entries)
    total_stored = sum(e[2] for e in entries)
    print(
        f"Generated {source_path} ({len(entries)} blobs, raw {total_orig} bytes, "
        f"stored {total_stored} bytes)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
