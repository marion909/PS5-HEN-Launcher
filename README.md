<p align="center">
  <img src="assets/banner.png" alt="PS5 HEN Launcher" width="100%">
</p>

# PS5 HEN Launcher — 14.00 / 14.10

<p align="center">
  <img src="https://img.shields.io/badge/platform-PS5-003791?style=for-the-badge&logo=playstation&logoColor=white" alt="platform">
  <img src="https://img.shields.io/badge/firmware-14.00%20%7C%2014.10-2ea44f?style=for-the-badge" alt="firmware">
  <img src="https://img.shields.io/badge/launcher-Jailbreak%20%2B%20HEN%20chooser-8957e5?style=for-the-badge" alt="launcher">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green?style=for-the-badge" alt="license"></a>
</p>

Our PS5 jailbreak host for **firmware 14.00 and 14.10**: a local web launcher in
the User's Guide with a big **Jailbreak** button, a built-in HEN chooser
(**nexHEN + ShadowMountPlus** and **AniketosHEN + ShadowMountPlus** selectable) and automatic payload delivery after you leave the guide.

> **Use only on hardware you own and are authorised to test.**
> The unlock is temporary per boot. Back up your user data before testing
> experimental jailbreak software.

## What it does

- **WebKit userland chain:** `CSSFontFace` lifetime UAF → arbitrary userland
  read → native ROP/syscalls (Galberik base chain).
- **Kernel read/write + root:** stale-GPU-PTE kernel read/write, root/cred
  patch and a physical GPU-vmid write for the protected Debug Settings flag.
- **Unsigned code execution:** `jitshm` JIT pages and an ELF64 loader that boots
  stock `elfldr-v0.28` / `socksrv` and leaves **TCP 9021** open.
- **Launcher UI:** starts on a **Jailbreak** screen; the exploit only runs when
  you press the button. After success it switches to the HEN chooser.
- **HEN chooser:** both options load **kstuff-ng-fastrace v1.0** first, wait
  **20 s**, load the selected HEN (**nexHEN v1.50** or **AniketosHEN**
  daemon + util), wait **5 s**, then load **ShadowMountPlus 1.17beta13b** over
  TCP 9021.
- **Automatic payload push:** after clicking nexHEN + ShadowMountPlus, back out
  to the Home screen; the host detects that User's Guide was left and pushes the
  whole chain (kstuff → 20 s → nexHEN → 5 s → ShadowMountPlus) by itself.
- **Reliability fixes:** 64-target fd reclaim for 14.10, 14.00 dynamic `fdShift`,
  tail fallbacks, fast tail-miss abort, cold-start heap marker rescue
  (`STAGE_HEAP`), HEN startup-race fix, and conflict guards between HENs.

## PS5 HEN Loader — offline homescreen app (`autoloader/`)

The same 14.10 exploit chain and HEN payloads are also packaged as an offline
homescreen app (**PS5 HEN Loader**, title ID `HENA00001`, port `18184`) that
needs no PC, DNS or local host after installation. The exploit files are staged
directly from `document/en/ps5/src` (unchanged apart from stripped `?v=`/`?t=`
AppCache query strings), and both **nexHEN + ShadowMountPlus** and
**AniketosHEN + ShadowMountPlus** can be selected in the app's HEN menu. Full
German documentation: [autoloader/README.md](autoloader/README.md). GitHub
Actions (`.github/workflows/autoloader.yml`) builds the installer ELF and
publishes it as release asset `ps5-hen-loader.elf`.

## Requirements

- PS5 on **14.00** or **14.10**.
- Computer on the same LAN with Python 3 (macOS, Linux or Windows).
- `sudo`/elevation on macOS/Linux to bind **UDP 53** and **TCP 443** locally.
- The PS5 must use the host as its DNS server while loading the page.

## Quick start (local host)

```sh
git clone https://github.com/marion909/PS5-HEN-Launcher.git
cd PS5-HEN-Launcher
sudo python3 host.py --ps5 <PS5_IP>
```

Replace `<PS5_IP>` with your console's LAN IP (e.g. `192.168.0.31`).
`--ps5` is used as the HEN push target; without it, `host.py` pushes to the IP
of the PS5 that opened the page.

`host.py` starts everything needed:

- **FakeDNS** on UDP 53 (`manuals.playstation.net` → host LAN IP)
- **HTTPS host** on TCP 443 with the exploit page
- HEN push/status endpoints (`/hen/status`, `POST /beacon/HEN_ARM`,
  `POST /beacon/HEN_HERE`, `POST /beacon/HEN_LOAD`)

No separate watcher script is needed; kstuff, nexHEN and ShadowMountPlus are in
`artifacts/` and the certificate is included in `certs/localhost.pem`.

Useful options:

```sh
python3 host.py --help
# --port 443  --dns-port 53  --ip <HOST_IP>  --ps5 <PS5_IP>  --no-dns
```

Environment equivalents: `PS5_HOST_PORT`, `PS5_DNS_PORT`, `PS5_IP`.
Use `--ip` if VPN/multiple adapters make `host.py` pick the wrong LAN IP, or
`--no-dns` if DNS is handled elsewhere. On Windows run `py host.py` without
elevation and allow Python through the firewall.

## Console setup

1. **Settings → Network → Set Up Internet Connection → Advanced Settings →
   DNS Settings**: primary DNS = `<HOST_IP>`, secondary = `0.0.0.0`.
2. Open **Settings → User's Guide**, accept the self-signed certificate once.
3. Press the big **Jailbreak** button in the middle of the page. The exploit
   does **not** start automatically; keep User's Guide open while it runs.
4. Wait for the **HEN chooser** (`Jailbreak erfolgreich`). Select either
   **nexHEN + ShadowMountPlus laden** or **AniketosHEN + ShadowMountPlus laden**.
5. **Immediately back out to the Home screen** with **Circle** or
   **PS → Home**. The page stops its heartbeat when the guide is closed/hidden;
   after ~2 seconds `host.py` automatically pushes **kstuff-ng-fastrace v1.0**,
   waits **20 s**, sends the selected HEN, waits **5 s**, and sends
   **ShadowMountPlus 1.17beta13b**.
6. Stay on the Home screen; the status reaches `live` and nexHEN's Toolbox is
   available under Settings → ★ nexHEN Toolbox.

### Retry and important rules

- The fd-table tail reclaim is probabilistic. On a miss (`Jailbreak
  fehlgeschlagen`, `leak=none` / `ready=0` / `hit=-1`), close User's Guide
  completely with **Circle**, wait briefly, and reopen it from Settings with
  **Cross** for a fresh WebContent process. **Never use `location.reload()`** —
  it reuses the stale heap.
- Do **not** stay in User's Guide after clicking nexHEN + ShadowMountPlus: the
  injection needs the Home screen. The host waits until the guide is left
  before pushing.
- `host.py` refuses to load nexHEN while AniketosHEN is still running
  (`9048`/`5055`). Reboot the PS5 for a clean HEN state.
- After a PS5 reboot/crash, wait until the Home screen is fully loaded before
  opening User's Guide.
- If the daemon logs `Toolbox online` never appears, `host.py` does not send
  util and reports `stalled`; reboot the PS5 and try again.
- **Konsole** (bottom-right button) toggles between the launcher UI and the
  beacon log on the PS5 page.

## HEN providers

| Provider | Status | Files |
|---|---|---|
| **nexHEN v1.50 + ShadowMountPlus** | Active | `artifacts/kstuff/kstuff-ng-fastrace.elf`, `artifacts/nexhen/nexHEN-PS5.elf`, `artifacts/shadowmountplus/shadowmountplus.elf` |
| **AniketosHEN + ShadowMountPlus** | Active, selectable | `artifacts/aniketoshen-1400/daemon_1400.elf`, `util_1400.elf` |

Checksums (SHA-256):

```text
20fcc7518c2d883bc7834f3707f68449fe4197d9f1f291d777c03ce25a9ffbc6  kstuff-ng-fastrace.elf
90696a2dbda2ba57f0bdc970d88da053cec2b0da5e3f30972ebf9c6ad87caf04  nexHEN-PS5.elf
ae28a25402ffa3d11edf0de835aab052d2514ac7b1a4b0a50c38ddb853b5986e  shadowmountplus.elf
```

`kstuff-ng-fastrace`, nexHEN and ShadowMountPlus are sent in order over TCP
9021 with `PS5_KSTUFF_SETTLE=20` and `PS5_NEXHEN_GAP=5` (both configurable).
`artifacts/kstuff/README.md`, `artifacts/nexhen/README.md` and
`artifacts/shadowmountplus/README.md` document upstream sources and GPL-3.0
notices. ShadowMountPlus keeps running and mounts folder/image apps (BlackBox,
Overdrive, …) from `/data/homebrew`.

## Public tester server (optional)

For remote testers behind NAT, `Tester/server.py` serves DNS, the HTTPS page
and HTTP HEN pulls. It injects `window.HEN_PROVIDERS` into the page so the same
HEN chooser pulls the selected ELFs through the console's socksrv on
`127.0.0.1:9021` instead of pushing from the host.

```sh
sudo python3 Tester/server.py --ip <PUBLIC_IP>
```

See [`Tester/README.md`](Tester/README.md) for ports, options, telemetry and
test steps.

## Exploit chain / reliability notes

- **14.00:** `payload.probe757.js` (default in `index.html`).
- **14.10:** `payload.probe1410.js`, selected automatically by `src/main.js`
  when `payload.probe757.js` is configured.
- Both probes use the calibrated firmware geometry in
  `src/firmware/calibration/` and offsets in `src/firmware/offsets/`.
- `src/webkit/arw.js` contains the WebKit chain, including the cold-start
  `STAGE_HEAP` marker-scan rescue for stage blocks that miss the ±128 index
  window.
- The launcher UI is created **after** the exploit stage has fully torn down;
  doing DOM work during the final exploit round disturbed SceShellUI injection.
- Ad-hoc probes (`payload.probe714` … `probe757`, `payload.probe1410`, etc.)
  remain in `src/poc/` for diagnostics.

## Troubleshooting

- **Page does not load / certificate prompt repeats.** Reopen User's Guide; a
  fresh console profile accepts the certificate again.
- **DNS does not resolve.** Check the `>> ...` fake DNS lines in the host
  terminal; the PS5 DNS must point only to `<HOST_IP>` (secondary `0.0.0.0`).
- **Port already in use.** `host.py` needs UDP 53 and TCP 443. Stop the other
  service or change ports with `--port` / `--dns-port` and forward them on the
  router (the console always targets 53/443).
- **Jailbreak button disabled after failure.** Close User's Guide (Circle),
  wait, reopen (Cross) — the button is one-shot per page load.
- **HEN status stays `waiting`.** The host is waiting until you leave User's
  Guide. Press Circle / PS → Home; the push starts automatically.
- **PS5 crashes when loading AniketosHEN.** You were still inside User's Guide
  during toolbox injection, or another HEN (nexHEN) was active, or the Home
  screen was not fully loaded after a reboot. Reboot, open User's Guide, run
  Jailbreak, click AniketosHEN laden and **leave the guide immediately**.
- **HEN status `stalled` / `failed`.** If `kstuff` closed its ELF-loader
  connection early, `host.py` aborts before AniketosHEN; reboot the PS5 and
  retry. Check the `[HEN]` lines in the host terminal and the status JSON:

  ```sh
  curl -sk https://<HOST_IP>/hen/status
  ```

  If AniketosHEN only partially started (`9048` open but `5055` closed),
  reboot the PS5 and load cleanly instead of pushing the daemon again.

- **Logs.** Host terminal shows `[LOG] beacon ...`, HTTP requests and `[HEN]`
  push/lifecycle messages. Public tester logs go to `Tester/logs/`.

## Repository layout

```text
host.py                          local HTTPS/FakeDNS host + HEN push/status backend
document/en/ps5/
  index.html                     User's Guide entry page (launcher UI styles, probe config)
  src/main.js                    Jailbreak start screen, bootstrap, HEN chooser + heartbeat arm
  src/webkit/arw.js              WebKit exploit chain (incl. cold-start heap rescue)
  src/poc/payload.probe757.js    14.00 probe
  src/poc/payload.probe1410.js   14.10 probe
  src/firmware/                  offsets + calibration for 13.60 / 14.00 / 14.10
artifacts/kstuff/                kstuff-ng-fastrace.elf + SHA256 + source/license note
artifacts/aniketoshen-1400/      rebuilt daemon_1400.elf, util_1400.elf, patch, BUILD_INFO
artifacts/nexhen/                nexHEN v1.50 ELF + SHA256 + license note
artifacts/shadowmountplus/       ShadowMountPlus 1.17beta13b ELF + SHA256
Tester/server.py                 public DNS/HTTPS/HTTP tester server (browser pull)
scripts/fakedns.py               fake DNS responder
scripts/auto_hen_1410.py         optional CLI watcher (not required with the launcher UI)
certs/localhost.pem              self-signed certificate for manuals.playstation.net
autoloader/                      PS5 HEN Loader (offline homescreen app using this 14.10 chain)
.github/workflows/autoloader.yml GitHub Actions build for autoloader/installer.elf
```

Deep-dive documents: [14.10-DEBUG-MENU.md](14.10-DEBUG-MENU.md),
[DEBUG_SETTINGS_14.00.md](DEBUG_SETTINGS_14.00.md),
[ANIKETOSHEN_14.00.md](ANIKETOSHEN_14.00.md),
[HEN_LOADER_14.00.md](HEN_LOADER_14.00.md),
[HOMEBREW_LOADER_14.00.md](HOMEBREW_LOADER_14.00.md),
[CODE_EXEC_ELF_14.00.md](CODE_EXEC_ELF_14.00.md),
[PROBE_RETRY_14.00.md](PROBE_RETRY_14.00.md),
[Tester/README.md](Tester/README.md), and [ROADMAP_14.00.md](ROADMAP_14.00.md).

## Credits

- **[Andrew-dll](https://github.com/Andrew-dll) (`@Andriushkajs`)** — original
  `galberik-userland` userland exploit.
- **[mja00](https://gist.github.com/mja00/f9c4c2d551e1d85cdaff38d8aad3a76e)** —
  public PS5 14.00 stale-GPU-PTE / PF_ROUTE writeup and stability suggestions.
- **[MotoSquid](https://github.com/MotoSquid/PS5-14.00-Debug-Menu)** — upstream
  14.00/14.10 Debug-Menu chain and Kraken distribution lineage.
- **[xS3Cx / AniketosHEN](https://github.com/xS3Cx/AniketosHEN)** — AlexZero and
  Andriushka.exe (`negus_fire`) for the HEN stack ported/rebuilt for 14.x.
- **[ItsJokerZz / nexHEN](https://github.com/ItsJokerZz/nexHEN)** — nexHEN
  payload (GPL-3.0; optional/disabled here).
- **[Fenix46 / kstuff-ng-14.23](https://github.com/Fenix46/kstuff-ng-14.23)** and
  **[EchoStretch / kstuff-ng](https://github.com/EchoStretch/kstuff-ng)** —
  kstuff-ng payload loaded before AniketosHEN (GPL-3.0).
- OnionHEN, etaHEN (LightningMods), GoldHEN (SiSTR0), kstuff-lite
  (EchoStretch/sleirsgoevy), NineS (buzzer-re), libhijacker (astrelsky) and
  the other upstream projects listed in `ANIKETOSHEN_14.00.md`.

## License

MIT — see [LICENSE](LICENSE). Third-party payloads retain their own licenses
(nexHEN: GPL-3.0-or-later; see `artifacts/nexhen/README.md`).
