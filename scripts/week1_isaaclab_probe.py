"""Week 1 Isaac Lab v3.1 GPU-Parallel Physics Verification Skeleton (Dec 24-26 Gate).

Run on Ubuntu (RTX 5090 / L40 / H100 / A800) inside Isaac Lab v3.1 `uv` environment:
    uv run --extra ov python scripts/week1_isaaclab_probe.py --mode gamma_sweep --num_envs 256

Hardware-agnostic by design: loads robot kinematics from configs/embodiments/*.yaml
and logs unified HandoffState (both Oracle z and simulated Observable z_hat).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from m1_1.interfaces import HandoffProtocol, PlaceholderParallelAdapter


def verify_isaaclab_runtime() -> bool:
    """Check whether Isaac Lab v3.1 runtime + ContactSensor APIs are importable."""
    try:
        import isaaclab  # type: ignore  # noqa: F401
        from isaaclab.sensors import ContactSensorCfg  # type: ignore

        print("[OK] Isaac Lab runtime detected.")
        # Verify v3.1 ContactSensor contact-point tracking field exists
        has_track_pts = hasattr(ContactSensorCfg, "track_contact_points") or "track_contact_points" in getattr(
            ContactSensorCfg, "__annotations__", {}
        )
        print(f"[INFO] ContactSensorCfg.track_contact_points available: {has_track_pts}")
        return True
    except ImportError as exc:
        print(f"[INFO] Isaac Lab is not installed in this Python env ({exc}).")
        print("       Run this script inside your Ubuntu Isaac Lab v3.1 environment (see docs/SETUP_DUALBOOT_AND_CLUSTER.md).")
        return False


def build_week1_experiment_plan(probe_cfg: dict, embodiment_cfg_path: Path, mode: str) -> dict:
    adapter = PlaceholderParallelAdapter.from_yaml(embodiment_cfg_path)
    protocol = HandoffProtocol(
        protocol_id="inherited_hold_v1" if adapter.arm_count == 1 else "bimanual_load_transfer_v1",
        transfer_ownership=(adapter.arm_count > 1),
    )
    return {
        "mode": mode,
        "embodiment_id": adapter.embodiment_id,
        "embodiment_type": adapter.embodiment_type,
        "arm_count": adapter.arm_count,
        "protocol": protocol.protocol_id,
        "physics_dt_s": probe_cfg["sim_physics"]["dt_s"],
        "contact_checks_required": [
            "Visualize convex-decomposed cup collider (21 sub-parts; verify hollow cavity & open handle loop)",
            "Verify NO fixed-joint welding between gripper pads and cup during hold/move/tip",
            "Verify NO wrist pose reset at predecessor->successor handoff boundary",
            "Log BOTH Oracle z (PhysX ContactSensor) and Observable z_hat (FK soft-lock + simulated depth noise)",
        ],
        "dec26_decision_rule": (
            "If Scheme gamma yields >= 25 pp opposite-sign reversal across >= 6/8 cups with realistic "
            "friction (0.50-0.70) and zero-hack patch radius -> promote gamma to single-arm flagship; "
            "otherwise promote Scheme alpha (unified caddy+hook station) immediately."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Week 1 Isaac Lab v3.1 Physics & Reversal Probe")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/week1_gamma_alpha_probe.yaml")
    parser.add_argument(
        "--embodiment",
        type=Path,
        default=ROOT / "configs/embodiments/franka_single_placeholder.yaml",
    )
    parser.add_argument(
        "--mode",
        choices=["contact_sanity", "gamma_sweep", "alpha_station", "bimanual_release_sweep"],
        default="gamma_sweep",
    )
    parser.add_argument("--num_envs", type=int, default=256)
    parser.add_argument("--dry_run", action="store_true", help="Print validated probe plan without launching Isaac Sim")
    args = parser.parse_args()

    probe_cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    plan = build_week1_experiment_plan(probe_cfg, args.embodiment, args.mode)
    print(json.dumps(plan, indent=2, ensure_ascii=False))

    if args.dry_run:
        return

    if not verify_isaaclab_runtime():
        sys.exit(0)

    # Next step inside Ubuntu Isaac Lab v3.1:
    # 1. Import AppLauncher & launch headless/livestream app
    # 2. Spawn parametric OBJ->USD cup assets from assets/generated_cups/dev/ (NEVER Blind during dev!)
    # 3. Attach ContactSensorCfg(prim_path=".../cup", track_contact_points=True, filter_prim_paths_expr=[...])
    # 4. Execute A (grasp_handle) & B (grasp_body) hold stability + C/D time-parameterized trajectories
    # 5. Dump per-episode HandoffState JSONL (Oracle + Observable) to outputs/week1_<mode>.jsonl
    print(f"[READY] Environment verified. Ready to launch {args.num_envs} parallel envs for mode={args.mode}.")


if __name__ == "__main__":
    main()
