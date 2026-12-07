import io
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_DIR / "scripts"))
import extract_pyongyang_assets as ext
import patch_pyongyang_x6833b as patcher


class Pyongyang2407PortTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _make_sample_bootanim(self, fps: int = 8) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("desc.txt", f"480 854 {fps}\np 1 0 part0\n")
            zf.writestr("part0/0001.png", b"\x89PNG\r\n\x1a\nFAKEPNG")
            zf.writestr("part0/0002.png", b"\x89PNG\r\n\x1a\nFAKEPNG2")
        return buf.getvalue()

    def test_extract_assets_and_security_filter(self) -> None:
        repo_wp = self.root / "repo_wallpapers"
        repo_wp.mkdir()
        (repo_wp / "wallpaper_01.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKEJPG1")
        (repo_wp / "wallpaper_02.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKEJPG2")

        # Build synthetic nested system.tar inside pyongyang_2407.tgz with both safe & forbidden files
        sys_tar_buf = io.BytesIO()
        with tarfile.open(fileobj=sys_tar_buf, mode="w") as stf:
            ba = self._make_sample_bootanim()
            for name, data in [
                ("system/media/bootanimation.zip", ba),
                ("system/media/audio/ringtones/Pyongyang_Bell.ogg", b"OggSFAKE"),
                ("system/media/audio/notifications/Chime.ogg", b"OggSNOTIF"),
                ("system/media/audio/alarms/Morning.ogg", b"OggSALARM"),
                ("system/lib/libmedianatsign.so", b"\x7fELFSHOULD_BE_BLOCKED"),
                ("system/app/RedStarTracker.apk", b"PKBLOCKED"),
                ("system/etc/dprk_ssl_CA_certs.xdb", b"BLOCKEDCA"),
                ("system/build.prop", b"ro.build.display.id=PYONGYANG_2407\nro.build.version.release=4.2.2\n"),
            ]:
                ti = tarfile.TarInfo(name=name)
                ti.size = len(data)
                stf.addfile(ti, io.BytesIO(data))

        tgz_path = self.root / "pyongyang_2407.tgz"
        with tarfile.open(tgz_path, "w:gz") as tf:
            sys_bytes = sys_tar_buf.getvalue()
            ti = tarfile.TarInfo(name="pyongyang_2407/system.tar")
            ti.size = len(sys_bytes)
            tf.addfile(ti, io.BytesIO(sys_bytes))

        out_dir = self.root / "extracted"
        report = ext.extract_assets(
            repo_wallpapers_dir=repo_wp,
            release_tgz=tgz_path,
            out_dir=out_dir,
        )

        # Verify authentic bootanimation scaled cleanly to X6833B aspect, keeps authentic 8fps, ZIP_STORED
        self.assertEqual(report["bootanimation"]["source"], "pyongyang_2407_authentic")
        self.assertEqual(report["bootanimation"]["orig_resolution"], "480x854@8fps")
        self.assertEqual(report["bootanimation"]["scaled_resolution"], "1080x1922@8fps")
        self.assertEqual(report["bootanimation"]["frames"], 2)
        with zipfile.ZipFile(out_dir / "bootanimation.zip", "r") as zf:
            for info in zf.infolist():
                self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
            self.assertTrue(zf.read("desc.txt").decode("utf-8").startswith("1080 1922 8"))

        # Verify wallpapers & audio extracted
        self.assertEqual(report["default_wallpaper"], "wallpaper_01.jpg")
        self.assertTrue((out_dir / "default_wallpaper.jpg").is_file())
        self.assertEqual(report["audio"]["ringtones"], ["Pyongyang_Bell.ogg"])
        self.assertEqual(report["audio"]["notifications"], ["Chime.ogg"])
        self.assertEqual(report["audio"]["alarms"], ["Morning.ogg"])
        self.assertEqual(report["upstream_legacy_build_prop"]["ro.build.version.release"], "4.2.2")

        # Verify ZERO surveillance / binary / CA files leaked into extracted output!
        extracted_names = [p.name for p in out_dir.rglob("*") if p.is_file()]
        for forbidden in ("libmedianatsign.so", "RedStarTracker.apk", "dprk_ssl_CA_certs.xdb"):
            self.assertNotIn(forbidden, extracted_names)
        self.assertGreaterEqual(report["security_skipped_count"], 3)

    def test_patch_media_props_and_rc(self) -> None:
        sys_root = self.root / "mnt_sys"
        (sys_root / "system" / "etc" / "init").mkdir(parents=True)
        (sys_root / "system" / "product" / "etc").mkdir(parents=True)
        (sys_root / "system" / "product" / "media").mkdir(parents=True)
        (sys_root / "system" / "product" / "media" / "bootanimation-dark.zip").write_bytes(b"DARK_CRDROID")
        (sys_root / "system" / "system_ext" / "etc" / "vintf").mkdir(parents=True)
        (sys_root / "system" / "build.prop").write_text("ro.build.display.id=orig\n", encoding="utf-8")
        (sys_root / "system" / "product" / "etc" / "build.prop").write_text("ro.product.product.model=CrDroid GSI TrebleDroid\n", encoding="utf-8")
        (sys_root / "system" / "system_ext" / "etc" / "build.prop").write_text(
            "ro.product.system_ext.model=CrDroid GSI TrebleDroid\nro.config.ringtone=Orion.ogg\n", encoding="utf-8"
        )
        (sys_root / "system" / "system_ext" / "etc" / "vintf" / "manifest.xml").write_text(
            "<manifest version=\"1.0\" type=\"framework\">\n</manifest>\n", encoding="utf-8"
        )

        assets = self.root / "assets"
        (assets / "wallpapers").mkdir(parents=True)
        (assets / "audio" / "ringtones").mkdir(parents=True)
        (assets / "bootanimation.zip").write_bytes(self._make_sample_bootanim())
        (assets / "wallpapers" / "wallpaper_01.jpg").write_bytes(b"JPG")
        (assets / "audio" / "ringtones" / "Pyongyang_Bell.ogg").write_bytes(b"OGG")

        stats: dict = {}
        defaults = patcher.install_pyongyang_media(sys_root, assets, stats)
        patcher.patch_props(sys_root, stats, performance_build=True, audio_defaults=defaults)
        patcher.patch_kernel510_init_shims(sys_root, REPO_DIR, stats)
        patcher.patch_vintf_vndk31(sys_root, stats)

        self.assertTrue((sys_root / "system" / "product" / "media" / "bootanimation.zip").is_file())
        self.assertFalse((sys_root / "system" / "product" / "media" / "bootanimation-dark.zip").exists())
        self.assertEqual(stats["removed_competing_bootanimations"], ["system/product/media/bootanimation-dark.zip"])
        self.assertTrue((sys_root / "system" / "product" / "media" / "wallpapers" / "pyongyang_2407" / "wallpaper_01.jpg").is_file())
        self.assertTrue((sys_root / "system" / "product" / "media" / "audio" / "ringtones" / "Pyongyang_Bell.ogg").is_file())

        bp = (sys_root / "system" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.build.display.id=PYONGYANG_2407-X6833B-A17", bp)
        self.assertIn("ro.product.system.model=PYONGYANG 2407", bp)
        self.assertIn("ro.product.product.model=PYONGYANG 2407", bp)
        self.assertIn("ro.config.ringtone=Pyongyang_Bell.ogg", bp)
        self.assertIn("ro.pyongyang2407.sanitized=true", bp)
        self.assertIn("ro.hwui.use_vulkan=true", bp)
        sext_bp = (sys_root / "system" / "system_ext" / "etc" / "build.prop").read_text(encoding="utf-8")
        self.assertIn("ro.product.system_ext.model=PYONGYANG 2407", sext_bp)
        self.assertIn("ro.config.ringtone=Pyongyang_Bell.ogg", sext_bp)

        rc_bytes = (REPO_DIR / "patches" / "init.x6833b_pyongyang2407.rc").read_bytes()
        self.assertNotIn(b"\r\n", rc_bytes)
        self.assertIn(b"restorecon /data/media/0", rc_bytes)
        self.assertIn(b"write /sys/block/sda/queue/scheduler none", rc_bytes)


if __name__ == "__main__":
    unittest.main()
