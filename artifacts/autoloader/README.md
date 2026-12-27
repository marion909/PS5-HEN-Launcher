# PS5 HEN Loader installer (offline autoloader)

`ps5-hen-loader.elf` is the offline homescreen autoloader built from
[`autoloader/`](../../autoloader/README.md). `host.py` pushes it automatically
after the HEN chain has finished, so every jailbreak installs/updates the
**PS5 HEN Loader** app (`HENA00001`) on the PS5.

After one reboot the app runs the 14.10 exploit chain and the HEN payload
chain (kstuff → 20 s → nexHEN, AniketosHEN or Payload Manager → 5 s →
ShadowMountPlus) without a PC, DNS or local host.

- Version: 1.0.3 (GitHub release `hen-autoloader-v1.0.3`)
- SHA-256: see `SHA256SUMS`
- Built by `.github/workflows/autoloader.yml`
