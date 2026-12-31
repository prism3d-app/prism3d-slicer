"""Closed controls for the adapter input projection, without upstream binaries."""

import json
import unittest
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engines.orca import inputs

catalog = import_module("engines.orca-adapter.catalog")
evidence = import_module("engines.orca-adapter.evidence")
capacity = import_module("engines.orca-adapter.capacity")
compact = import_module("engines.orca-adapter.compact")
artifacts = import_module("engines.orca-adapter.artifacts")
sha = evidence.gate.sha


class CompactBuild(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.root / "orca/src/libslic3r/GCode/GCodeProcessor.cpp"
        self.source.parent.mkdir(parents=True)
        self.source.with_suffix(".hpp").write_bytes(b"control header")
        (self.root / "build").mkdir()
        for name in ("plate.mjs", "plate.wasm"):
            (self.root / "build" / name).write_bytes(name.encode())
        (self.root / "artifacts.sha256").write_text(
            "".join(f"{sha(f.encode())}  {f}\n" for f in artifacts.FILES)
        )

    def test_reject_capture_from_a_different_client_before_interpreting_jobs(self):
        client = self.root / "consumer.js"
        client.write_bytes(b"packed client")
        with patch.object(evidence, "CLIENT", client):
            with self.assertRaisesRegex(ValueError, "wrong packed SDK consumer"):
                evidence.verify_build({"clientSha256": sha(b"in-tree client")}, {}, self.root)

    def test_exact_patch_site_and_no_diagnostic_in_the_link(self):
        resources = Path("qualification/resources")
        inputs.verified(resources / "history/history.patch", compact.HISTORY)
        capture = inputs.verified(resources / "export/capture.patch", compact.CAPTURE)
        (self.root / "capture.patch").write_bytes(capture)
        # Exercise the actual zero-context patch checker with a stand-in
        # change after the omitted diagnostic. It must land at line 4107.
        history = (
            b"--- a/orca/src/libslic3r/GCode/GCodeProcessor.cpp\n"
            b"+++ b/orca/src/libslic3r/GCode/GCodeProcessor.cpp\n"
            b"@@ -4107 +4107 @@\n-old\n+new\n"
        )
        (self.root / "history.patch").write_bytes(history)
        prefix = b"//\n" * 4102
        body = b"        run_post_process();\nold\n"
        probe = (
            b"        EM_ASM({\n"
            b"            postMessage({ moves: { count: $0, stride: $1 } });\n"
            b"        }, m_result.moves.size(), sizeof(GCodeProcessorResult::MoveVertex));\n"
        )
        self.enterContext(
            patch.multiple(
                compact,
                HISTORY=sha(history),
                HEADER=sha(b"control header"),
                BEFORE=sha(prefix + probe + body),
                AFTER=sha(prefix + probe + body.replace(b"old", b"new")),
            )
        )
        self.source.write_bytes(prefix + body + b"// drift\n")
        with self.assertRaisesRegex(ValueError, "digest: .*GCodeProcessor.cpp"):
            compact.adapt(self.root, inputs)
        self.source.write_bytes(prefix + body)
        compact.adapt(self.root, inputs)
        result = self.source.read_bytes()
        self.assertNotIn(b"postMessage", result)
        self.assertIn(b"emscripten_get_heap_max()", result)
        self.assertTrue(result.endswith(b"run_post_process();\nnew\n"))

    def test_reject_changed_control_before_patching(self):
        (self.root / "build/plate.wasm").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "digest: .*plate.wasm"):
            compact.adapt(self.root, inputs)

    def test_compact_needs_its_own_complete_reviewed_lock(self):
        control = artifacts.reviewed("segmented")
        self.enterContext(patch.object(artifacts, "HERE", self.root))
        candidate = self.root / "compact.sha256"
        with self.assertRaisesRegex(ValueError, "missing reviewed"):
            artifacts.reviewed("compact")
        rows = [f"{control[f]}  {f}\n" for f in artifacts.FILES]
        (self.root / "artifacts.sha256").write_text("".join(rows))
        for bad in (rows, rows[:-1], rows + rows[:1], rows[1:] + rows[1:2]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                candidate.write_text("".join(bad))
                artifacts.reviewed("compact")
        rows[2] = f"{sha(b'new wasm')}  plate.wasm\n"
        candidate.write_text("".join(rows))
        pins = artifacts.reviewed("compact")
        self.assertNotEqual(pins["plate.wasm"], control["plate.wasm"])
        self.assertEqual(artifacts.reviewed("segmented"), control)
        self.assertEqual(
            evidence.build_inputs({}, "compact", pins)["compact"][
                "qualification/resources/history/history.patch"
            ],
            compact.HISTORY,
        )
        candidate.write_text("".join(rows).replace(control["catalog.json"], "0" * 64))
        with self.assertRaisesRegex(ValueError, "catalog"):
            artifacts.reviewed("compact")

    def test_extent_requires_a_separate_worker_on_the_exact_compact_link(self):
        extent = artifacts.reviewed("extent")
        recipe = evidence.build_inputs({}, "extent", extent)
        self.assertIn("compact", recipe)
        self.assertIn("engines/orca-adapter/extent.ts", recipe["extent"])
        for name in ("artifacts.sha256", "compact.sha256"):
            (self.root / name).write_bytes((artifacts.HERE / name).read_bytes())
        self.enterContext(patch.object(artifacts, "HERE", self.root))
        path = self.root / "extent.sha256"
        with self.assertRaisesRegex(ValueError, "missing reviewed"):
            artifacts.reviewed("extent")
        path.write_bytes((self.root / "compact.sha256").read_bytes())
        with self.assertRaisesRegex(ValueError, "only the compact worker"):
            artifacts.reviewed("extent")
        for name in ("catalog.json", "plate.mjs", "plate.wasm"):
            drift = {**extent, name: "0" * 64}
            path.write_text("".join(f"{digest}  {f}\n" for f, digest in drift.items()))
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "only the compact worker"),
            ):
                artifacts.reviewed("extent")


class PlateProfiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        for vendor in (catalog.VENDOR, catalog.LIBRARY):
            (self.root / (vendor + ".json")).write_text('{"filament_list":[]}')
        self.index = catalog.Catalog(self.root)
        self.write(catalog.LIBRARY, "base", flow="10")
        self.write(catalog.VENDOR, "child", inherits="base", instantiation="true")
        self.write(catalog.VENDOR, "extra")

    def write(self, vendor, name, **values):
        path = Path("filament") / (name + ".json")
        dest = self.root / vendor / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(
            json.dumps({"type": "filament", "name": name, "from": "system", **values})
        )
        self.index.indexes[vendor]["filament_list"].append(
            {"name": name, "sub_path": str(path)}
        )
        return dest

    def test_library_ancestor_is_pinned_and_unselected_profiles_are_excluded(self):
        first, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "10")
        file = self.root / catalog.LIBRARY / "filament/base.json"
        file.write_text(file.read_text().replace('"10"', '"11"'))
        second, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "11")
        self.assertNotEqual(first["sha256"], second["sha256"])
        self.index.manifests()
        self.assertEqual(
            [
                row["name"]
                for row in self.index.indexes[catalog.VENDOR]["filament_list"]
            ],
            ["child"],
        )

    def test_vendor_parent_precedes_same_named_library_file(self):
        self.write(catalog.VENDOR, "base", flow="12")
        _, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "12")
        self.assertNotIn(
            Path(catalog.LIBRARY) / "filament/base.json", self.index.selected
        )

    def test_reject_unbound_inputs(self):
        self.write(catalog.VENDOR, "loop", inherits="loop")
        self.write(catalog.VENDOR, "fragment", include=["extra"], instantiation="true")
        self.write(catalog.VENDOR, "orphan", inherits="missing")
        self.write(catalog.VENDOR, "duplicate")
        self.write(catalog.VENDOR, "duplicate")
        self.index.indexes[catalog.VENDOR]["filament_list"].append(
            {"name": "outside", "sub_path": "../outside.json"}
        )
        for name in ("loop", "fragment", "orphan", "duplicate", "outside", "extra"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.index.preset("filament", name)


class Evidence(unittest.TestCase):
    def test_full_arm64_binds_guarded_compiler_without_changing_artifacts(self):
        platform = "linux/arm64"
        for variant in ("segmented", "sections"):
            pins = artifacts.reviewed(variant)
            recipe = evidence.sdk_recipe(platform, variant, pins)
            self.assertEqual(recipe["artifacts"], pins)
            self.assertEqual(recipe["upstream"], {
                "arm64Baseline": evidence.provenance.recipe(),
                "platform": platform,
                "emsdk": "emscripten/emsdk@sha256:" + evidence.amd64.ARM64,
                "staging": evidence.provenance.files(Path("engines/orca-adapter/amd64.py")),
            })

    def test_amd64_has_its_own_build_identity_not_its_own_artifact_lock(self):
        pins = artifacts.reviewed("segmented")
        platform = "linux/amd64"
        capture = {"platform": platform, "large": None}
        recipe = evidence.replay_inputs(capture, platform, "segmented", None, pins)
        baseline = evidence.provenance.recipe()
        self.assertEqual(recipe["upstream"]["arm64Baseline"], baseline)
        self.assertEqual(recipe["upstream"]["platform"], platform)
        self.assertIn(evidence.amd64.AMD64, recipe["upstream"]["emsdk"])
        self.assertEqual(recipe["artifacts"], pins)
        arm = evidence.replay_inputs(
            {"platform": "linux/arm64"}, "linux/arm64", "segmented", None, pins
        )
        self.assertEqual(arm, evidence.build_inputs(baseline, "segmented", pins))
        self.assertNotEqual(evidence.provenance.identity(recipe), evidence.provenance.identity(arm))
        with self.assertRaisesRegex(ValueError, "wrong Playwright platform"):
            evidence.replay_inputs(capture, "linux/arm64", "segmented", None, pins)
        for variant, app, large in (
            ("compact", None, None), ("segmented", "APP", None), ("segmented", None, {}),
        ):
            with self.subTest(variant=variant, app=app, large=large), self.assertRaisesRegex(
                ValueError, "short SDK replay"
            ):
                evidence.replay_inputs({**capture, "large": large}, platform, variant, app, pins)

    def test_compact_requires_both_large_runs_inside_the_lower_ceiling(self):
        for variant in ("compact", "extent", "sections"):
            with self.assertRaisesRegex(ValueError, "native capacity"):
                capacity.evaluate({"large": None}, {}, None, variant)
        limit = 2047 * 1024**2
        capture = {
            group: {
                key: {"evidence": {"capacity": limit}} for key in ("first", "repeat")
            }
            for group in ("expanded", "large")
        }
        capacity.check_compact(capture, "compact")
        for group, runs in capture.items():
            for key in runs:
                bad = deepcopy(capture)
                bad[group][key]["evidence"]["capacity"] += 1
                with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                    capacity.check_compact(bad, "compact")

    def test_extent_requires_two_retired_passes_without_refunding_scratch(self):
        row = {
            "capacity": 1_925_644_288,
            "firstPassBytes": 149_433_950,
            "postBytes": 149_460_362,
            "scratchBytes": 299_156_067,
            "releasedBytes": 298_894_312,
        }
        capture = {
            group: {key: {"evidence": row.copy()} for key in ("first", "repeat")}
            for group in ("expanded", "large")
        }
        capacity.check_compact(capture, "extent")
        capacity.check_compact(capture, "sections")
        for group, runs in capture.items():
            for key in runs:
                bad = deepcopy(capture)
                del bad[group][key]["evidence"]["releasedBytes"]
                with (
                    self.subTest(group=group, key=key),
                    self.assertRaisesRegex(ValueError, "extent scratch"),
                ):
                    capacity.check_compact(bad, "extent")
                with self.assertRaisesRegex(ValueError, "extent scratch"):
                    capacity.check_compact(bad, "sections")
        for change in (
            {"releasedBytes": row["postBytes"]},
            {"firstPassBytes": 0, "releasedBytes": row["postBytes"]},
            {"scratchBytes": row["scratchBytes"] - row["releasedBytes"]},
        ):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "extent scratch"),
            ):
                capacity.check_released({**row, **change})

    def test_short_budgets_must_reach_the_same_final_block(self):
        control = {"firstPass": 11, "output": {"bytes": 15}, "scratch": 35}
        progress = {"firstPassBytes": 11, "postBytes": 12, "scratchBytes": 32}
        edges = {
            "scratch": {**progress, "refusedGrowth": 3},
            "output": {**progress, "refusedGrowth": 0},
        }
        self.assertEqual(capacity.check_boundaries(edges, control), edges)
        for field in ("firstPassBytes", "postBytes", "scratchBytes", "refusedGrowth"):
            for channel in edges:
                with (
                    self.subTest(field=field, channel=channel),
                    self.assertRaises(ValueError),
                ):
                    drift = deepcopy(edges)
                    drift[channel][field] += 1
                    capacity.check_boundaries(drift, control)

    def test_keep_each_checked_downloads_own_time_and_memory(self):
        first = {
            "timing": {"firstProgressMs": 12.5, "downloadMs": 90},
            "evidence": {"scratchBytes": 61, "capacity": 256},
            "result": {"output": {"bytes": 42}},
        }
        repeat = {
            **first,
            "timing": {"firstProgressMs": 7, "downloadMs": 58.75},
            "evidence": {"scratchBytes": 54, "capacity": 128},
        }
        self.assertEqual(evidence.resources(first), {
            "firstProgressMs": 12.5, "downloadMs": 90, "scratchBytes": 61, "capacity": 256,
        })
        self.assertEqual(evidence.resources(repeat), {
            "firstProgressMs": 7, "downloadMs": 58.75, "scratchBytes": 54, "capacity": 128,
        })
        for values in (
            {}, {"downloadMs": 1}, {"firstProgressMs": -1, "downloadMs": 1},
            {"firstProgressMs": 2, "downloadMs": 1},
            {"firstProgressMs": 0, "downloadMs": 0},
            {"firstProgressMs": True, "downloadMs": 1},
            {"firstProgressMs": 0, "downloadMs": float("inf")},
            {"firstProgressMs": float("nan"), "downloadMs": 1},
        ):
            with self.subTest(timing=values), self.assertRaisesRegex(ValueError, "timing"):
                evidence.resources({**first, "timing": values})
        for change in ({"scratchBytes": 41}, {"capacity": 0}, {"capacity": 512 * 1024**2 + 1}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "memory"):
                evidence.resources({**first, "evidence": {**first["evidence"], **change}})

    def test_refuse_partial_or_wrong_run(self):
        with self.assertRaisesRegex(ValueError, "incomplete exercise"):
            evidence.summarize({"results": {}, "repeat": {}}, {})
        with self.assertRaisesRegex(ValueError, "wrong SDK artifact"):
            evidence.check_job({"result": {"output": {}}, "gcode": "G1 X1"}, {}, {})

    def test_streaming_normalization_keeps_middle_and_last_byte(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "out.gcode"
        header = b"; HEADER_BLOCK_START\n; generated by OrcaSlicer 2.5.5 on 2026-12-30 at 10:00:00\n"
        body = b"G1 X1\n" * 200_000 + b"PRINT_END\n"
        path.write_bytes(header + body)
        digest = capacity.native_digest(path)
        path.write_bytes(header.replace(b"10:00", b"12:30") + body)
        self.assertEqual(capacity.native_digest(path), digest)
        for delta in (body[:-1], body[:900000] + b"!" + body[900001:]):
            path.write_bytes(header + delta)
            self.assertNotEqual(capacity.native_digest(path), digest)
        path.write_bytes(header.rstrip())
        with self.assertRaisesRegex(ValueError, "incomplete"):
            capacity.native_digest(path)

    def test_reject_lost_warnings_partial_output_and_wrong_repeat(self):
        row = {
            "result": {
                "recipe": {"selection": "test"},
                "output": {"bytes": 5, "sha256": "a" * 64},
            },
            "evidence": {
                "settings": "{}",
                "capacity": 10,
                "postBytes": 5,
                "scratchBytes": 9,
                "firstPassBytes": 4,
                "refusedGrowth": 0,
            },
            "events": [{"op": "warning", "code": "orca.1000C001"}],
            "placed": [capacity.NINE],
            "layers": 700,
            "printEnd": True,
            "elapsedMs": 1,
            "memory": {"export": {"endPeak": 32}},
            "digest": "b" * 64,
            "estimates": {},
        }

        def check(other):
            return capacity.plate(
                {"first": row, "repeat": other},
                capacity.NINE,
                700,
                capacity.gate.sha(b"{}"),
            )

        self.assertEqual(check(row)["layers"], 700)
        self.assertEqual(check(row)["runs"][1]["memory"], row["memory"])
        for field, value in (
            ("digest", "c" * 64),
            ("placed", [capacity.WIDE]),
            ("memory", None),
            ("events", []),
            ("printEnd", False),
            ("layers", 699),
            ("evidence.settings", "[]"),
            ("evidence.postBytes", 4),
            ("evidence.refusedGrowth", 1),
            ("result.recipe", {}),
            ("result.output", {"bytes": 4, "sha256": "a" * 64}),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                changed = deepcopy(row)
                key, _, nested = field.partition(".")
                if nested:
                    changed[key][nested] = value
                else:
                    changed[key] = value
                check(changed)
