"""Generate Train / Calib / Dev / Blind(8) parametric measuring-cup family assets.

Exports per cup:
  - <cup_id>.obj           (21 natively convex sub-parts: base + 16 hollow wall staves + spout + 3 handle bars)
  - <cup_id>_canonical.json (1024 canonical surface samples with triangle_id + barycentric coords + functional regions)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from m1_1.assets.cup_family_generator import CupSpec, generate_cup_asset


def sample_split_specs(cfg: Dict, split_name: str) -> List[CupSpec]:
    bounds = cfg["parameter_bounds"]
    split_cfg = cfg["splits"][split_name]
    specs: List[CupSpec] = []

    if "explicit_instances" in split_cfg:
        for item in split_cfg["explicit_instances"]:
            specs.append(
                CupSpec(
                    cup_id=item["id"],
                    split=split_name,
                    outer_diameter_m=float(item["outer_diameter_m"]),
                    height_m=float(item["height_m"]),
                    wall_thickness_m=float(item.get("wall_thickness_m", 0.007)),
                    handle_clear_width_m=float(item["handle_clear_width_m"]),
                    handle_clear_height_m=float(item["handle_clear_height_m"]),
                    handle_bar_thickness_m=float(item.get("handle_bar_thickness_m", 0.013)),
                    mass_kg=float(item["mass_kg"]),
                    com_z_offset_m=float(item["com_z_offset_m"]),
                    friction_coeff=float(item["friction_coeff"]),
                )
            )
        return specs

    rng = np.random.default_rng(int(cfg["seed"]) + int(split_cfg["seed_offset"]))
    count = int(split_cfg["count"])
    for idx in range(1, count + 1):
        specs.append(
            CupSpec(
                cup_id=f"{split_name}_{idx:02d}",
                split=split_name,
                outer_diameter_m=round(float(rng.uniform(*bounds["outer_diameter_m"])), 4),
                height_m=round(float(rng.uniform(*bounds["height_m"])), 4),
                wall_thickness_m=round(float(rng.uniform(*bounds["wall_thickness_m"])), 4),
                handle_clear_width_m=round(float(rng.uniform(*bounds["handle_clear_width_m"])), 4),
                handle_clear_height_m=round(float(rng.uniform(*bounds["handle_clear_height_m"])), 4),
                handle_bar_thickness_m=round(float(rng.uniform(*bounds["handle_bar_thickness_m"])), 4),
                mass_kg=round(float(rng.uniform(*bounds["mass_kg"])), 3),
                com_z_offset_m=round(float(rng.uniform(*bounds["com_z_offset_m"])), 4),
                friction_coeff=round(float(rng.uniform(*bounds["friction_coeff"])), 3),
            )
        )
    return specs


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate M1.1 measuring-cup family assets.")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/cup_family_splits.yaml")
    parser.add_argument("--out", type=Path, default=ROOT / "assets/generated_cups")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    n_samples = int(cfg.get("surface_sample_count", 1024))
    manifest: Dict[str, List[Dict]] = {}
    total = 0
    verified = 0

    for split_name in ("train", "calib", "dev", "blind"):
        specs = sample_split_specs(cfg, split_name)
        manifest[split_name] = []
        for idx, spec in enumerate(specs):
            meta = generate_cup_asset(
                spec=spec,
                out_dir=args.out,
                num_surface_samples=n_samples,
                rng_seed=int(cfg["seed"]) + idx,
            )
            total += 1
            if meta["hollow_clearance_verified"]:
                verified += 1
            manifest[split_name].append(
                {
                    "cup_id": spec.cup_id,
                    "convex_subparts": meta["convex_subpart_count"],
                    "hollow_verified": meta["hollow_clearance_verified"],
                    "handle_clear_box_m": meta["handle_clear_box_m"],
                    "region_sample_counts": meta["region_sample_counts"],
                }
            )

    manifest_path = args.out / "manifest.json"
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
    manifest_path.write_bytes(manifest_bytes)
    sha256 = hashlib.sha256(manifest_bytes).hexdigest()[:16]
    print(f"[OK] Generated {total} measuring cups ({verified}/{total} hollow+handle clearance verified).")
    print(f"[OK] Manifest written to: {manifest_path} (sha256={sha256})")
    for split_name, rows in manifest.items():
        print(f"  - {split_name:5s}: {len(rows):2d} cups (21 convex sub-parts each)")


if __name__ == "__main__":
    main()
