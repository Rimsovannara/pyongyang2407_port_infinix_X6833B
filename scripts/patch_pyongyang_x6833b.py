#!/usr/bin/env python3
"""Pyongyang 2407 Modernized Edition (Android 17 / crDroid 13.1 base) -> Infinix Note 30 (X6833B) Patcher.

Operates directly on a mounted rw EXT4 Treble AOSP system root (/mnt/pyongyang_sys):
  1. Applies all proven Infinix Note 30 (X6833B) Android 17 hardware patches:
       - 64-bit & 32-bit libutils.so (epoll_pwait2 -> epoll_pwait for Linux 5.10.209)
       - libsurfaceflinger.so (HWC 2.3 getDisplayConnectionType)
       - Linux 5.10 BPF / apexd non-blocking init shims + init.x6833b_pyongyang2407.rc
       - VNDK 31 VINTF registration
       - Helio G99 Champion 120 Hz smoothness stack (Skia Vulkan, Kawase blur, EAS/GED/FPSGO)
  2. Installs security-sanitized authentic Pyongyang 2407 (1.3) experience assets:
       - Scaled 1080x2460 ZIP_STORED bootanimation.zip (/system/product/media/ & /system/media/)
       - All 27 official Pyongyang 2407 wallpapers (/system/product/media/wallpapers/pyongyang_2407/)
       - Authentic Pyongyang 2407 ringtones, notifications, alarms & UI sounds
       - Signed X6833BFrameworkResOverlay.apk with X6833B 12-bit IPS LCD backlight curve +
         authentic Pyongyang 2407 default wallpaper baked directly into drawable-nodpi / drawable-xxhdpi
       - Authentic Pyongyang 2407 system identity props while preserving Infinix-X6833B vendor props
  3. Preserves exact root:root permissions and u:object_r:system_file:s0 SELinux xattrs on every file.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patch_libutils_epoll import patch_libutils
from patch_surfaceflinger_hwc import patch_surfaceflinger

AUDIO_BUCKETS = ("ringtones", "notifications", "alarms", "ui")


def log(msg: str) -> None:
    print(f"[patch_pyongyang_x6833b] {msg}", flush=True)


def set_selinux_and_perms(path: Path, ctx: str = "u:object_r:system_file:s0", mode: int | None = None) -> None:
    if mode is None:
        mode = 0o755 if path.is_dir() else 0o644
    try:
        if hasattr(os, "chown") and os.geteuid() == 0:
            os.chown(path, 0, 0)
    except OSError:
        pass
    try:
        os.chmod(path, mode)
    except OSError:
        pass
    if hasattr(os, "setxattr"):
        try:
            os.setxattr(path, "security.selinux", ctx.encode("utf-8") + b"\x00", follow_symlinks=False)
        except OSError as exc:
            log(f"WARN: could not set security.selinux on {path}: {exc}")


def ensure_dir_labeled(path: Path, stop_at: Path) -> None:
    """Create directory hierarchy and label every newly created directory with system_file:s0."""
    missing: list[Path] = []
    cur = path
    while cur != stop_at and not cur.exists():
        missing.append(cur)
        cur = cur.parent
    for d in reversed(missing):
        d.mkdir(exist_ok=True)
        set_selinux_and_perms(d, "u:object_r:system_file:s0", 0o755)


def read_text_preserve_ctx(path: Path) -> tuple[str, bytes | None]:
    ctx = None
    if hasattr(os, "getxattr") and path.exists():
        try:
            ctx = os.getxattr(path, "security.selinux", follow_symlinks=False)
        except OSError:
            pass
    return path.read_text(encoding="utf-8", errors="replace"), ctx


def write_text_preserve_ctx(path: Path, text: str, ctx: bytes | None) -> None:
    path.write_text(text, encoding="utf-8")
    if ctx is not None and hasattr(os, "setxattr"):
        try:
            os.setxattr(path, "security.selinux", ctx, follow_symlinks=False)
        except OSError:
            pass


def set_props(prop_path: Path, updates: dict[str, str]) -> int:
    if not prop_path.exists():
        return 0
    raw, ctx = read_text_preserve_ctx(prop_path)
    lines = raw.splitlines()
    seen = set()
    out = []
    for line in lines:
        m = re.match(r"^\s*([^#=\s]+)\s*=", line)
        if m and m.group(1) in updates:
            k = m.group(1)
            out.append(f"{k}={updates[k]}")
            seen.add(k)
        else:
            out.append(line)
    missing = [f"{k}={v}" for k, v in updates.items() if k not in seen]
    if missing:
        out.append("")
        out.append("# Added by Pyongyang 2407 Modernized Edition (X6833B) patcher")
        out.extend(missing)
    write_text_preserve_ctx(prop_path, "\n".join(out) + "\n", ctx)
    return len(updates)


def install_pyongyang_media(sys_root: Path, assets_dir: Path, stats: dict) -> dict[str, str]:
    """Install Pyongyang 2407 bootanimation, wallpapers, and audio with proper SELinux labels."""
    audio_defaults: dict[str, str] = {}
    installed_bootanims: list[str] = []

    # 1. Install 1080x1920 ZIP_STORED bootanimation.zip and remove any competing bootanimation-dark.zip
    #    (crDroid 13.1 ships /system/product/media/bootanimation-dark.zip which would override
    #    bootanimation.zip in dark theme if left behind!)
    removed_dark_bootanims: list[str] = []
    for dark_ba in (
        sys_root / "system" / "product" / "media" / "bootanimation-dark.zip",
        sys_root / "system" / "media" / "bootanimation-dark.zip",
    ):
        if dark_ba.exists() or dark_ba.is_symlink():
            dark_ba.unlink()
            removed_dark_bootanims.append(dark_ba.relative_to(sys_root).as_posix())
    stats["removed_competing_bootanimations"] = removed_dark_bootanims

    bootanim_src = assets_dir / "bootanimation.zip"
    if bootanim_src.is_file():
        targets = [sys_root / "system" / "product" / "media" / "bootanimation.zip"]
        sys_media_ba = sys_root / "system" / "media" / "bootanimation.zip"
        if sys_media_ba.exists() or (sys_root / "system" / "media").is_dir():
            targets.append(sys_media_ba)
        for dst in targets:
            ensure_dir_labeled(dst.parent, sys_root)
            shutil.copy2(bootanim_src, dst)
            set_selinux_and_perms(dst, "u:object_r:system_file:s0", 0o644)
            installed_bootanims.append(dst.relative_to(sys_root).as_posix())
    stats["pyongyang_bootanimations"] = installed_bootanims

    # 2. Install all official Pyongyang 2407 wallpapers
    wp_src_dir = assets_dir / "wallpapers"
    wp_installed = 0
    if wp_src_dir.is_dir():
        wp_dst_dir = sys_root / "system" / "product" / "media" / "wallpapers" / "pyongyang_2407"
        ensure_dir_labeled(wp_dst_dir, sys_root)
        for p in sorted(wp_src_dir.iterdir()):
            if p.is_file():
                dst = wp_dst_dir / p.name
                shutil.copy2(p, dst)
                set_selinux_and_perms(dst, "u:object_r:system_file:s0", 0o644)
                wp_installed += 1
    stats["pyongyang_wallpapers_installed"] = wp_installed

    # 3. Install authentic Pyongyang 2407 audio (ringtones / notifications / alarms / ui)
    audio_counts: dict[str, int] = {}
    audio_src_root = assets_dir / "audio"
    for bucket in AUDIO_BUCKETS:
        bsrc = audio_src_root / bucket
        copied: list[str] = []
        if bsrc.is_dir():
            bdst = sys_root / "system" / "product" / "media" / "audio" / bucket
            ensure_dir_labeled(bdst, sys_root)
            for p in sorted(bsrc.iterdir()):
                if p.is_file():
                    dst = bdst / p.name
                    shutil.copy2(p, dst)
                    set_selinux_and_perms(dst, "u:object_r:system_file:s0", 0o644)
                    copied.append(p.name)
        audio_counts[bucket] = len(copied)
        if copied:
            if bucket == "ringtones":
                audio_defaults["ro.config.ringtone"] = copied[0]
            elif bucket == "notifications":
                audio_defaults["ro.config.notification_sound"] = copied[0]
            elif bucket == "alarms":
                audio_defaults["ro.config.alarm_alert"] = copied[0]
    stats["pyongyang_audio_installed"] = audio_counts
    stats["pyongyang_audio_defaults"] = audio_defaults

    assets_report = assets_dir / "pyongyang_assets_report.json"
    if assets_report.is_file():
        stats["pyongyang_assets_audit"] = json.loads(assets_report.read_text(encoding="utf-8"))

    log(
        f"Installed Pyongyang 2407 media: bootanims={installed_bootanims}, "
        f"wallpapers={wp_installed}, audio={audio_counts}"
    )
    return audio_defaults


def patch_props(
    sys_root: Path,
    stats: dict,
    *,
    performance_build: bool = True,
    audio_defaults: dict[str, str] | None = None,
) -> None:
    sys_prop = sys_root / "system" / "build.prop"
    prod_prop = sys_root / "system" / "product" / "etc" / "build.prop"
    sext_prop = sys_root / "system" / "system_ext" / "etc" / "build.prop"

    updates = {
        # Pyongyang 2407 Modernized Edition identity (vendor Infinix-X6833B props stay untouched!)
        "ro.build.display.id": "PYONGYANG_2407-X6833B-A17",
        "ro.product.system.model": "PYONGYANG 2407",
        "ro.product.product.model": "PYONGYANG 2407",
        "ro.product.system_ext.model": "PYONGYANG 2407",
        "ro.product.marketname": "PYONGYANG 2407 (X6833B)",
        "ro.crdroid.display.version": "Pyongyang-2407-A17",
        "ro.pyongyang2407.edition": "X6833B-Modernized-A17",
        "ro.pyongyang2407.source": "hackerhouse-opensource/pyongyang_2407@1.3",
        "ro.pyongyang2407.sanitized": "true",
        # X6833B core hardware & ADB
        "ro.sf.lcd_density": "460",
        "ro.adb.secure": "0",
        "ro.debuggable": "0" if performance_build else "1",
        "persist.sys.usb.config": "mtp,adb",
        "ro.control_privapp_permissions": "log",
        "ro.vndk.version": "31",
        "ro.product.vndk.version": "31",
        "ro.vendor.transsion.backlight_hal.optimization": "1",
        # Mali-G57 MC2 native Skia Vulkan HWUI + SkiaGL RenderEngine with single-pass Kawase blur
        "ro.hwui.use_vulkan": "true",
        "debug.hwui.renderer": "skiavk",
        "debug.renderengine.backend": "skiagl",
        "debug.renderengine.blur_algorithm": "kawase",
        # Champion Helio G99 120Hz SurfaceFlinger pacing + 2ms HWC min duration
        "vendor.debug.sf.hwc.min.duration": "2000000",
        "debug.sf.high_fps.hwc.min.duration": "2000000",
        "debug.sf.hwc.min.duration": "2000000",
        "debug.sf.late.app.duration": "11100000",
        "debug.sf.late.sf.duration": "13800000",
        "debug.sf.early.app.duration": "11100000",
        "debug.sf.early.sf.duration": "15600000",
        "debug.sf.earlyGl.app.duration": "11100000",
        "debug.sf.earlyGl.sf.duration": "16600000",
        "debug.sf.high_fps.early.app.duration": "11100000",
        "debug.sf.high_fps.early.sf.duration": "15600000",
        "debug.sf.high_fps.earlyGl.app.duration": "11100000",
        "debug.sf.high_fps.earlyGl.sf.duration": "16600000",
        "debug.sf.high_fps.late.app.duration": "11100000",
        "debug.sf.high_fps.late.sf.duration": "13800000",
        "debug.sf.default_idle_timer_ms": "1100",
        "debug.sf.set_idle_timer_ms": "1100",
        "debug.sf.enable_gl_backpressure": "0",
        "debug.hwui.initialize_gl_always": "1",
        "ro.surface_flinger.max_frame_buffer_acquired_buffers": "4",
        "ro.surface_flinger.has_wide_color_display": "false",
        "ro.surface_flinger.enable_frame_rate_override": "false",
        "ro.surface_flinger.supports_background_blur": "1",
        "ro.surface_flinger.uclamp.min": "350",
        "ro.surface_flinger.set_touch_timer_ms": "1100",
        "ro.surface_flinger.game_default_frame_rate_override": "120",
        "vendor.debug.sf.cpupolicy": "0",
        # LMK PSI responsiveness
        "ro.lmk.psi_complete_stall_ms": "50",
        "ro.lmk.psi_partial_stall_ms": "70",
        "ro.lmk.thrashing_limit": "30",
        "ro.lmk.thrashing_limit_decay": "2",
        "ro.lmk.swap_free_low_percentage": "30",
        "ro.lmk.swap_compression_ratio": "3",
        # USAP pool + LITTLE-core dex2oat
        "dalvik.vm.usap_pool_enabled": "true",
        "dalvik.vm.usap_pool_size_max": "3",
        "dalvik.vm.usap_pool_size_min": "1",
        "dalvik.vm.usap_refill_threshold": "1",
        "persist.device_config.runtime_native.usap_pool_enabled": "true",
        "dalvik.vm.dex2oat-threads": "4",
        "dalvik.vm.background-dex2oat-threads": "2",
        "dalvik.vm.boot-dex2oat-threads": "4",
        "dalvik.vm.dex2oat-cpu-set": "0,1,2,3,4,5",
        "dalvik.vm.background-dex2oat-cpu-set": "0,1,2,3",
        "persist.dalvik.vm.dex2oat-threads": "4",
        "persist.vendor.mdlog.need_dump": "0",
        "persist.vendor.MB.wifisalog": "0",
        "persist.debug.perfetto.persistent_sysui_tracing_for_bugreport": "0",
        "persist.traced.enable": "0",
        "persist.debug.dalvik.vm.jdwp.enabled": "0",
    }
    if audio_defaults:
        updates.update(audio_defaults)

    patched_files = []
    if sys_prop.exists():
        set_props(sys_prop, updates)
        patched_files.append("system/build.prop")
    if prod_prop.exists():
        set_props(prod_prop, updates)
        patched_files.append("system/product/etc/build.prop")
    if sext_prop.exists():
        sext_updates = {
            "ro.product.system_ext.model": "PYONGYANG 2407",
            "ro.crdroid.display.version": "Pyongyang-2407-A17",
        }
        if audio_defaults:
            sext_updates.update(audio_defaults)
        set_props(sext_prop, sext_updates)
        patched_files.append("system/system_ext/etc/build.prop")
    stats["patched_build_props"] = patched_files
    stats["build_profile"] = "performance" if performance_build else "debug"
    log(f"Patched build.props: {patched_files}")


def patch_kernel510_init_shims(sys_root: Path, repo_dir: Path, stats: dict) -> None:
    rc_dirs = [
        sys_root / "system" / "etc" / "init",
        sys_root / "system" / "system_ext" / "etc" / "init",
    ]
    patched_rcs: list[str] = []
    for d in rc_dirs:
        if not d.exists():
            continue
        for rc in sorted(d.glob("*.rc")):
            if "bpf" not in rc.name.lower() and rc.name != "apexd.rc":
                continue
            txt, ctx = read_text_preserve_ctx(rc)
            orig = txt
            txt = re.sub(r"^\s*reboot_on_failure\b.*$", "    # [X6833B-5.10] disabled reboot_on_failure", txt, flags=re.M)
            if "bpf" in rc.name.lower():
                txt = re.sub(r"^\s*critical\b.*$", "    # [X6833B-5.10] disabled critical", txt, flags=re.M)
                txt = re.sub(
                    r"^(\s*)wait_for_prop\s+bpf\.progs_loaded\s+1\s*$",
                    r"\1# [X6833B-5.10] non-blocking fallback on Linux 5.10\n\1setprop bpf.progs_loaded 1",
                    txt,
                    flags=re.M,
                )
            if txt != orig:
                write_text_preserve_ctx(rc, txt, ctx)
                patched_rcs.append(rc.relative_to(sys_root).as_posix())

    init_dir = sys_root / "system" / "etc" / "init"
    rc_src = repo_dir / "patches" / "init.x6833b_pyongyang2407.rc"
    if rc_src.exists() and init_dir.exists():
        dst = init_dir / "init.x6833b_pyongyang2407.rc"
        shutil.copy2(rc_src, dst)
        set_selinux_and_perms(dst, "u:object_r:system_file:s0", 0o644)
        patched_rcs.append("system/etc/init/init.x6833b_pyongyang2407.rc(added)")

    log(f"Applied Linux 5.10 init shims: {patched_rcs}")
    stats["patched_init_rcs"] = patched_rcs


def patch_vintf_vndk31(sys_root: Path, stats: dict) -> None:
    for rel in ("system/system_ext/etc/vintf/manifest.xml", "system/etc/vintf/manifest.xml"):
        manifest = sys_root / rel
        if manifest.exists():
            txt, ctx = read_text_preserve_ctx(manifest)
            if "<version>31</version>" not in txt and "</manifest>" in txt:
                block = "    <vendor-ndk>\n        <version>31</version>\n    </vendor-ndk>\n</manifest>"
                write_text_preserve_ctx(manifest, txt.replace("</manifest>", block, 1), ctx)
                log(f"Added VNDK 31 to {rel}")
                stats["vintf_vndk31_added"] = rel
                return


def patch_libutils_for_kernel510(sys_root: Path, stats: dict) -> None:
    patched: list[str] = []
    lib64 = sys_root / "system" / "lib64" / "libutils.so"
    lib32 = sys_root / "system" / "lib" / "libutils.so"
    if not lib64.exists():
        raise FileNotFoundError(f"Expected 64-bit libutils.so not found: {lib64}")

    for rel, lib in (("system/lib64/libutils.so", lib64), ("system/lib/libutils.so", lib32)):
        if not lib.exists():
            continue
        ctx = None
        if hasattr(os, "getxattr"):
            try:
                ctx = os.getxattr(lib, "security.selinux", follow_symlinks=False)
            except OSError:
                pass
        if patch_libutils(lib):
            if ctx and hasattr(os, "setxattr"):
                try:
                    os.setxattr(lib, "security.selinux", ctx, follow_symlinks=False)
                except OSError:
                    pass
            patched.append(rel)
        elif b"epoll_pwait2" in lib.read_bytes():
            raise RuntimeError(f"{rel} references epoll_pwait2 but could not be patched!")
    stats["libutils_patched"] = patched
    log(f"Patched libutils.so for Linux 5.10: {patched}")


def patch_surfaceflinger_for_hwc23(sys_root: Path, stats: dict) -> None:
    candidates = [
        sys_root / "system" / "lib64" / "libsurfaceflinger.so",
        sys_root / "system" / "system_ext" / "lib64" / "libsurfaceflinger.so",
    ]
    sf_lib = next((p for p in candidates if p.exists()), None)
    if sf_lib is None:
        stats["surfaceflinger_patched"] = None
        return
    ctx = None
    if hasattr(os, "getxattr"):
        try:
            ctx = os.getxattr(sf_lib, "security.selinux", follow_symlinks=False)
        except OSError:
            pass
    if patch_surfaceflinger(sf_lib):
        if ctx and hasattr(os, "setxattr"):
            try:
                os.setxattr(sf_lib, "security.selinux", ctx, follow_symlinks=False)
            except OSError:
                pass
        rel = sf_lib.relative_to(sys_root).as_posix()
        log(f"Patched {rel} for HWC 2.3 getDisplayConnectionType")
        stats["surfaceflinger_patched"] = rel
    else:
        stats["surfaceflinger_patched"] = "not_needed"


def install_x6833b_pyongyang_overlay(
    sys_root: Path,
    repo_dir: Path,
    assets_dir: Path | None,
    build_tools_dir: Path | None,
    stats: dict,
) -> None:
    framework_res = sys_root / "system" / "framework" / "framework-res.apk"
    if not framework_res.exists():
        raise FileNotFoundError(f"framework-res.apk not found: {framework_res}")
    out_dir = sys_root / "system" / "product" / "overlay"
    ensure_dir_labeled(out_dir, sys_root)

    with tempfile.TemporaryDirectory(prefix="pyongyang_rro_") as tmp:
        staged_overlays = Path(tmp) / "overlays"
        shutil.copytree(repo_dir / "overlays", staged_overlays)
        res_dir = staged_overlays / "X6833BFrameworkResOverlay" / "res"

        # Bake authentic Pyongyang 2407 default wallpaper right into framework-res static RRO!
        default_wp = (assets_dir / "default_wallpaper.jpg") if assets_dir else None
        baked_default_wp = False
        if default_wp and default_wp.is_file():
            d = res_dir / "drawable-nodpi"
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(default_wp, d / "default_wallpaper.jpg")
            baked_default_wp = True
            log("Staged authentic Pyongyang 2407 default_wallpaper.jpg into drawable-nodpi RRO overlay")

        cmd = [
            sys.executable,
            str(repo_dir / "scripts" / "build_overlays.py"),
            "--overlays-dir", str(staged_overlays),
            "--framework-res", str(framework_res),
            "--out-dir", str(out_dir),
        ]
        if build_tools_dir:
            cmd.extend(["--tools-dir", str(build_tools_dir)])
        subprocess.run(cmd, check=True)

    apk = out_dir / "X6833BFrameworkResOverlay.apk"
    if not apk.exists():
        raise RuntimeError(f"Expected overlay missing: {apk}")
    set_selinux_and_perms(apk, "u:object_r:system_file:s0", 0o644)
    stats["x6833b_overlays"] = [apk.name]
    stats["pyongyang_default_wallpaper_baked"] = baked_default_wp
    log(f"Installed signed RRO overlay: {apk.name} (default_wallpaper_baked={baked_default_wp})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sys-root", required=True, type=Path)
    ap.add_argument("--repo-dir", required=True, type=Path)
    ap.add_argument("--assets-dir", required=True, type=Path)
    ap.add_argument("--build-tools-dir", type=Path, default=None)
    ap.add_argument("--rom-name", default="Pyongyang 2407 Modernized Edition (Android 17)")
    ap.add_argument("--report-out", type=Path, required=True)
    ap.add_argument("--performance-build", action="store_true")
    args = ap.parse_args()

    stats: dict = {"rom_name": args.rom_name, "target_device": "Infinix-X6833B"}
    audio_defaults = install_pyongyang_media(args.sys_root, args.assets_dir, stats)
    patch_props(args.sys_root, stats, performance_build=args.performance_build, audio_defaults=audio_defaults)
    patch_kernel510_init_shims(args.sys_root, args.repo_dir, stats)
    patch_vintf_vndk31(args.sys_root, stats)
    patch_libutils_for_kernel510(args.sys_root, stats)
    patch_surfaceflinger_for_hwc23(args.sys_root, stats)
    install_x6833b_pyongyang_overlay(args.sys_root, args.repo_dir, args.assets_dir, args.build_tools_dir, stats)

    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    log(f"Wrote report -> {args.report_out}")


if __name__ == "__main__":
    main()
