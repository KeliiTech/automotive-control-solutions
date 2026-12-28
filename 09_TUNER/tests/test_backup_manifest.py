import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from acs_tuner.backup import (  # noqa: E402
    SCHEMA, archive_image, build_backup_manifest, verify_backup_artifact,
    write_manifest_no_overwrite,
)
from acs_tuner.dump import Dump, make_working_copy  # noqa: E402
from acs_tuner.cli import main  # noqa: E402


class BackupManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.image = self.root / "fixture.bin"
        self.image.write_bytes(bytes(range(16)))

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_hash_does_not_claim_full_ecu_backup(self):
        manifest = build_backup_manifest(self.image)
        self.assertEqual(manifest["schema"], SCHEMA)
        self.assertEqual(manifest["artifact"]["size_bytes"], 16)
        self.assertEqual(manifest["artifact"]["sha256"],
                         hashlib.sha256(bytes(range(16))).hexdigest())
        self.assertFalse(manifest["coverage"]["full_ecu_memory_coverage"])
        self.assertEqual(manifest["backup_claim"], "ARTIFACT_INTEGRITY_ONLY")
        self.assertEqual(manifest["restore_compatibility"]["status"],
                         "NOT_ESTABLISHED")
        self.assertEqual(manifest["integrity"]["controller_checksum"]["status"],
                         "NOT_CHECKED")

    def test_archive_and_working_copy_preserve_source_and_refuse_overwrite(self):
        source_hash = hashlib.sha256(self.image.read_bytes()).hexdigest()
        archived, manifest_path, manifest = archive_image(
            self.image, self.root / "archive", metadata={"source": "fixture"})
        self.assertEqual(archived.read_bytes(), self.image.read_bytes())
        self.assertTrue(manifest_path.exists())
        self.assertEqual(manifest["artifact"]["sha256"], source_hash)
        self.assertEqual(hashlib.sha256(self.image.read_bytes()).hexdigest(),
                         source_hash)
        with self.assertRaises(FileExistsError):
            archive_image(self.image, self.root / "archive")

        work_dir = self.root / "working"
        working = make_working_copy(Dump(self.image), work_dir)
        self.assertEqual(hashlib.sha256(working.read_bytes()).hexdigest(), source_hash)
        working.write_bytes(b"working-copy-edit")
        with self.assertRaises(FileExistsError):
            make_working_copy(Dump(self.image), work_dir)
        self.assertEqual(hashlib.sha256(self.image.read_bytes()).hexdigest(), source_hash)

    def test_declared_ranges_are_hashed_and_gaps_are_reported(self):
        manifest = build_backup_manifest(
            self.image,
            metadata={"vin": "example-only", "ecu_id": "example-only"},
            ranges=[
                {"image_offset": 0, "length": 4, "ecu_address": "0x1000"},
                {"image_offset": 8, "length": 8, "ecu_address": "0x1008"},
            ],
        )
        cov = manifest["coverage"]
        self.assertEqual(cov["declared_image_bytes_mapped"], 12)
        self.assertEqual(cov["image_file_bytes_without_declared_range"], 4)
        self.assertFalse(cov["declared_ranges_cover_entire_file"])
        self.assertFalse(cov["full_ecu_memory_coverage"])
        self.assertEqual(len(cov["ranges"]), 2)
        self.assertEqual(cov["ranges"][0]["range_sha256"],
                         hashlib.sha256(bytes(range(4))).hexdigest())

    def test_full_file_mapping_still_does_not_prove_full_device_coverage(self):
        manifest = build_backup_manifest(
            self.image,
            ranges=[{"image_offset": 0, "length": 16, "ecu_address": "0x8000"}],
        )
        cov = manifest["coverage"]
        self.assertTrue(cov["declared_ranges_cover_entire_file"])
        self.assertEqual(cov["ecu_addressed_bytes_declared"], 16)
        self.assertFalse(cov["full_ecu_memory_coverage"])
        self.assertEqual(cov["coverage_claim"], "not_established")

    def test_out_of_bounds_and_overlapping_ranges_are_refused(self):
        with self.assertRaises(ValueError):
            build_backup_manifest(self.image,
                                  ranges=[{"image_offset": 15, "length": 2}])
        with self.assertRaises(ValueError):
            build_backup_manifest(self.image, ranges=[
                {"image_offset": 0, "length": 8},
                {"image_offset": 7, "length": 4},
            ])

    def test_verify_detects_changed_artifact(self):
        manifest = build_backup_manifest(
            self.image, ranges=[{"image_offset": 0, "length": 8}])
        result = verify_backup_artifact(self.image, manifest)
        self.assertTrue(result["artifact_matches_manifest"])
        self.assertTrue(result["declared_range_hashes_match"])
        self.image.write_bytes(b"changed-image!!!")
        result = verify_backup_artifact(self.image, manifest)
        self.assertFalse(result["artifact_matches_manifest"])
        self.assertFalse(result["sha256_matches"])

    def test_cli_manifest_verify_and_mismatch_exit(self):
        manifest_path = self.root / "cli-manifest.json"
        output = io.StringIO()
        with redirect_stdout(output):
            rc = main(["backup-manifest", str(self.image), "--out",
                       str(manifest_path), "--controller", "mazda-pe2g"])
        self.assertEqual(rc, 0)
        built = json.loads(manifest_path.read_text())
        self.assertEqual(built["backup_claim"], "ARTIFACT_INTEGRITY_ONLY")
        self.assertEqual(built["integrity"]["controller_checksum"]["status"],
                         "UNVERIFIED")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["backup-verify", str(self.image),
                                   str(manifest_path)]), 0)
        self.image.write_bytes(b"different-artifact")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["backup-verify", str(self.image),
                                   str(manifest_path)]), 3)

        self.image.write_bytes(bytes(range(16)))
        archive_dir = self.root / "cli-archive"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["backup-import", str(self.image),
                                   "--out-dir", str(archive_dir)]), 0)
        archived = archive_dir / "fixture.bin"
        imported_manifest = archive_dir / "fixture.bin.manifest.json"
        self.assertTrue(archived.exists())
        self.assertTrue(imported_manifest.exists())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["backup-verify", str(archived),
                                   str(imported_manifest)]), 0)

    def test_manifest_writer_is_no_overwrite(self):
        manifest = build_backup_manifest(self.image)
        path = self.root / "manifest.json"
        write_manifest_no_overwrite(path, manifest)
        self.assertEqual(json.loads(path.read_text())["schema"], SCHEMA)
        with self.assertRaises(FileExistsError):
            write_manifest_no_overwrite(path, manifest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
