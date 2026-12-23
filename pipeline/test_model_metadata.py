"""Regression coverage for the v1.3 model pipeline. No Blender required."""
import gzip
import importlib.util
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from model_metadata import (apply_cards, apply_neighbors, apply_supplement_overrides, apply_terms,
                            full_female_landmarks, preserve_other_packs, read_female_chunk)
from paths import resolve_paths


def model(name, sex):
    suffix = "-female" if sex == "female" else ""
    src = HERE.parent / "public" / "models" / (name + suffix + ".json")
    return json.loads(src.read_text(encoding="utf-8"))


class ChunkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = resolve_paths(env={
            "ANATOMY_RAW_FEMALE_CHUNKS": str(Path(tmp.name) / "input"),
            "ANATOMY_MODELS_DIR": str(Path(tmp.name) / "output"),
        })
        self.paths.raw_female_chunks_dir.mkdir()
        self.paths.models_dir.mkdir()
        self.chunk = {"url": "/models/part.bin", "gzip": "/models/part.bin.gz", "bytes": 12}
        self.payload = struct.pack("<fff", 1, 2, 3)

    def test_custom_raw_gzip_takes_priority_over_output(self):
        (self.paths.models_dir / "part.bin").write_bytes(bytes(12))
        (self.paths.raw_female_chunks_dir / "part.bin.gz").write_bytes(gzip.compress(self.payload))
        self.assertEqual(read_female_chunk(self.chunk, self.paths), self.payload)

    def test_uncompressed_and_missing_or_incomplete(self):
        with self.assertRaises(FileNotFoundError):
            read_female_chunk(self.chunk, self.paths)
        raw = self.paths.raw_female_chunks_dir / "part.bin"
        raw.write_bytes(self.payload)
        self.assertEqual(read_female_chunk(self.chunk, self.paths), self.payload)
        raw.write_bytes(bytes(4))
        with self.assertRaises(ValueError):
            read_female_chunk(self.chunk, self.paths)

    def test_legacy_output_directory_fallback(self):
        (self.paths.models_dir / "part.bin").write_bytes(self.payload)
        self.assertEqual(read_female_chunk(self.chunk, self.paths), self.payload)

    def test_real_vertex_reader(self):
        if not importlib.util.find_spec("numpy"):
            self.skipTest("NumPy not installed")
        import build_female_kb
        (self.paths.raw_female_chunks_dir / "part.bin.gz").write_bytes(gzip.compress(self.payload))
        atlas = {"chunks": [self.chunk], "parts": [
            {"chunk": 0, "positions": 0, "system": "skeletal", "vertexCount": 1}
        ]}
        with patch.object(build_female_kb, "PATHS", self.paths):
            self.assertEqual(build_female_kb.load_female_skeletal_verts(atlas).tolist(), [[1, 2, 3]])


class BindingTests(unittest.TestCase):
    def test_cards_and_terms_match_release_by_id(self):
        for sex in ("male", "female"):
            kb = model("medical-kb", sex)
            concepts = {cid: {"en": "same name", "links": {"nerves": ["bad"]}}
                        for cid in kb["concepts"]}
            count = apply_cards(concepts, sex)
            self.assertEqual(count, kb["stats"]["clinicalConcepts"])
            for cid, entry in concepts.items():
                self.assertNotIn("links", entry)
                self.assertEqual(entry.get("med"), kb["concepts"][cid].get("med"), cid)
            parts = {"FJ1343M": {}, "FJ1398": {}, "FJ1481": {}}
            apply_terms(parts, concepts)
            self.assertEqual(parts["FJ1343M"]["en"], kb["parts"]["FJ1343M"]["en"])
            for pid in ("FJ1398", "FJ1481"):
                self.assertEqual(parts[pid]["zh"], kb["parts"][pid]["zh"])
            self.assertNotEqual(parts["FJ1398"]["zh"], parts["FJ1481"]["zh"])

    def test_unknown_id_has_no_derived_links(self):
        concepts = {"other": {"en": "left kidney", "links": {"muscles": ["foo"]},
                              "med": {"innervation": "old", "bloodSupply": "old", "action": "keep"}}}
        apply_cards(concepts, "female")
        self.assertEqual(concepts["other"]["med"], {"action": "keep"})
        self.assertNotIn("links", concepts["other"])

    def test_landmark_neighbors_round_trip(self):
        for sex in ("male", "female"):
            data = model("landmarks", sex)
            expected = {x["id"]: x.pop("neighbors", []) for x in data["landmarks"]}
            for x in data["landmarks"]:
                x["neighbors"] = ["FMA7205", "左肾"]
            apply_neighbors(data, model("atlas", sex), sex)
            self.assertEqual({x["id"]: x.get("neighbors", []) for x in data["landmarks"]}, expected)

    def test_female_shared_meshes_and_pelvic_replacements(self):
        src = model("landmarks", "male")
        reference = model("landmarks", "female")
        mammary = [x for x in reference["landmarks"] if x["id"] in
                   {"FLM_RETROMAMMARY_SPACE", "FLM_AXILLARY_TAIL_SPENCE"}]
        positions = {x["id"]: x["pos"] for x in reference["landmarks"]}
        result = full_female_landmarks(src, mammary, positions)
        apply_neighbors(result, model("atlas", "female"), "female")
        for key in ("landmarks", "supplements"):
            self.assertEqual(result[key], reference[key])
        self.assertEqual(result["stats"]["supplementalMeshes"], len(result["supplements"]))

    def test_extension_ownership_and_local_overrides(self):
        previous = {"landmarks": [], "supplements": [{"id": "same", "pack": "organs"}]}
        meshes = [{"id": "same"}, {"id": "SUP_Palmar_aponeurosis_l", "system": "connective"}]
        apply_supplement_overrides(meshes)
        preserve_other_packs(previous, [], meshes)
        self.assertEqual(len(meshes), 2)
        self.assertEqual(meshes[0]["pack"], "organs")
        self.assertEqual(meshes[1]["system"], "fascia")

    def test_base_pass_preserves_extension_packs(self):
        data = model("landmarks", "male")
        points = [dict(data["landmarks"][0])]
        base = [x for x in data["supplements"] if not x.get("pack")]
        preserve_other_packs(data, points, base)
        self.assertEqual(base, data["supplements"])
        self.assertEqual(points, [x for x in data["landmarks"] if x.get("curated")])


if __name__ == "__main__":
    unittest.main()
