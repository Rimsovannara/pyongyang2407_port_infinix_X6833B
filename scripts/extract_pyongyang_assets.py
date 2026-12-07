#!/usr/bin/env python3
"""Security-audited asset extractor & 1080x2460 modernizer for Pyongyang 2407 (1.3).

Extracts ONLY safe, non-executable media and aesthetic assets from:
  - hackerhouse-opensource/pyongyang_2407 git repository (27 official wallpapers)
  - hackerhouse-opensource/pyongyang_2407 release 1.3 (pyongyang_2407.tgz -> system.tar)

Explicitly EXCLUDES and logs all incompatible or surveillance components:
  - 2013 ARMv7 MT6582 / Linux 3.4 binaries, shared libraries (.so), APKs, and preloader images
  - DPRK watermarking / signature / surveillance daemons (libmedianatsign.so, redflag, redstar, tracelogger)
  - Untrusted root certificates (dprk_ssl_CA_certs.xdb) and rooting tools (KingRoot, MobileUncle)
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path

AUDIO_EXTS = {".ogg", ".mp3", ".wav", ".m4a", ".flac"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_BUCKETS = ("ringtones", "notifications", "alarms", "ui")
SECURITY_DENY_PATTERNS = (
    "natsign",
    "redstar",
    "redflag",
    "tracelog",
    "kingroot",
    "mobileuncle",
    "dprk_ssl",
    "ca_certs",
    "superuser",
)

X6833B_W = 1080
X6833B_H = 2460


def log(msg: str) -> None:
    print(f"[extract_pyongyang] {msg}", flush=True)


def sanitize_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "asset"


def is_security_denied(path_str: str) -> bool:
    low = path_str.lower()
    if any(tok in low for tok in SECURITY_DENY_PATTERNS):
        return True
    ext = Path(low).suffix
    if ext in {".so", ".apk", ".odex", ".dex", ".bin", ".img", ".xdb", ".pem", ".crt", ".sh", ".ko"}:
        return True
    return False


def modernize_bootanimation_zip(
    src_zip_bytes: bytes,
    dst_zip: Path,
    target_w: int = X6833B_W,
    target_h: int = X6833B_H,
) -> dict:
    """Repack a legacy Pyongyang 2407 bootanimation.zip as ZIP_STORED scaled cleanly for X6833B."""
    with zipfile.ZipFile(io.BytesIO(src_zip_bytes), "r") as zin:
        names = zin.namelist()
        if "desc.txt" not in names:
            raise ValueError("bootanimation.zip missing desc.txt")
        desc_raw = zin.read("desc.txt").decode("utf-8", errors="replace").splitlines()
        desc_lines = [ln.strip() for ln in desc_raw if ln.strip()]
        if not desc_lines:
            raise ValueError("bootanimation.zip has empty desc.txt")

        parts = desc_lines[0].split()
        if len(parts) < 3:
            raise ValueError(f"Invalid desc.txt header: {desc_lines[0]!r}")
        orig_w, orig_h, fps = int(parts[0]), int(parts[1]), int(parts[2])
        if orig_w <= 0 or orig_h <= 0:
            raise ValueError(f"Invalid dimensions in desc.txt: {orig_w}x{orig_h}")

        # Scale proportionally to fill X6833B width without distortion (max height = target_h)
        scale = min(target_w / orig_w, target_h / orig_h)
        new_w = max(2, int(round(orig_w * scale)) & ~1)
        new_h = max(2, int(round(orig_h * scale)) & ~1)
        new_fps = max(15, min(60, fps))
        desc_lines[0] = f"{new_w} {new_h} {new_fps}"
        new_desc = ("\n".join(desc_lines) + "\n").encode("utf-8")

        frames = 0
        dst_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_STORED) as zout:
            zout.writestr("desc.txt", new_desc)
            for info in zin.infolist():
                if info.is_dir() or info.filename == "desc.txt":
                    continue
                if info.filename.startswith("/") or ".." in info.filename.split("/"):
                    continue
                ext = Path(info.filename).suffix.lower()
                if ext not in {".png", ".jpg", ".jpeg", ".txt"}:
                    continue
                zout.writestr(info.filename, zin.read(info.filename))
                if ext in {".png", ".jpg", ".jpeg"}:
                    frames += 1

        if frames == 0:
            raise ValueError("bootanimation.zip contained 0 valid image frames")

    return {
        "source": "pyongyang_2407_authentic",
        "orig_resolution": f"{orig_w}x{orig_h}@{fps}fps",
        "scaled_resolution": f"{new_w}x{new_h}@{new_fps}fps",
        "frames": frames,
        "bytes": dst_zip.stat().st_size,
    }


def synthesize_bootanimation_zip(
    wallpapers: list[Path],
    dst_zip: Path,
    target_w: int = X6833B_W,
    target_h: int = X6833B_H,
) -> dict:
    """Fallback: generate a clean 1080x2460 ZIP_STORED Pyongyang 2407 bootanimation from authentic wallpapers."""
    try:
        from PIL import Image, ImageDraw, ImageEnhance
    except ImportError as exc:
        raise RuntimeError("Pillow is required to synthesize fallback bootanimation.zip") from exc

    dst_zip.parent.mkdir(parents=True, exist_ok=True)
    hero = wallpapers[0] if wallpapers else None
    if hero and hero.is_file():
        base_img = Image.open(hero).convert("RGB")
        # Center-crop to 1080x2460 aspect ratio, then resize to 540x1230 (scaled 2x by desc.txt -> crisp & lightweight!)
        frame_w, frame_h = 540, 1230
        src_ratio = base_img.width / base_img.height
        dst_ratio = frame_w / frame_h
        if src_ratio > dst_ratio:
            crop_w = int(base_img.height * dst_ratio)
            left = (base_img.width - crop_w) // 2
            base_img = base_img.crop((left, 0, left + crop_w, base_img.height))
        else:
            crop_h = int(base_img.width / dst_ratio)
            top = (base_img.height - crop_h) // 2
            base_img = base_img.crop((0, top, base_img.width, top + crop_h))
        base_img = base_img.resize((frame_w, frame_h), Image.Resampling.LANCZOS)
    else:
        frame_w, frame_h = 540, 1230
        base_img = Image.new("RGB", (frame_w, frame_h), (14, 24, 48))

    desc = f"{target_w} {target_h} 30\np 1 0 part0\np 0 0 part1\n".encode("utf-8")
    with zipfile.ZipFile(dst_zip, "w", compression=zipfile.ZIP_STORED) as zout:
        zout.writestr("desc.txt", desc)
        # part0: smooth 20-frame fade-in
        for i in range(20):
            factor = 0.08 + 0.82 * (i / 19.0)
            frame = ImageEnhance.Brightness(base_img).enhance(factor)
            draw = ImageDraw.Draw(frame)
            bar_w = int((frame_w - 160) * ((i + 1) / 20.0))
            draw.rectangle([80, frame_h - 140, 80 + bar_w, frame_h - 134], fill=(220, 48, 48))
            buf = io.BytesIO()
            frame.save(buf, format="JPEG", quality=88)
            zout.writestr(f"part0/{i:04d}.jpg", buf.getvalue())
        # part1: gentle 24-frame breathing loop
        for i in range(24):
            phase = abs((i % 24) - 12) / 12.0
            factor = 0.78 + 0.18 * phase
            frame = ImageEnhance.Brightness(base_img).enhance(factor)
            draw = ImageDraw.Draw(frame)
            pulse_w = int(120 + 200 * phase)
            cx = frame_w // 2
            draw.rectangle([cx - pulse_w // 2, frame_h - 140, cx + pulse_w // 2, frame_h - 134], fill=(235, 64, 64))
            buf = io.BytesIO()
            frame.save(buf, format="JPEG", quality=88)
            zout.writestr(f"part1/{i:04d}.jpg", buf.getvalue())

    return {
        "source": "synthesized_from_pyongyang_wallpaper",
        "orig_resolution": f"{frame_w}x{frame_h}@30fps",
        "scaled_resolution": f"{target_w}x{target_h}@30fps",
        "frames": 44,
        "bytes": dst_zip.stat().st_size,
    }


def _scan_tar_stream(
    tf: tarfile.TarFile,
    out_dir: Path,
    report: dict,
    *,
    depth: int = 0,
) -> None:
    if depth > 2:
        return

    for member in tf.getmembers():
        if not member.isfile():
            continue
        norm = member.name.replace("\\", "/").lstrip("./")
        low = norm.lower()

        # Recurse into nested system.tar / system.tar.gz inside pyongyang_2407.tgz
        if depth < 2 and (low.endswith("/system.tar") or low == "system.tar" or low.endswith("/system.tar.gz") or low == "system.tar.gz"):
            fobj = tf.extractfile(member)
            if fobj is not None:
                log(f"Opening nested archive: {norm} ({member.size} B)")
                with tempfile.TemporaryDirectory(prefix="pyongyang_nested_") as ntmp:
                    nested_path = Path(ntmp) / "nested.tar"
                    with nested_path.open("wb") as wf:
                        shutil.copyfileobj(fobj, wf)
                    try:
                        with tarfile.open(nested_path, "r:*") as nested:
                            _scan_tar_stream(nested, out_dir, report, depth=depth + 1)
                    except tarfile.TarError as exc:
                        log(f"WARN: could not read nested tar {norm}: {exc}")
            continue

        # Record original 2013 build.prop metadata for historical audit only
        if low.endswith("/build.prop") or low == "build.prop":
            fobj = tf.extractfile(member)
            if fobj is not None:
                raw = fobj.read(65536).decode("utf-8", errors="replace")
                orig_meta = {}
                for line in raw.splitlines():
                    for key in ("ro.build.display.id", "ro.build.version.release", "ro.product.model", "ro.product.brand", "ro.product.board"):
                        if line.startswith(f"{key}="):
                            orig_meta[key] = line.split("=", 1)[1].strip()
                if orig_meta:
                    report["upstream_legacy_build_prop"] = orig_meta
            continue

        # Security filter: NEVER extract binaries, APKs, libs, CAs, or surveillance files
        if is_security_denied(norm):
            report["security_skipped_count"] += 1
            if any(tok in low for tok in SECURITY_DENY_PATTERNS):
                report["security_skipped_flagged"].append(norm)
            continue

        # Authentic bootanimation.zip
        if low.endswith("bootanimation.zip") and not report.get("bootanimation"):
            fobj = tf.extractfile(member)
            if fobj is not None:
                data = fobj.read()
                try:
                    info = modernize_bootanimation_zip(data, out_dir / "bootanimation.zip")
                    info["archive_member"] = norm
                    report["bootanimation"] = info
                    log(f"Extracted & scaled authentic bootanimation.zip from {norm}: {info}")
                except Exception as exc:
                    log(f"WARN: skipping unusable bootanimation {norm}: {exc}")
            continue

        # Authentic system audio (ringtones / notifications / alarms / ui)
        ext = Path(low).suffix
        if ext in AUDIO_EXTS and "/audio/" in f"/{low}":
            for bucket in AUDIO_BUCKETS:
                if f"/audio/{bucket}/" in f"/{low}":
                    fobj = tf.extractfile(member)
                    if fobj is not None:
                        dst = out_dir / "audio" / bucket / sanitize_filename(norm)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        with dst.open("wb") as wf:
                            shutil.copyfileobj(fobj, wf)
                        report["audio"][bucket].append(dst.name)
                    break
            continue

        # Extra authentic wallpapers inside archive
        if ext in IMAGE_EXTS and "wallpaper" in low:
            fobj = tf.extractfile(member)
            if fobj is not None:
                dst = out_dir / "wallpapers" / sanitize_filename(norm)
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    with dst.open("wb") as wf:
                        shutil.copyfileobj(fobj, wf)
                    report["wallpapers"].append(dst.name)


def extract_assets(
    *,
    repo_wallpapers_dir: Path | None,
    release_tgz: Path | None,
    out_dir: Path,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "bootanimation": None,
        "audio": {b: [] for b in AUDIO_BUCKETS},
        "wallpapers": [],
        "default_wallpaper": None,
        "upstream_legacy_build_prop": {},
        "security_skipped_count": 0,
        "security_skipped_flagged": [],
    }

    # 1. Copy official high-res wallpapers from cloned pyongyang_2407 git repository first
    if repo_wallpapers_dir and repo_wallpapers_dir.is_dir():
        wp_dst = out_dir / "wallpapers"
        wp_dst.mkdir(parents=True, exist_ok=True)
        for p in sorted(repo_wallpapers_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not is_security_denied(p.name):
                dst = wp_dst / sanitize_filename(p.name)
                shutil.copy2(p, dst)
                report["wallpapers"].append(dst.name)
        log(f"Copied {len(report['wallpapers'])} official wallpapers from {repo_wallpapers_dir}")

    # 2. Scan release 1.3 pyongyang_2407.tgz (and nested system.tar) for bootanimation & audio
    if release_tgz and release_tgz.is_file():
        log(f"Scanning Pyongyang 2407 release archive: {release_tgz} ({release_tgz.stat().st_size} B)")
        with tarfile.open(release_tgz, "r:*") as tf:
            _scan_tar_stream(tf, out_dir, report, depth=0)

    # 3. Pick hero default wallpaper (prefer wallpaper_01.jpg from official set)
    wp_files = sorted((out_dir / "wallpapers").glob("*")) if (out_dir / "wallpapers").is_dir() else []
    hero = None
    for cand in wp_files:
        if cand.name.lower() in ("wallpaper_01.jpg", "wallpaper_01.png"):
            hero = cand
            break
    if hero is None and wp_files:
        hero = wp_files[0]
    if hero is not None:
        default_wp = out_dir / "default_wallpaper.jpg"
        shutil.copy2(hero, default_wp)
        report["default_wallpaper"] = hero.name

    # 4. Ensure a valid 1080x2460 ZIP_STORED bootanimation.zip always exists
    if report["bootanimation"] is None:
        log("No usable bootanimation.zip found in archive; synthesizing 1080x2460 Pyongyang 2407 bootanimation...")
        report["bootanimation"] = synthesize_bootanimation_zip(wp_files, out_dir / "bootanimation.zip")

    # Sort & deduplicate report lists
    report["wallpapers"] = sorted(set(report["wallpapers"]))
    for b in AUDIO_BUCKETS:
        report["audio"][b] = sorted(set(report["audio"][b]))
    report["security_skipped_flagged"] = sorted(set(report["security_skipped_flagged"]))[:50]

    (out_dir / "pyongyang_assets_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    log(
        f"Asset extraction complete: wallpapers={len(report['wallpapers'])}, "
        f"audio={sum(len(v) for v in report['audio'].values())}, "
        f"bootanim={report['bootanimation']['source']}, "
        f"security_skipped={report['security_skipped_count']}"
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-wallpapers", type=Path, default=None)
    ap.add_argument("--release-tgz", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    extract_assets(
        repo_wallpapers_dir=args.repo_wallpapers,
        release_tgz=args.release_tgz,
        out_dir=args.out_dir,
    )


if __name__ == "__main__":
    main()
