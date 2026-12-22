#!/usr/bin/env python3
"""
Portable path resolution for anatomy-3d-pro data pipeline scripts.

Works out-of-the-box with both:
  1. Standard repository clone layout:
       <repo>/public/models/
       <repo>/assets/raw/
  2. Sibling workspace layout (backward-compatible with <workspace>/web + <workspace>/assets/raw):
       <workspace>/<repo>/public/models/
       <workspace>/assets/raw/

All locations can be overridden via environment variables so scripts work identically
across Linux, macOS, Windows, and `blender --background --python ...`.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True)
class PipelinePaths:
    repo_root: Path
    public_dir: Path
    models_dir: Path
    raw_dir: Path
    blend: Path
    ta2_csv: Path
    en_atlas: Path
    raw_female_atlas: Path
    raw_female_chunks_dir: Path
    male_atlas: Path
    male_kb: Path
    male_landmarks: Path
    female_atlas: Path
    female_kb: Path
    female_landmarks: Path
    female_native_bin: Path
    female_native_gz: Path
    supplemental_zanatomy_glb: Path
    supplemental_extra_glb: Path


def _env_path(env: Mapping[str, str], name: str) -> Path | None:
    raw = env.get(name, "").strip()
    return Path(raw).expanduser().resolve() if raw else None


def resolve_paths(
    env: Mapping[str, str] | None = None,
    repo_root: Path | str | None = None,
) -> PipelinePaths:
    """Resolve all pipeline input/output paths from repo location and environment variables."""
    env_map = os.environ if env is None else env
    resolved_repo = (
        Path(repo_root).expanduser().resolve()
        if repo_root is not None
        else (_env_path(env_map, "ANATOMY_REPO_ROOT") or Path(__file__).resolve().parent.parent)
    )
    base_root = _env_path(env_map, "ANATOMY_ROOT")

    public_dir = _env_path(env_map, "ANATOMY_PUBLIC_DIR")
    if public_dir is None:
        if base_root is not None:
            if (base_root / "public").exists():
                public_dir = base_root / "public"
            elif (base_root / "web" / "public").exists():
                public_dir = base_root / "web" / "public"
            else:
                public_dir = base_root / "public"
        else:
            public_dir = resolved_repo / "public"

    models_dir = _env_path(env_map, "ANATOMY_MODELS_DIR") or (public_dir / "models")

    raw_dir = _env_path(env_map, "ANATOMY_RAW_DIR")
    if raw_dir is None:
        if base_root is not None:
            raw_dir = base_root / "assets" / "raw"
        elif (resolved_repo / "assets" / "raw").exists():
            raw_dir = resolved_repo / "assets" / "raw"
        elif (resolved_repo.parent / "assets" / "raw").exists():
            raw_dir = resolved_repo.parent / "assets" / "raw"
        else:
            raw_dir = resolved_repo / "assets" / "raw"

    blend = _env_path(env_map, "ANATOMY_BLEND_PATH") or (
        raw_dir / "z-anatomy" / "extracted" / "Z-Anatomy" / "Startup.blend"
    )
    ta2_csv = _env_path(env_map, "ANATOMY_TA2_CSV") or (raw_dir / "z-anatomy" / "TA2.csv")
    en_atlas = _env_path(env_map, "ANATOMY_EN_ATLAS") or (raw_dir / "human-atlas-en-atlas.json")
    raw_female_atlas = _env_path(env_map, "ANATOMY_RAW_FEMALE_ATLAS") or (
        raw_dir / "female" / "atlas-female-en.json"
    )
    raw_female_chunks_dir = _env_path(env_map, "ANATOMY_RAW_FEMALE_CHUNKS") or (
        raw_dir / "female" / "chunks"
    )

    return PipelinePaths(
        repo_root=resolved_repo,
        public_dir=public_dir,
        models_dir=models_dir,
        raw_dir=raw_dir,
        blend=blend,
        ta2_csv=ta2_csv,
        en_atlas=en_atlas,
        raw_female_atlas=raw_female_atlas,
        raw_female_chunks_dir=raw_female_chunks_dir,
        male_atlas=models_dir / "atlas.json",
        male_kb=models_dir / "medical-kb.json",
        male_landmarks=models_dir / "landmarks.json",
        female_atlas=models_dir / "atlas-female.json",
        female_kb=models_dir / "medical-kb-female.json",
        female_landmarks=models_dir / "landmarks-female.json",
        female_native_bin=models_dir / "female-native.bin",
        female_native_gz=models_dir / "female-native.bin.gz",
        supplemental_zanatomy_glb=models_dir / "supplemental-zanatomy.glb",
        supplemental_extra_glb=models_dir / "supplemental-extra.glb",
    )


PATHS = resolve_paths()

REPO_ROOT = PATHS.repo_root
PUBLIC_DIR = PATHS.public_dir
MODELS_DIR = PATHS.models_dir
RAW_DIR = PATHS.raw_dir
BLEND = PATHS.blend
TA2_CSV = PATHS.ta2_csv
EN_ATLAS = PATHS.en_atlas
RAW_FEMALE_ATLAS = PATHS.raw_female_atlas
RAW_FEMALE_CHUNKS_DIR = PATHS.raw_female_chunks_dir
MALE_ATLAS = PATHS.male_atlas
MALE_KB = PATHS.male_kb
MALE_LANDMARKS = PATHS.male_landmarks
FEMALE_ATLAS = PATHS.female_atlas
FEMALE_KB = PATHS.female_kb
FEMALE_LANDMARKS = PATHS.female_landmarks
FEMALE_NATIVE_BIN = PATHS.female_native_bin
FEMALE_NATIVE_GZ = PATHS.female_native_gz
SUPPLEMENTAL_ZANATOMY_GLB = PATHS.supplemental_zanatomy_glb
SUPPLEMENTAL_EXTRA_GLB = PATHS.supplemental_extra_glb
