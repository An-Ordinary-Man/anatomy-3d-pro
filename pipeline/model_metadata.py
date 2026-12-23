"""Stable ID bindings shared by the standalone Python and Blender builders."""
import gzip
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent


def read_female_chunk(chunk, paths, *, download=False):
    """Prefer the configured source directory; support historical local .bin files."""
    raw = paths.raw_female_chunks_dir
    name = Path(urlsplit(chunk["url"]).path).name
    gz = Path(urlsplit(chunk.get("gzip") or name + ".gz").path).name
    if name in ("", "..") or gz in ("", ".."):
        raise ValueError("Invalid female chunk filename")
    payload = None
    for directory in (raw, paths.models_dir):
        plain = directory / name
        packed = directory / gz
        if plain.is_file():
            data = plain.read_bytes()
            break
        if packed.is_file():
            data = gzip.decompress(packed.read_bytes())
            break
    else:
        if not download:
            raise FileNotFoundError(f"Missing {raw / name} or {raw / gz} (ANATOMY_RAW_FEMALE_CHUNKS)")
        # Preserve the full-atlas builder's existing download fallback.
        url = "https://raw.githubusercontent.com/slorksmo/Human-Atlas/main/public/models/" + gz
        with urlopen(url, timeout=60) as response:
            payload = response.read()
        data = gzip.decompress(payload)
    if "bytes" in chunk and len(data) != chunk["bytes"]:
        raise ValueError(f"{name}: expected {chunk['bytes']} bytes, got {len(data)}")
    if payload is not None:
        raw.mkdir(parents=True, exist_ok=True)
        (raw / gz).write_bytes(payload)
    return data


def apply_cards(concepts, sex):
    """Use explicit concept-to-card membership; never infer relationships from names."""
    records = json.loads((HERE / "clinical_cards.json").read_text(encoding="utf-8"))
    cards = {}
    for record in records:
        for cid in record[sex]:
            if cid in cards:
                raise ValueError(f"Duplicate clinical card for {sex} {cid}")
            cards[cid] = record["med"]
    for cid, entry in concepts.items():
        entry.pop("links", None)
        if cid in cards:
            entry["med"] = cards[cid].copy()
        if "med" in entry:
            entry["med"].pop("bloodSupply", None)
            entry["med"].pop("innervation", None)
    return sum(bool(entry.get("med")) for entry in concepts.values())


def apply_neighbors(dataset, atlas, sex):
    """Resolve only mesh IDs present at this build stage, including supplements."""
    bindings = json.loads((HERE / "landmark_neighbors.json").read_text(encoding="utf-8"))[sex]
    available = {part["id"] for part in atlas["parts"]}
    available.update(part["id"] for part in dataset.get("supplements", []))
    for landmark in dataset["landmarks"]:
        prior = landmark.pop("neighbors", [])
        ids = bindings.get(landmark["id"], prior)
        targets = list(dict.fromkeys(t for t in ids if t in available))
        if targets:
            landmark["neighbors"] = targets


def apply_terms(parts, concepts):
    """Restore local names and mirror IDs absent from the upstream English atlas."""
    overrides = json.loads((HERE / "term_overrides.json").read_text(encoding="utf-8"))
    for key, entries in (("parts", parts), ("concepts", concepts)):
        for identifier, terms in overrides[key].items():
            if identifier in entries:
                entries[identifier].update(terms)


def full_female_landmarks(shared, mammary, positions):
    """Build from the shared mesh inventory, not the standalone HuBMAP export."""
    pelvic = json.loads((HERE / "female_pelvic_landmarks.json").read_text(encoding="utf-8"))
    for point in pelvic:
        point["pos"] = positions[point["id"]]
    specific = mammary + pelvic
    replaced = {point["id"] for point in specific} | {"LM_RECTOVESICAL_POUCH"}
    points = specific + [dict(point) for point in shared["landmarks"] if point["id"] not in replaced]
    curated = sum(bool(point.get("curated")) for point in points)
    return {
        **shared,
        "landmarks": points,
        "stats": {
            **shared["stats"],
            "curatedLandmarks": curated,
            "zaLandmarks": len(points) - curated,
            "totalLandmarks": len(points),
            "supplementalMeshes": len(shared["supplements"]),
        },
    }


def preserve_other_packs(previous, landmarks, supplements):
    """The base Blender pass must not delete records owned by other passes."""
    landmark_ids = {row["id"] for row in landmarks}
    landmarks.extend(row for row in previous["landmarks"]
                     if row.get("curated") and row["id"] not in landmark_ids)
    fresh = {row["id"]: row for row in supplements}
    merged = []
    for old in previous["supplements"]:
        if old.get("pack"):
            # The organs and base files both contain the anterior ethmoidal arteries.
            # Keep the owner and transform selected by the existing metadata.
            fresh.pop(old["id"], None)
            merged.append(old)
        elif old["id"] in fresh:
            merged.append(fresh.pop(old["id"]))
    supplements[:] = merged + list(fresh.values())


def apply_supplement_overrides(rows):
    """Keep post-export classification and label corrections keyed by stable mesh ID."""
    overrides = json.loads((HERE / "supplement_overrides.json").read_text(encoding="utf-8"))
    for row in rows:
        row.update(overrides.get(row["id"], {}))
