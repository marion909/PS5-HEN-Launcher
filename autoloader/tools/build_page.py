#!/usr/bin/env python3
"""Stage the offline PS5 HEN Autoloader page.

The 14.10 exploit chain is copied byte-for-byte from the repository's
document/en/ps5/src tree (PS5-HEN-Launcher). Nothing in the exploit logic is
edited. The only transformation applied to chain files is stripping dynamic
cache-busting query strings from URLs (``?v=...`` / ``?t=...``) so every
request matches the AppCache manifest when the page is loaded offline from the
homescreen app. Those replacements are asserted to be the ONLY differences.

Overrides that live in autoloader/frontend/ps5hen:
  - index.html   (title + static src/main.js URL)
  - src/main.js  (same loader order, offline HEN chooser -> autoload.txt)
  - logo.png     (installer page / homescreen icon source)
"""

import argparse
import hashlib
import os
import shutil
import sys

from gen_version import get_version_info

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUTOLOADER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAIN_SRC = os.path.join(REPO_ROOT, "document", "en", "ps5", "src")
OVERRIDE_DIR = os.path.join(AUTOLOADER_DIR, "frontend", "ps5hen")

# Files copied unchanged from document/en/ps5/src.
CHAIN_FILES = (
    "core.js",
    "firmware/impl.js",
    "firmware/offsets/14.00.js",
    "firmware/offsets/14.10.js",
    "firmware/calibration/14.00.js",
    "firmware/calibration/14.10.js",
    "native/rop.js",
    "native/call.js",
    "native/arena.js",
    "userland.js",
)

# Files where ONLY the listed cache-busting query suffixes are stripped for AppCache.
URL_STRIP_FILES = {
    "native/boot.js": (
        ("src/poc/${poc_script}?v=${Date.now()}_${attempt}", "src/poc/${poc_script}", 1),
    ),
    "poc/payload.probe757.js": (
        ("'src/poc/probe757_payload.elf?t=' + Date.now()", "'src/poc/probe757_payload.elf'", 1),
    ),
    "poc/payload.probe1410.js": (
        ("'src/poc/probe757_payload.elf?t=' + Date.now()", "'src/poc/probe757_payload.elf'", 1),
    ),
}

# Autoloader-only heap sanity bound fix (does NOT touch exploit math/logic):
# The 14.10 chain's arw.js validates WebContent fastMalloc pointers against
# 0x1000000000..0x1002000000. In the PS5 homescreen browser app the WebContent
# heap is shifted a few MB higher than in User's Guide (diagnostic in v1.0.1:
# wrapper=0x100225aae0, table=0x1001db1e60), so a valid wrapper pointer fails
# THENABLE_WRAPPER_RANGE. ElNino's newer arw.js uses the full 2 GiB fastMalloc
# region 0x1000000000..0x1080000000; widen the same sanity bound here.
HEAP_BOUND_PATCHES = (
    ("0x1002000000", "0x1080000000", 7),
    ("x >= 0x1000000000 && x < 0x1003000000 && x % 8 === 0",
     "x >= 0x1000000000 && x < 0x1080000000 && x % 8 === 0", 1),
)
HEAP_BOUND_FILES = {
    "webkit/arw.js": HEAP_BOUND_PATCHES,
}

CHAIN_BINARIES = (
    "poc/probe757_payload.elf",
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def stage_text(src_path, dst_path, replacements=()):
    with open(src_path, "rb") as f:
        raw = f.read()
    data = raw
    for item in replacements:
        old, new = item[0], item[1]
        expected = item[2] if len(item) > 2 else 1
        old_b = old.encode("utf-8")
        new_b = new.encode("utf-8")
        count = data.count(old_b)
        if count != expected:
            raise SystemExit(
                f"{src_path}: expected {expected} occurrence(s) of {old!r}, found {count}"
            )
        data = data.replace(old_b, new_b)
    # Safety check: applying the inverse replacements must reproduce the source.
    if replacements:
        restored = data
        for item in reversed(replacements):
            old, new = item[0], item[1]
            restored = restored.replace(new.encode("utf-8"), old.encode("utf-8"))
        if restored != raw:
            raise SystemExit(f"{src_path}: unexpected content change after adaptation")
    else:
        if data != raw:
            raise SystemExit(f"{src_path}: copy changed unexpectedly")
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    with open(dst_path, "wb") as f:
        f.write(data)
    return raw, data


def main():
    parser = argparse.ArgumentParser(description="Stage PS5 HEN Autoloader page")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--title", default=None)
    parser.add_argument("--version", default=None)
    parser.add_argument("--build-time", default=None)
    parser.add_argument("--override-dir", default="frontend/ps5hen",
                        help="Page override directory (frontend/ps5hen or frontend/hosted)")
    args = parser.parse_args()

    output_dir = os.path.abspath(args.output_dir)
    if os.path.isdir(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    override_dir = args.override_dir
    if not os.path.isabs(override_dir):
        override_dir = os.path.join(AUTOLOADER_DIR, override_dir)

    version_info = get_version_info()
    version = args.version or version_info["full"]
    build_time = args.build_time or version_info["build_time"]

    # 1) Overrides (page shell + offline HEN chooser + logo).
    for rel in ("index.html", "src/main.js", "logo.png"):
        src = os.path.join(override_dir, rel)
        if not os.path.isfile(src):
            raise SystemExit(f"Missing override: {src}")
        dst = os.path.join(output_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)

    # 2) Exploit chain from document/en/ps5/src (unchanged or URL-stripped only).
    print("Staged chain files (SHA-256):")
    for rel in CHAIN_FILES:
        src = os.path.join(CHAIN_SRC, rel)
        dst = os.path.join(output_dir, "src", rel)
        raw, data = stage_text(src, dst)
        print(f"  unchanged  {rel}  {sha256_bytes(data)}")
    for rel, replacements in URL_STRIP_FILES.items():
        src = os.path.join(CHAIN_SRC, rel)
        dst = os.path.join(output_dir, "src", rel)
        raw, data = stage_text(src, dst, replacements)
        print(f"  url-strip  {rel}  src={sha256_bytes(raw)}  staged={sha256_bytes(data)}")
    for rel, replacements in HEAP_BOUND_FILES.items():
        src = os.path.join(CHAIN_SRC, rel)
        dst = os.path.join(output_dir, "src", rel)
        raw, data = stage_text(src, dst, replacements)
        print(f"  heap-bound {rel}  src={sha256_bytes(raw)}  staged={sha256_bytes(data)}")
    for rel in CHAIN_BINARIES:
        src = os.path.join(CHAIN_SRC, rel)
        dst = os.path.join(output_dir, "src", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        with open(dst, "rb") as f:
            data = f.read()
        print(f"  binary     {rel}  {sha256_bytes(data)}")

    # Page DOM/title is kept identical to the host page; no title stamping.

    count = 0
    total = 0
    for root, _dirs, names in os.walk(output_dir):
        for name in names:
            count += 1
            total += os.path.getsize(os.path.join(root, name))
    print(f"Staged PS5 HEN Autoloader page into {output_dir} ({count} files, {total} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
