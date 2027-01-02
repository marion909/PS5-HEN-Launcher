# PS5 HEN Launcher (14.00 / 14.10)

Jailbreak and HEN tool for the PS5 on firmware **14.00 / 14.10**.
It jailbreaks the console through the **User's Guide**, loads the payload chain
and automatically installs the **PS5 HEN Loader** — a homescreen app that can
run the jailbreak afterwards completely offline.

## What we do

1. **Jailbreak via User's Guide (GitHub-hosted page):** The PS5 uses the public
   redirect DNS **`45.56.67.85`**. Opening User's Guide shows its redirect page;
   because 14.10 is not supported by that page's own exploit, enter our
   GitHub-hosted page URL in the URL field and press **Go**:
   `https://marion909.github.io/PS5-HEN-Launcher/jb/index.html`
   Our WebKit exploit chain gains kernel read/write and root, then starts
   **elfldr/socksrv** on TCP 9021.
2. **Install the PS5 HEN Loader:** After a successful exploit the page navigates
   to the local socksrv and loads the installer ELF directly from GitHub
   (`raw.githubusercontent.com/marion909/PS5-HEN-Launcher/main/artifacts/autoloader/ps5-hen-loader.elf`).
   The installer writes all payloads/configs to `/data`, caches the offline
   page and installs the homescreen app **PS5 HEN Loader** (`HENA00001`).
3. **Afterwards offline:** Reboot the PS5 once → open **PS5 HEN Loader** from
   the homescreen → press **Jailbreak** → choose the payload set. No PC, DNS
   server or internet is needed from here on.
4. **Payload chain:** Always **kstuff-ng-fastrace → wait 20 s → selected
   payload → wait 5 s → ShadowMountPlus 1.17beta13b**. The three selectable
   options are **nexHEN v2.00**, **AniketosHEN** and **kstuff + Payload Manager**
   (no HEN).

## Quick start (PS5 only)

1. **PS5 DNS:** Settings → Network → Set Up Internet Connection → your
   connection → **Advanced Settings** → **DNS Settings: Manual**
   - **Primary DNS:** `45.56.67.85`
   - **Secondary DNS:** leave empty
   Save and reconnect. (The connection test may fail — that is expected.)
2. Open **Settings → User's Guide, Health and Safety, and Other Information →
   User's Guide**. The redirect page opens. In the **Enter a URL** field type:
   ```
   https://marion909.github.io/PS5-HEN-Launcher/jb/index.html
   ```
   and press **Go** (no L2/R2 shortcut needed).
3. Our GitHub Pages page loads → press **Jailbreak**. Wait until it reports
   success; the page then installs/updates the **PS5 HEN Loader** from GitHub
   automatically.
4. **Reboot the PS5 once**, then start **PS5 HEN Loader** from the homescreen →
   **Jailbreak** → choose **nexHEN + ShadowMountPlus**,
   **AniketosHEN + ShadowMountPlus** or **kstuff + Payload Manager +
   ShadowMount** (no HEN).

## Options and payload order

| Option | Payload chain |
|---|---|
| **nexHEN v2.00** | kstuff-ng-fastrace → `!20000` → nexHEN-PS5.elf → `!5000` → shadowmountplus.elf |
| **AniketosHEN** | kstuff-ng-fastrace → `!20000` → aniketos-daemon.elf → `!10000` → aniketos-util.elf → `!5000` → shadowmountplus.elf |
| **No HEN: kstuff + Payload Manager** | kstuff-ng-fastrace → `!20000` → pldmgr_v0.6.7.elf → `!5000` → shadowmountplus.elf (Payload Manager web UI on port 8084) |

`!20000` = wait 20 seconds, `!5000` = wait 5 seconds.

## Requirements

- PS5 on **14.00** or **14.10** (tested on 14.10) with working internet access.
- Primary DNS set to `45.56.67.85` (blocks update hosts and redirects User's
  Guide to the redirect page).
- No PC required for the standard flow.

## Alternative: local host (`host.py`)

`host.py` can still be used as a self-hosted DNS + HTTPS redirect (no public
DNS or internet redirect needed):

```sh
sudo python3 host.py --ps5 192.168.0.31 --ip 192.168.0.17
```

It serves DNS for `manuals.playstation.net` and answers User's Guide with a
302 redirect to the same GitHub Pages URL (use `--redirect-url ""` to serve the
local page instead). Set the PS5 DNS to the host IP. After the exploit the page
still installs the **PS5 HEN Loader** from GitHub, so the PS5 needs internet
access to `raw.githubusercontent.com`.

## Important notes

- Do not load one HEN on top of another running HEN (never nexHEN on
  AniketosHEN or vice versa). On a conflict or failure, fully reboot the PS5.
- BlackBox & co. live as `.exfat` files under `/data/homebrew` and are mounted
  by ShadowMountPlus — do not load them as ELF via Payload Manager.

## Repository layout

```text
host.py                     optional local HTTPS/DNS host + redirect (fallback)
docs/jb/                    GitHub Pages hosted jailbreak page (14.10 chain)
document/en/ps5/            User's Guide page + 14.00/14.10 exploit chain
artifacts/kstuff/           kstuff-ng-fastrace v1.06 (14.xx)
artifacts/nexhen/           nexHEN v2.00
artifacts/aniketoshen-1400/ AniketosHEN daemon_1400.elf + util_1400.elf
artifacts/shadowmountplus/  ShadowMountPlus 1.17beta13b
artifacts/payloadmanager/   Payload Manager v0.6.7 (no-HEN option, web UI port 8084)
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
- `ps5-unified-autoloader` with Payload Manager (GPL-3.0), kstuff-ng, nexHEN,
  AniketosHEN, ShadowMountPlus and Payload Manager
  (itsPLK/ps5-payload-manager) — see their `README.md`/`SHA256SUMS` in
  `artifacts/`.
