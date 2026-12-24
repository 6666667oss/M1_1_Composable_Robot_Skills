"""Export all generated M1.1 measuring-cup OBJs + floating parallel-jaw test rig to OpenUSD (.usd).

Run inside Isaac Lab v3.1 environment on Ubuntu:
    cd ~/workspace/IsaacLab
    uv run --extra ov python ~/workspace/M1_1_Composable_Robot_Skills/scripts/export_cups_usd.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from m1_1.assets.cup_usd_exporter import export_all_cups
from m1_1.assets.gripper_rig_usd import build_parallel_jaw_rig_usd


def main() -> None:
    parser = argparse.ArgumentParser(description="Export M1.1 cups and test rig to PhysX OpenUSD.")
    parser.add_argument("--assets_root", type=Path, default=ROOT / "assets/generated_cups")
    parser.add_argument("--torsional_patch_radius_m", type=float, default=0.0085)
    parser.add_argument("--pad_friction", type=float, default=0.65)
    args = parser.parse_args()

    n_cups = export_all_cups(args.assets_root, torsional_patch_radius_m=args.torsional_patch_radius_m)
    rig_usd = build_parallel_jaw_rig_usd(
        args.assets_root / "rigs/parallel_jaw_rig.usd",
        pad_friction=args.pad_friction,
        torsional_patch_radius_m=args.torsional_patch_radius_m,
        pad_height_z_m=0.016,
        pad_width_perp_m=0.012,
        pad_thickness_m=0.008,
    )
    print(f"[OK] Exported {n_cups} multi-part convex cup USDs under {args.assets_root}")
    print(f"[OK] Exported parallel-jaw test rig USD: {rig_usd}")


if __name__ == "__main__":
    main()
