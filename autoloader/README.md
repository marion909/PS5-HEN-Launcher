# PS5 HEN Loader — Offline Autoloader (14.00 / 14.10)

The **PS5 HEN Loader** is a PS5 homescreen app that runs our 14.10 jailbreak
completely **offline**: no PC, no DNS server, no local host.

- Exploit chain, elfldr/socksrv and payloads are embedded in the installer or
  stored under `/data` and loaded through the PS5 AppCache.
- After the jailbreak, choose from the menu:
  - **nexHEN + ShadowMountPlus**
  - **AniketosHEN + ShadowMountPlus**
  - **kstuff + Payload Manager + ShadowMount** (no HEN; Payload Manager web UI
    afterwards at `http://<PS5-IP>:8084/`)
- Every chain loads **kstuff-ng-fastrace** first, waits **20 s**, loads the
  selected payload, waits **5 s**, then loads **ShadowMountPlus 1.17beta13b**.

## Payload chains

| Option | Order |
|---|---|
| **nexHEN v2.00** | kstuff → `!20000` → nexHEN-PS5.elf → `!5000` → shadowmountplus.elf |
| **AniketosHEN** | kstuff → `!20000` → aniketos-daemon.elf → `!10000` → aniketos-util.elf → `!5000` → shadowmountplus.elf |
| **No HEN** | kstuff → `!20000` → pldmgr_v0.6.7.elf → `!5000` → shadowmountplus.elf |

## Selection without filesystem writes

The installer writes three preconfigured autoloader ELFs:

| Card | ELF | Config |
|---|---|---|
| nexHEN | `/data/hen_autoloader/autoload_nexhen.elf` | `/data/ps5_autoloader_webkit/autoload.txt` |
| AniketosHEN | `/data/hen_autoloader/autoload_aniketos.elf` | `/data/ps5_autoloader_anikk/autoload.txt` |
| No HEN | `/data/hen_autoloader/autoload_pldmgr.elf` | `/data/ps5_autoloader_pldmg/autoload.txt` |

`autoload_aniketos.elf` (`anikk`) and `autoload_pldmgr.elf` (`pldmg`) are
copies of the embedded `ps5-unified-autoloader` ELF with a same-length byte
patch of the entry-point ID `webkit` and an adjusted generic fallback path
(`<tag>/autoload.txt`). Each card therefore deterministically loads its own
config.

## GitHub Pages hosting

The static hosted page lives in `docs/jb/` and is served at
`https://marion909.github.io/PS5-HEN-Launcher/jb/index.html`. Build it with
`make -C autoloader docs` (`frontend/hosted/src/main.js` = same 14.10 chain,
no-op beacons, and after success a redirect to the local socksrv loading
`artifacts/autoloader/ps5-hen-loader.elf` from `raw.githubusercontent.com`).

Standard route: set the PS5 Primary DNS to **`45.56.67.85`** (Secondary empty),
open **User's Guide**, enter the URL above in the page's URL field and press
**Go** (no L2/R2 shortcut needed). `host.py` can still provide a local
DNS/HTTPS redirect to the same GitHub Pages URL (`--redirect-url ""` serves
local files instead).

## Installation

**Automatic:** Every jailbreak via `host.py` sends
`artifacts/autoloader/ps5-hen-loader.elf` after the payload chain. The installer
writes all files to `/data`, caches the app and installs **PS5 HEN Loader**
(`HENA00001`). Reboot the PS5 once afterwards and launch the app from the
homescreen.

**Manual:** send the installer ELF over TCP 9021:

```sh
python3 push_payload.py 192.168.0.31 ps5-hen-loader.elf 30
```

## Files under `/data`

```text
/data/hen_autoloader/autoload_nexhen.elf
/data/hen_autoloader/autoload_aniketos.elf
/data/hen_autoloader/autoload_pldmgr.elf
/data/hen_autoloader/kstuff-ng-fastrace.elf
/data/hen_autoloader/nexHEN-PS5.elf
/data/hen_autoloader/shadowmountplus.elf
/data/hen_autoloader/aniketos-daemon.elf
/data/hen_autoloader/aniketos-util.elf
/data/hen_autoloader/pldmgr_v0.6.7.elf
/data/ps5_autoloader_webkit/autoload.txt
/data/ps5_autoloader/autoload.txt
/data/ps5_autoloader_anikk/autoload.txt
/data/ps5_autoloader_pldmg/autoload.txt
/data/anikk/autoload.txt
/data/pldmg/autoload.txt
```

## Build

GitHub Actions (`.github/workflows/autoloader.yml`) builds the installer in
the PS5 payload SDK image on every push to `autoloader/**` (or relevant
`artifacts/`) and publishes it as release asset **`ps5-hen-loader.elf`**
(currently tag `hen-autoloader-v1.0.4`) and as artifact
`ps5-hen-loader-installer`.

Local build with Docker:

```sh
docker build -t ps5-hen-autoloader-sdk \
  -f autoloader/remote_loader/Dockerfile.sdk autoloader/remote_loader
docker run --rm -u "$(id -u):$(id -g)" -e BUILD_TYPE=stable \
  -v "$PWD":/src -w /src/autoloader \
  ps5-hen-autoloader-sdk make clean all
```

## 14.10 chain

Exploit files are staged from `document/en/ps5/src`
(`tools/build_page.py` verifies everything by assertion):

- unchanged: `core.js`, `firmware/**`, `native/{rop,call,arena}.js`,
  `userland.js`, `poc/probe757_payload.elf`
- only query strings stripped (AppCache): `native/boot.js`,
  `poc/payload.probe757.js`, `poc/payload.probe1410.js`
- only heap sanity bounds widened: `webkit/arw.js` (`0x1002000000` /
  `0x1003000000` → `0x1080000000`) — the WebContent heap in the homescreen
  browser app sits a few MB higher than in User's Guide; exploit logic is
  unchanged.

## Layout & credits

```text
autoloader/
  src/, include/          installer (writes blobs/configs, HTTP/AppCache/install)
  frontend/ps5hen/        offline page (index.html + main.js, option menu)
  tools/                  build_page.py, gen_embedded_blobs.py, gen_file_registry.py
  payloads/autoload.elf   ps5-unified-autoloader v0.1.9 + Payload Manager v0.6.7 (GPL-3.0)
  remote_loader/          installer helpers (GPL-3.0) + SDK Dockerfile
```

- Autoloader packaging is based on
  [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)
  and [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader).
- `ps5-unified-autoloader` v0.1.9 with Payload Manager v0.6.7 (GPL-3.0).
- License: GPL-3.0 (`autoloader/LICENSE`, `autoloader/remote_loader/LICENSE`).
