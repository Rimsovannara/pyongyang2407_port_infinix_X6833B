# Pyongyang 2407 Modernized Edition (Android 17) for Infinix Note 30 (`X6833B`)

A recovery-flashable, security-sanitized **Android 17** ROM for **Infinix Note 30 (`X6833B`, Helio G99 `MT6789`, Mali-G57 MC2, stock Android 12 VNDK 31 vendor, Linux `5.10.209`)** that modernizes authentic aesthetic & media assets from [`hackerhouse-opensource/pyongyang_2407`](https://github.com/hackerhouse-opensource/pyongyang_2407) (Release `1.3`) onto our live-verified `X6833B` Android 17 (`crDroid 13.1`) base.

## Why Modernized?
The original `pyongyang_2407` archive is a 2013 **Android 4.2.2 Jelly Bean (32-bit ARMv7 MT6582 / Linux 3.4 / pre-Treble)** image containing DPRK surveillance/watermarking software (`libmedianatsign.so`, untrusted root CAs, etc.) which cannot boot on modern 64-bit MT6789 / Linux 5.10 Treble hardware.

This pipeline extracts **only** safe, non-executable Pyongyang 2407 assets (boot animation scaled to `1080×2460`, all 27 official wallpapers + default wallpaper RRO, authentic system audio, and branding) onto a fully working `X6833B` Android 17 system with the **Helio G99 Champion 120 Hz** optimization stack, **zero root**, and **zero surveillance binaries**.

## Installation (OrangeFox / TWRP / PBRP / SHRP)
1. Flash `Pyongyang2407-Modernized-A17-X6833B-r<N>.zip`.
2. **Wipe → Format Data** (first install).
3. **Reboot → System**.

## Safety Guarantees
- Never touches `vendor`, `vendor_dlkm`, `odm_dlkm`, `boot`, `vendor_boot`, `proinfo`, or `nvram`.
- Automatically backs up `vbmeta` to `/sdcard/Download/` before disabling AVB flags.
- Does **not** include root or any DPRK surveillance/watermarking components.
