import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engines.orca import profiles


class StockProofInputs(unittest.TestCase):
    def test_offline_staging_rejects_changed_profile_and_unprojected_index_bytes(self) -> None:
        index = b'{"machine_list":[]}'
        projected = b'{\n  "machine_list": []\n}\n'
        profile = b'{"name":"test"}'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pins = root / "inputs.sha256"
            pins.write_text(
                f"{hashlib.sha256(projected).hexdigest()}  Vendor.json\n"
                f"{hashlib.sha256(profile).hexdigest()}  Vendor/leaf.json\n"
            )
            (root / "Vendor").mkdir()
            (root / "Vendor/leaf.json").write_bytes(profile + b"\n")
            (root / "Vendor.json").write_bytes(index + b"\n")
            with (
                patch.object(profiles, "PINS", pins),
                patch.object(profiles, "INDEXES", {"Vendor.json": hashlib.sha256(index).hexdigest()}),
            ):
                with self.assertRaisesRegex(ValueError, "digest: Vendor.json"):
                    profiles.stage(root / "out", source=root)
                (root / "Vendor.json").write_bytes(index)
                with self.assertRaisesRegex(ValueError, "digest: Vendor/leaf.json"):
                    profiles.stage(root / "out", source=root)
                (root / "Vendor/leaf.json").write_bytes(profile)
                profiles.stage(root / "out", source=root)
            self.assertEqual((root / "out/Vendor.json").read_bytes(), projected)
            self.assertEqual((root / "out/Vendor/leaf.json").read_bytes(), profile)

    def test_projection_keeps_only_the_pinned_profiles_in_upstream_order(self) -> None:
        upstream = b"""{
            "version": "1",
            "machine_list": [
                {"name": "parent", "sub_path": "machine/parent.json"},
                {"name": "other", "sub_path": "machine/other.json"},
                {"name": "leaf", "sub_path": "machine/leaf.json"}
            ]
        }"""
        expected = b"""{
  "machine_list": [
    {
      "name": "parent",
      "sub_path": "machine/parent.json"
    },
    {
      "name": "leaf",
      "sub_path": "machine/leaf.json"
    }
  ],
  "version": "1"
}
"""
        files = frozenset({"Vendor/machine/parent.json", "Vendor/machine/leaf.json"})
        self.assertEqual(profiles.project_index("Vendor.json", upstream, files), expected)

    def test_staging_checks_the_projection_before_writing_it(self) -> None:
        upstream = b'{"machine_list":[]}'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pins = root / "inputs.sha256"
            pins.write_text(f"{hashlib.sha256(upstream).hexdigest()}  Snapmaker.json\n")
            (root / "Snapmaker.json").write_bytes(upstream)
            with (
                patch.object(profiles, "PINS", pins),
                patch.object(profiles, "INDEXES", {"Snapmaker.json": hashlib.sha256(upstream).hexdigest()}),
                self.assertRaisesRegex(ValueError, "Unexpected upstream Orca input digest"),
            ):
                profiles.stage(root / "profiles", source=root)
            self.assertFalse((root / "profiles").exists())
