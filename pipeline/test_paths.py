#!/usr/bin/env python3
"""Self-contained unit tests for portable pipeline path resolution."""
from __future__ import annotations

import json
import os
from pathlib import Path
import py_compile
import re
import subprocess
import sys
import tempfile
import unittest

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from paths import resolve_paths  # noqa: E402

PIPELINE_SCRIPTS = [
    "build_complete_female_atlas.py",
    "build_extra_zanatomy_pack.py",
    "build_female_kb.py",
    "build_landmarks_and_supplements.py",
    "build_trilingual_kb.py",
    "fix_bony_snapping.py",
    "upgrade_pharynx_larynx.py",
]

FORBIDDEN_PATH_PATTERNS = [
    re.compile(r"/home/", re.I),
    re.compile(r"/Users/", re.I),
    re.compile(r'(?:^|[\s"\'(=])[A-Za-z]:[\\/]'),
    re.compile(r"web/public/models"),
    re.compile(r'["\']web/public["\']'),
]


class PipelinePathsTests(unittest.TestCase):
    def test_standard_repo_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "anatomy-3d-pro"
            (repo / "public" / "models").mkdir(parents=True)
            (repo / "assets" / "raw").mkdir(parents=True)

            resolved = resolve_paths(env={}, repo_root=repo)
            self.assertEqual(resolved.repo_root, repo.resolve())
            self.assertEqual(resolved.public_dir, (repo / "public").resolve())
            self.assertEqual(resolved.models_dir, (repo / "public" / "models").resolve())
            self.assertEqual(resolved.raw_dir, (repo / "assets" / "raw").resolve())
            self.assertEqual(resolved.male_atlas, (repo / "public" / "models" / "atlas.json").resolve())
            self.assertEqual(resolved.ta2_csv, (repo / "assets" / "raw" / "z-anatomy" / "TA2.csv").resolve())

    def test_sibling_workspace_layout_compat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp) / "Anatomy"
            repo = workspace / "web"
            (repo / "public" / "models").mkdir(parents=True)
            (workspace / "assets" / "raw").mkdir(parents=True)

            resolved = resolve_paths(env={}, repo_root=repo)
            self.assertEqual(resolved.models_dir, (repo / "public" / "models").resolve())
            self.assertEqual(resolved.raw_dir, (workspace / "assets" / "raw").resolve())
            self.assertEqual(
                resolved.blend,
                (workspace / "assets" / "raw" / "z-anatomy" / "extracted" / "Z-Anatomy" / "Startup.blend").resolve(),
            )

    def test_default_raw_dir_when_none_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "fresh-clone"
            (repo / "public" / "models").mkdir(parents=True)

            resolved = resolve_paths(env={}, repo_root=repo)
            self.assertEqual(resolved.raw_dir, (repo / "assets" / "raw").resolve())

    def test_anatomy_root_override_supports_both_public_layouts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws_direct = Path(tmp) / "ws-direct"
            (ws_direct / "public" / "models").mkdir(parents=True)
            resolved_direct = resolve_paths(env={"ANATOMY_ROOT": str(ws_direct)}, repo_root=Path(tmp) / "other")
            self.assertEqual(resolved_direct.models_dir, (ws_direct / "public" / "models").resolve())
            self.assertEqual(resolved_direct.raw_dir, (ws_direct / "assets" / "raw").resolve())

            ws_nested = Path(tmp) / "ws-nested"
            (ws_nested / "web" / "public" / "models").mkdir(parents=True)
            resolved_nested = resolve_paths(env={"ANATOMY_ROOT": str(ws_nested)}, repo_root=Path(tmp) / "other")
            self.assertEqual(resolved_nested.models_dir, (ws_nested / "web" / "public" / "models").resolve())
            self.assertEqual(resolved_nested.raw_dir, (ws_nested / "assets" / "raw").resolve())

    def test_fine_grained_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = {
                "ANATOMY_ROOT": str(base / "ignored-root"),
                "ANATOMY_REPO_ROOT": str(base / "custom-repo"),
                "ANATOMY_PUBLIC_DIR": str(base / "custom-public"),
                "ANATOMY_MODELS_DIR": str(base / "custom-models"),
                "ANATOMY_RAW_DIR": str(base / "custom-raw"),
                "ANATOMY_BLEND_PATH": str(base / "Startup.blend"),
                "ANATOMY_TA2_CSV": str(base / "TA2.csv"),
                "ANATOMY_EN_ATLAS": str(base / "en-atlas.json"),
                "ANATOMY_RAW_FEMALE_ATLAS": str(base / "fe-en.json"),
                "ANATOMY_RAW_FEMALE_CHUNKS": str(base / "fe-chunks"),
            }
            resolved = resolve_paths(env=env)
            self.assertEqual(resolved.repo_root, (base / "custom-repo").resolve())
            self.assertEqual(resolved.public_dir, (base / "custom-public").resolve())
            self.assertEqual(resolved.models_dir, (base / "custom-models").resolve())
            self.assertEqual(resolved.raw_dir, (base / "custom-raw").resolve())
            self.assertEqual(resolved.blend, (base / "Startup.blend").resolve())
            self.assertEqual(resolved.ta2_csv, (base / "TA2.csv").resolve())
            self.assertEqual(resolved.en_atlas, (base / "en-atlas.json").resolve())
            self.assertEqual(resolved.raw_female_atlas, (base / "fe-en.json").resolve())
            self.assertEqual(resolved.raw_female_chunks_dir, (base / "fe-chunks").resolve())
            self.assertEqual(resolved.male_atlas, (base / "custom-models" / "atlas.json").resolve())

    def test_no_hardcoded_personal_paths_and_valid_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for script_path in sorted(PIPELINE_DIR.glob("*.py")):
                py_compile.compile(
                    str(script_path),
                    cfile=str(Path(tmp) / f"{script_path.stem}.pyc"),
                    doraise=True,
                )
                if script_path.name == Path(__file__).name:
                    continue
                text = script_path.read_text(encoding="utf-8")
                for pattern in FORBIDDEN_PATH_PATTERNS:
                    self.assertIsNone(
                        pattern.search(text),
                        f"Forbidden path literal matching {pattern.pattern!r} found in {script_path.name}",
                    )

    def test_all_pipeline_scripts_import_cleanly_from_external_cwd(self) -> None:
        """Verify every pipeline script imports cleanly from outside repo root and respects env vars."""
        probe = r"""
import importlib.util
import json
import sys
import types
from pathlib import Path

# Stub optional external runtime dependencies (bpy, mathutils, numpy) so path wiring
# can be verified without Blender or heavy numerical packages installed.
for mod_name in ("bpy", "mathutils", "numpy"):
    if importlib.util.find_spec(mod_name) is None:
        stub = types.ModuleType(mod_name)
        if mod_name == "mathutils":
            stub.Vector = object
            stub.Matrix = object
        elif mod_name == "numpy":
            stub.ndarray = object
        sys.modules[mod_name] = stub

pipeline_dir = Path(sys.argv[1])
scripts = [
    ("build_complete_female_atlas.py", ["MODELS", "RAW_FE", "RAW_FEMALE_CHUNKS_DIR", "MA_ATLAS", "MA_EN", "TA2_CSV", "OUT_FE_ATLAS"]),
    ("build_extra_zanatomy_pack.py", ["BLEND", "ZH_ATLAS", "EN_ATLAS", "TA2_CSV", "LM_MALE", "LM_FEMALE", "OUT_EXTRA_GLB"]),
    ("build_female_kb.py", ["RAW_FE", "MA_ZH", "MA_EN", "TA2_CSV", "MODELS_DIR", "OUT_FE_ATLAS"]),
    ("build_landmarks_and_supplements.py", ["BLEND", "ZH_ATLAS", "EN_ATLAS", "TA2_CSV", "OUT_LANDMARKS", "OUT_GLB"]),
    ("build_trilingual_kb.py", ["ZH_ATLAS", "EN_ATLAS", "TA2_CSV", "OUT_KB"]),
    ("fix_bony_snapping.py", ["BLEND", "ZH_ATLAS", "EN_ATLAS", "TA2_CSV", "OUT_LANDMARKS", "MODELS_DIR"]),
    ("upgrade_pharynx_larynx.py", ["MODELS", "EN_ATLAS"]),
]

out = {}
for filename, attrs in scripts:
    mod_name = f"_probe_{filename[:-3]}"
    spec = importlib.util.spec_from_file_location(mod_name, pipeline_dir / filename)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    out[filename] = {attr: str(getattr(mod, attr)) for attr in attrs}

print(json.dumps(out))
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            models_dir = (tmp_root / "m").resolve()
            raw_dir = (tmp_root / "r").resolve()
            env = {
                **os.environ,
                "ANATOMY_MODELS_DIR": str(models_dir),
                "ANATOMY_RAW_DIR": str(raw_dir),
            }
            for key in (
                "ANATOMY_ROOT",
                "ANATOMY_REPO_ROOT",
                "ANATOMY_PUBLIC_DIR",
                "ANATOMY_BLEND_PATH",
                "ANATOMY_TA2_CSV",
                "ANATOMY_EN_ATLAS",
                "ANATOMY_RAW_FEMALE_ATLAS",
                "ANATOMY_RAW_FEMALE_CHUNKS",
            ):
                env.pop(key, None)

            proc = subprocess.run(
                [sys.executable, "-B", "-c", probe, str(PIPELINE_DIR)],
                cwd=str(tmp_root),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"Import probe failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            data = json.loads(proc.stdout)
            self.assertEqual(set(data.keys()), set(PIPELINE_SCRIPTS))
            self.assertEqual(Path(data["build_complete_female_atlas.py"]["MODELS"]), models_dir)
            self.assertEqual(Path(data["build_complete_female_atlas.py"]["RAW_FEMALE_CHUNKS_DIR"]), raw_dir / "female" / "chunks")
            self.assertEqual(Path(data["build_extra_zanatomy_pack.py"]["OUT_EXTRA_GLB"]), models_dir / "supplemental-extra.glb")
            self.assertEqual(Path(data["build_landmarks_and_supplements.py"]["OUT_GLB"]), models_dir / "supplemental-zanatomy.glb")
            self.assertEqual(Path(data["build_trilingual_kb.py"]["OUT_KB"]), models_dir / "medical-kb.json")
            self.assertEqual(Path(data["fix_bony_snapping.py"]["MODELS_DIR"]), models_dir)
            self.assertEqual(Path(data["upgrade_pharynx_larynx.py"]["EN_ATLAS"]), raw_dir / "human-atlas-en-atlas.json")


if __name__ == "__main__":
    unittest.main()
