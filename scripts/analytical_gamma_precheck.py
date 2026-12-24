"""Zero-Sim Analytical Physics Window Precheck for Scheme γ (Week 1 Day 2-3 Gate).

Tests across all 8 Blind measuring cups whether there exists a physically realistic,
non-hacky parameter window (grip force F_N, soft-finger patch radius r_p, lateral accel a_y,
pitch angular accel alpha_y) where:
  - Version C (slow lateral move + fast Y-tip): Handle A SUCCEEDS & Body B FAILS (A > B)
  - Version D (fast lateral move + slow Y-tip): Body B SUCCEEDS & Handle A FAILS (B > A)

Run BEFORE launching Isaac Lab sweeps so Dec 24-26 GPU experiments start right inside the sweet spot!
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from m1_1.physics.directional_wrench import (
    CupInertialParams,
    evaluate_gamma_2x2_for_cup,
    evaluate_gamma_xy_2x2_for_cup,
)


def load_blind_cups(cup_cfg_path: Path) -> List[CupInertialParams]:
    cfg = yaml.safe_load(cup_cfg_path.read_text(encoding="utf-8"))
    cups: List[CupInertialParams] = []
    for item in cfg["splits"]["blind"]["explicit_instances"]:
        cups.append(
            CupInertialParams(
                cup_id=item["id"],
                outer_diameter_m=float(item["outer_diameter_m"]),
                height_m=float(item["height_m"]),
                handle_clear_width_m=float(item["handle_clear_width_m"]),
                mass_kg=float(item["mass_kg"]),
                com_z_offset_m=float(item["com_z_offset_m"]),
                friction_coeff=float(item["friction_coeff"]),
            )
        )
    return cups


def main() -> None:
    parser = argparse.ArgumentParser(description="Analytical precheck for Scheme γ 2x2 reversal window.")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/week1_gamma_alpha_probe.yaml")
    parser.add_argument("--cups", type=Path, default=ROOT / "configs/cup_family_splits.yaml")
    args = parser.parse_args()

    probe_cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    blind_cups = load_blind_cups(args.cups)
    grid = probe_cfg["scheme_gamma_single_arm"]["sweep_grid"]

    print("=== Scheme γ-XY Analytical Soft-Finger Limit-Surface Sweep (8 Blind Cups) ===")
    print("Path: IDENTICAL upright L-path (move +X -> move +Y -> gentle tip); swap ONLY fast-X/slow-Y vs slow-X/fast-Y!")
    print("Goal: AC=PASS, AD=FAIL, BC=FAIL, BD=PASS (strict double-reversal on IDENTICAL geometric path!)\n")

    best_hits = []
    for f_n in grid["grip_force_n"]:
        for r_p in probe_cfg["sim_physics"]["torsional_patch_radius_sweep_m"]:
            for a_fast in grid["fast_move_accel_mps2"]:
                pass_count = 0
                min_sep = 1e9
                for cup in blind_cups:
                    res = evaluate_gamma_xy_2x2_for_cup(
                        cup=cup,
                        grip_force_n=float(f_n),
                        patch_radius_m=float(r_p),
                        grasp_z_m=0.030,
                        slow_accel_mps2=0.8,
                        fast_accel_mps2=float(a_fast),
                    )
                    is_strict_reversal = (
                        res["AC"][0] and (not res["AD"][0]) and (not res["BC"][0]) and res["BD"][0]
                    )
                    if is_strict_reversal:
                        pass_count += 1
                        sep = min(res["AC"][1] - res["AD"][1], res["BD"][1] - res["BC"][1])
                        min_sep = min(min_sep, sep)
                if pass_count >= 5:
                    best_hits.append((pass_count, min_sep, f_n, r_p, a_fast))

    best_hits.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if not best_hits:
        print("[WARN] No strict 2x2 window found in default sweep grid!")
        return

    print(f"Found {len(best_hits)} parameter settings with >= 5/8 blind cups exhibiting strict 2x2 reversal.")
    print("Top 5 candidate Isaac Lab operating points (for Dec 24-26 physical verification):\n")
    print(f"{'Cups':>6} | {'MinMarginSep':>12} | {'F_N (N)':>8} | {'r_p (mm)':>8} | {'a_fast (m/s^2)':>14}")
    print("-" * 60)
    for row in best_hits[:5]:
        cnt, sep, f_n, r_p, a_fast = row
        print(f"{cnt:>4}/8 | {sep:>12.3f} | {f_n:>8.1f} | {r_p*1000:>8.1f} | {a_fast:>14.1f}")

    _, _, f_n, r_p, a_fast = best_hits[0]
    print(f"\nPer-cup wrench margin breakdown (λ* - 1; >=0 feasible, <0 slip/twist) at top setting:")
    print(f"{'Cup ID':<10} | {'AC (Handle+C)':>14} | {'AD (Handle+D)':>14} | {'BC (Body+C)':>14} | {'BD (Body+D)':>14} | {'Reversal?'}")
    print("-" * 86)
    for cup in blind_cups:
        res = evaluate_gamma_xy_2x2_for_cup(
            cup=cup,
            grip_force_n=float(f_n),
            patch_radius_m=float(r_p),
            grasp_z_m=0.030,
            slow_accel_mps2=0.8,
            fast_accel_mps2=float(a_fast),
        )
        ok = res["AC"][0] and (not res["AD"][0]) and (not res["BC"][0]) and res["BD"][0]
        fmt = lambda pair: f"{'PASS' if pair[0] else 'FAIL'} ({pair[1]:+.2f})"
        print(
            f"{cup.cup_id:<10} | {fmt(res['AC']):>14} | {fmt(res['AD']):>14} | "
            f"{fmt(res['BC']):>14} | {fmt(res['BD']):>14} | {'YES' if ok else 'no'}"
        )


if __name__ == "__main__":
    main()
