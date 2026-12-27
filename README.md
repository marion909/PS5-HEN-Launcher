# PS5 HEN Launcher (14.00 / 14.10)

Local jailbreak and HEN tool for the PS5 on firmware **14.00 / 14.10**.
It jailbreaks the console through the **User's Guide**, loads the HEN payloads
and automatically installs the **PS5 HEN Loader** — a homescreen app that can
run the jailbreak afterwards **without a PC, DNS server or local host**.

## What we do

1. **Jailbreak via User's Guide:** `host.py` serves the exploit page through a
   local DNS/HTTPS setup. The WebKit exploit (Galberik base chain) gains kernel
   read/write and root, then starts **elfldr/socksrv** on TCP 9021.
2. **Load the payload chain:** The host sends over TCP 9021:
   **kstuff-ng-fastrace → wait 20 s → selected payload → wait 5 s →
   ShadowMountPlus 1.17beta13b**.
3. **Install the PS5 HEN Loader:** Directly after the payload chain, `host.py`
   automatically sends `artifacts/autoloader/ps5-hen-loader.elf`. The installer
   writes all payloads/configs to `/data`, caches the offline page via AppCache
   and installs the homescreen app **PS5 HEN Loader** (`HENA00001`).
4. **Afterwards without a host:** Reboot the PS5 once → open the
   **PS5 HEN Loader** homescreen app → press **Jailbreak** → choose the payload
   set. The app offers **nexHEN + ShadowMountPlus**,
   **AniketosHEN + ShadowMountPlus** and **kstuff + Payload Manager +
   ShadowMount (no HEN)** — all fully offline.

## Hosted on GitHub Pages (DNS + web redirect)

By default `host.py` no longer serves the exploit page itself: it keeps DNS
(fakedns) and a small HTTPS endpoint for `manuals.playstation.net` and answers
User's Guide with a **302 redirect** to the static page hosted on GitHub Pages:

```
https://marion909.github.io/PS5-HEN-Launcher/jb/index.html
```

The page runs the same 14.10 exploit chain. After success it navigates to the
local socksrv (`http://127.0.0.1:9021/?uri=...`) with the installer ELF from
`raw.githubusercontent.com/marion909/PS5-HEN-Launcher/main/artifacts/autoloader/ps5-hen-loader.elf`
so **PS5 HEN Loader is always installed/updated** directly from GitHub. The PS5
needs internet access (fakedns forwards non-Sony domains to 8.8.8.8).

- To serve the page locally again (old behavior): `host.py --redirect-url ""`
- Rebuild the GitHub Pages files: `make -C autoloader docs` (output: `docs/jb/`)

## Options and payload order

| Option | Payload chain |
|---|---|
| **nexHEN v1.50** | kstuff-ng-fastrace → `!20000` → nexHEN-PS5.elf → `!5000` → shadowmountplus.elf |
| **AniketosHEN** | kstuff-ng-fastrace → `!20000` → aniketos-daemon.elf → `!10000` → aniketos-util.elf → `!5000` → shadowmountplus.elf |
| **No HEN: kstuff + Payload Manager** | kstuff-ng-fastrace → `!20000` → pldmgr_v0.6.6.elf → `!5000` → shadowmountplus.elf (Payload Manager web UI on port 8084) |

`!20000` = wait 20 seconds, `!5000` = wait 5 seconds.

## Requirements

- PS5 on **14.00** or **14.10** (tested on 14.10).
- Mac/PC on the same LAN with Python 3.
- Admin/sudo rights for port **53 (DNS)** and **443 (HTTPS)**.
- The PS5 uses the host as its DNS server.

## Quick start (with host)

1. Start the host:
   ```sh
   sudo python3 host.py --ps5 192.168.0.31 --ip 192.168.0.17
   ```
   (adjust the IPs; `--dns-port 53 --port 443` are the defaults.)
2. PS5: **Settings → Network → Set Up Internet Connection → DNS** set to the
   host IP.
3. PS5: open **Settings → User's Guide** (accept the certificate once if
   prompted) and press **Jailbreak**.
4. In the chooser select **nexHEN + ShadowMountPlus**,
   **kstuff + Payload Manager + ShadowMount** (no HEN) or
   **AniketosHEN + ShadowMountPlus**, then immediately go back to the Home
   screen with **Circle / PS → Home**.
5. Stay on the Home screen until the console is done. `host.py` loads the
   payload chain and then automatically installs the **PS5 HEN Loader**.
6. **Reboot the PS5 once**, then open **PS5 HEN Loader** from the homescreen →
   **Jailbreak** → choose the payload set. No PC/DNS is needed from now on.

Every further jailbreak via `host.py` automatically installs/updates the
**PS5 HEN Loader**.

## Important notes

- Do not load one HEN on top of another running HEN (never nexHEN on
  AniketosHEN or vice versa). On a conflict or failure, fully reboot the PS5.
- After choosing in the User's Guide, leave the guide promptly; `host.py`
  starts pushing only after the guide has been left.
- BlackBox & co. live as `.exfat` files under `/data/homebrew` and are mounted
  by ShadowMountPlus — do not load them as ELF via Payload Manager.

## Repository layout

```text
host.py                     local HTTPS/DNS host, payload push + autoloader install
document/en/ps5/            User's Guide page + 14.00/14.10 exploit chain
artifacts/kstuff/           kstuff-ng-fastrace.elf
artifacts/nexhen/           nexHEN v1.50
artifacts/aniketoshen-1400/ AniketosHEN daemon_1400.elf + util_1400.elf
artifacts/shadowmountplus/  ShadowMountPlus 1.17beta13b
artifacts/payloadmanager/   Payload Manager v0.6.6 (no-HEN option, web UI port 8084)
artifacts/autoloader/       ps5-hen-loader.elf (auto-installed after every jailbreak)
autoloader/                 source/build of the PS5 HEN Loader (offline autoloader)
scripts/                    fakedns.py + helper scripts
certs/                      self-signed certificate for manuals.playstation.net
.github/workflows/          GitHub Actions build for the PS5 HEN Loader
```

Details about the **PS5 HEN Loader** are in
[`autoloader/README.md`](autoloader/README.md).

## Credits and license

- WebKit/kernel chain, payloads and host: this repository (Galberik base chain
  by **Andrew-dll** and contributors; see `LICENSE`, MIT).
- Autoloader packaging: based on
  [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)
  and [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader)
  (GPL-3.0); see `autoloader/LICENSE` and `autoloader/remote_loader/LICENSE`.
- `ps5-unified-autoloader` with Payload Manager (GPL-3.0), the payload
  projects kstuff-ng, nexHEN, AniketosHEN, ShadowMountPlus and Payload Manager
  (itsPLK/ps5-payload-manager) — see their `README.md`/`SHA256SUMS` in
  `artifacts/`.
