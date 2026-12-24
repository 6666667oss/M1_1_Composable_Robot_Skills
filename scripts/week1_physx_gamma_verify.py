"""Week 1 Day 3 Real GPU PhysX 6.2 Verification: Hold Stability + Scheme γ-XY 2×2 Reversal!

Runs ONLY on `dev` cups (NEVER touches `blind` cups until Jan 12!).
Tests ALL 4 cells in parallel on the RTX 5090 using kit-less Isaac Lab v3.1 (OvPhysxCfg):
  - Predecessor A: grasp_handle (pads clamp handle vertical bar along +X/-X, yaw = 0 deg)
  - Predecessor B: grasp_body   (pads clamp cup wall along +Y/-Y, yaw = 90 deg)
  - Version C: IDENTICAL upright L-path (move +X -> move +Y) with FAST +X / SLOW +Y
  - Version D: IDENTICAL upright L-path (move +X -> move +Y) with SLOW +X / FAST +Y
  - ZERO fixed-joint welding, real opposing pad force limit F_N, real ContactSensor readout!

Usage (inside ~/workspace/IsaacLab):
    uv run --extra ov python ~/workspace/M1_1_Composable_Robot_Skills/scripts/week1_physx_gamma_verify.py \
        --headless --cup_id dev_01 --grip_force 12.0 --a_fast 6.5
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from isaaclab_ov.physics import OvPhysxCfg

from isaaclab.app import add_launcher_args, launch_simulation
from isaaclab.scene import InteractiveScene, InteractiveSceneCfg
from isaaclab.utils import configclass, instantiate

parser = argparse.ArgumentParser(description="M1.1 Week 1 GPU PhysX 6.2 Scheme γ-XY Verification")
parser.add_argument("--cup_id", type=str, default="dev_01", help="Dev cup ID (strictly dev_* during Week 1!)")
parser.add_argument("--grip_force", type=float, default=12.0, help="Opposing jaw pad max clamping force F_N [N]")
parser.add_argument("--a_fast", type=float, default=6.5, help="Fast segment peak acceleration [m/s^2]")
parser.add_argument("--a_slow", type=float, default=0.8, help="Slow segment peak acceleration [m/s^2]")
parser.add_argument("--move_dist", type=float, default=0.22, help="Displacement along each L-path axis [m]")
parser.add_argument("--grasp_z_offset", type=float, default=0.025, help="Grasp height above cup geometric center [m]")
parser.add_argument("--repeats", type=int, default=4, help="Parallel repeats per cell (total envs = 4 * repeats)")
parser.add_argument("--out_json", type=Path, default=None, help="Optional JSON path to dump quantitative results")
add_launcher_args(parser)
parser.set_defaults(visualizer=[])
args_cli = parser.parse_args()

import torch
import isaaclab.sim as sim_utils
from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets import Articulation, ArticulationCfg, AssetBaseCfg, RigidObject, RigidObjectCfg
from isaaclab.sensors import ContactSensor, ContactSensorCfg
from isaaclab.sim import SimulationContext


def _trap_profile_pos(t: float, dist: float, a_peak: float) -> float:
    """Bang-bang symmetric triangular/trapezoidal 1D displacement of `dist` with accel `±a_peak`."""
    # Triangular profile takes T = 2 * sqrt(dist / a_peak)
    t_half = math.sqrt(dist / max(a_peak, 1e-3))
    t_total = 2.0 * t_half
    if t <= 0.0:
        return 0.0
    if t >= t_total:
        return dist
    if t <= t_half:
        return 0.5 * a_peak * (t * t)
    dt_rem = t_total - t
    return dist - 0.5 * a_peak * (dt_rem * dt_rem)


def _quat_angle_deg(q1: torch.Tensor, q2: torch.Tensor) -> torch.Tensor:
    """Angle in degrees between unit quaternions [..., 4] (w, x, y, z)."""
    dot = torch.clamp(torch.abs(torch.sum(q1 * q2, dim=-1)), 0.0, 1.0)
    return torch.rad2deg(2.0 * torch.acos(dot))


def main() -> None:
    if not args_cli.cup_id.startswith("dev_"):
        raise ValueError(f"STRICT BLIND ISOLATION: Week 1 probe only allows dev_* cups, got {args_cli.cup_id}!")

    assets_root = ROOT / "assets/generated_cups"
    cup_dir = assets_root / "dev" / args_cli.cup_id
    cup_usd = cup_dir / f"{args_cli.cup_id}.usd"
    cup_meta = json.loads((cup_dir / f"{args_cli.cup_id}_canonical.json").read_text(encoding="utf-8"))
    rig_usd = assets_root / "rigs/parallel_jaw_rig.usd"

    if not cup_usd.exists() or not rig_usd.exists():
        raise FileNotFoundError(f"Missing USD assets ({cup_usd} or {rig_usd}). Run scripts/export_cups_usd.py first!")

    spec = cup_meta["spec"]
    r_out = 0.5 * float(spec["outer_diameter_m"])
    handle_bar_x = r_out + float(spec["handle_clear_width_m"]) + 0.5 * float(spec["handle_bar_thickness_m"])
    handle_bar_half_t = 0.5 * float(spec["handle_bar_thickness_m"])
    cup_h = float(spec["height_m"])

    # 4 cells (0=AC, 1=AD, 2=BC, 3=BD) x repeats
    num_envs = 4 * args_cli.repeats
    cup_init_z = 0.40  # Suspended start after closing pads (no floor interference!)

    @configclass
    class GammaProbeSceneCfg(InteractiveSceneCfg):
        ground = AssetBaseCfg(
            prim_path="/World/defaultGroundPlane",
            spawn=sim_utils.GroundPlaneCfg(),
        )
        dome_light = AssetBaseCfg(
            prim_path="/World/Light",
            spawn=sim_utils.DomeLightCfg(intensity=2000.0, color=(0.8, 0.8, 0.8)),
        )
        cup = RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/Cup",
            spawn=sim_utils.UsdFileCfg(usd_path=str(cup_usd), activate_contact_sensors=True),
            init_state=RigidObjectCfg.InitialStateCfg(pos=(0.0, 0.0, cup_init_z)),
        )
        rig = ArticulationCfg(
            prim_path="{ENV_REGEX_NS}/Rig",
            spawn=sim_utils.UsdFileCfg(usd_path=str(rig_usd), activate_contact_sensors=True),
            init_state=ArticulationCfg.InitialStateCfg(pos=(0.0, 0.0, 0.0)),
            actuators={
                "carriage": ImplicitActuatorCfg(
                    joint_names_expr=["slide_.*", "yaw_z", "pitch_y"],
                    stiffness=40000.0,
                    damping=1200.0,
                    joint_effort_limit=5000.0,
                ),
                "jaws": ImplicitActuatorCfg(
                    joint_names_expr=["jaw_.*"],
                    stiffness=2000.0,
                    damping=40.0,
                    joint_effort_limit=float(args_cli.grip_force),
                ),
            },
        )
        cup_contact = ContactSensorCfg(
            prim_path="{ENV_REGEX_NS}/Cup",
            update_period=0.0,
            track_contact_points=True,
            track_friction_forces=True,
            max_contact_data_count_per_prim=16,
            filter_prim_paths_expr=["{ENV_REGEX_NS}/Rig/pad_pos", "{ENV_REGEX_NS}/Rig/pad_neg"],
        )

    sim_dt = 0.0025  # 400 Hz fine physics step for high-fidelity torsional friction
    sim_cfg = sim_utils.SimulationCfg(
        dt=sim_dt,
        device="cuda:0",
        physics=OvPhysxCfg(),
    )
    scene_cfg = GammaProbeSceneCfg(num_envs=num_envs, env_spacing=1.5)

    with launch_simulation(SimpleNamespace(sim=sim_cfg, scene=scene_cfg), args_cli):
        sim = SimulationContext(sim_cfg)
        scene = InteractiveScene(scene_cfg)
        sim.reset()

        cup: RigidObject = scene["cup"]
        rig: Articulation = scene["rig"]
        contact_sensor: ContactSensor = scene["cup_contact"]

        jnames = list(rig.joint_names)
        idx = {name: jnames.index(name) for name in jnames}
        print(f"[INFO] Rig joints: {jnames}")
        print(f"[INFO] Cup={args_cli.cup_id} (m={spec['mass_kg']}kg, mu={spec['friction_coeff']}, D={spec['outer_diameter_m']*1000:.1f}mm, hw={spec['handle_clear_width_m']*1000:.1f}mm)")

        device = sim.device
        env_origins = scene.env_origins  # (N, 3)

        # Assign cell per env: 0=AC (handle, fastX), 1=AD (handle, fastY), 2=BC (body, fastX), 3=BD (body, fastY)
        cell_ids = torch.arange(num_envs, device=device) % 4
        is_handle = (cell_ids == 0) | (cell_ids == 1)
        is_version_c = (cell_ids == 0) | (cell_ids == 2)

        # Grasp centers in cup frame:
        #   Handle A: safely inside handle vertical bar (never hits top strut on short cups!)
        #   Body B:   upper-mid cup wall cleanly above bottom-weighted CoM
        handle_hh = min(float(spec["handle_clear_height_m"]), cup_h - 2.0 * float(spec["handle_bar_thickness_m"]) - 0.012)
        handle_grasp_z = cup_init_z + 0.004 + min(args_cli.grasp_z_offset, 0.30 * handle_hh)
        body_grasp_z = cup_init_z + min(args_cli.grasp_z_offset, 0.32 * cup_h)
        init_rig_x = torch.where(is_handle, torch.full((num_envs,), handle_bar_x, device=device), torch.zeros(num_envs, device=device))
        init_rig_y = torch.zeros(num_envs, device=device)
        init_rig_z = torch.where(is_handle, torch.full((num_envs,), handle_grasp_z, device=device), torch.full((num_envs,), body_grasp_z, device=device))
        init_yaw = torch.where(is_handle, torch.zeros(num_envs, device=device), torch.full((num_envs,), 0.5 * math.pi, device=device))

        # Open pad gap slightly wider than handle bar or cup diameter before clamping
        open_half_gap = torch.where(
            is_handle,
            torch.full((num_envs,), handle_bar_half_t + 0.008, device=device),
            torch.full((num_envs,), r_out + 0.008, device=device),
        )
        # Closed target penetrates slightly so PD drive saturates cleanly at effort_limit_sim = grip_force!
        close_half_gap = torch.where(
            is_handle,
            torch.full((num_envs,), max(0.0, handle_bar_half_t - 0.010), device=device),
            torch.full((num_envs,), max(0.0, r_out - 0.012), device=device),
        )

        # Initialize cup pose & rig joint positions
        cup_pose = cup.data.default_root_pose.torch.clone()
        cup_pose[:, :3] = env_origins + torch.tensor([0.0, 0.0, cup_init_z], device=device)
        cup_vel = torch.zeros_like(cup.data.default_root_vel.torch)
        cup.write_root_pose_to_sim_index(root_pose=cup_pose)
        cup.write_root_velocity_to_sim_index(root_velocity=cup_vel)

        q_init = torch.zeros((num_envs, len(jnames)), device=device)
        q_init[:, idx["slide_x"]] = init_rig_x
        q_init[:, idx["slide_y"]] = init_rig_y
        q_init[:, idx["slide_z"]] = init_rig_z
        q_init[:, idx["yaw_z"]] = init_yaw
        q_init[:, idx["pitch_y"]] = 0.0
        q_init[:, idx["jaw_pos"]] = open_half_gap
        q_init[:, idx["jaw_neg"]] = -open_half_gap
        rig.write_joint_state_to_sim(q_init, torch.zeros_like(q_init))
        rig.set_joint_position_target(q_init)
        scene.write_data_to_sim()

        # Phase 0 (0.30s): Clamp pads while holding cup momentarily at start (simulate pre-grasp establishment)
        # Keep cup suspended gently ONLY during the 0.15s jaw closing transient, then 100% FREE gravity hold!
        t_close_hold = 0.15
        t_free_hold = 0.45  # 0.30s pure gravity hold with ZERO artificial support!
        t_fast = 2.0 * math.sqrt(args_cli.move_dist / args_cli.a_fast)
        t_slow = 2.0 * math.sqrt(args_cli.move_dist / args_cli.a_slow)
        t_seg_total = t_fast + t_slow + 0.25  # +0.25s post-move settle
        t_end = t_free_hold + t_seg_total

        steps_total = int(math.ceil(t_end / sim_dt))
        ref_rel_pos = None
        ref_cup_quat = None
        max_slip_m = torch.zeros(num_envs, device=device)
        max_tilt_deg = torch.zeros(num_envs, device=device)
        peak_contact_n = torch.zeros(num_envs, device=device)
        peak_friction_n = torch.zeros(num_envs, device=device)

        q_target = q_init.clone()
        q_target[:, idx["jaw_pos"]] = close_half_gap
        q_target[:, idx["jaw_neg"]] = -close_half_gap

        for step in range(steps_total):
            t = step * sim_dt
            if t < t_close_hold:
                # Hold cup stationary ONLY while finger pads close from open_gap onto surface
                cup.write_root_pose_to_sim_index(root_pose=cup_pose)
                cup.write_root_velocity_to_sim_index(root_velocity=cup_vel)
            elif t >= t_free_hold:
                # Record settled reference relative offset right after 0.30s pure gravity hold
                if ref_rel_pos is None:
                    cur_cup_pos = cup.data.root_pos_w.torch
                    cur_cup_quat = cup.data.root_quat_w.torch
                    carriage_pos = env_origins + torch.stack(
                        [q_target[:, idx["slide_x"]], q_target[:, idx["slide_y"]], q_target[:, idx["slide_z"]]], dim=-1
                    )
                    ref_rel_pos = cur_cup_pos - carriage_pos
                    ref_cup_quat = cur_cup_quat.clone()

                tm = t - t_free_hold
                # Version C: fast X first, then slow Y
                dx_c = _trap_profile_pos(tm, args_cli.move_dist, args_cli.a_fast)
                dy_c = _trap_profile_pos(tm - t_fast, args_cli.move_dist, args_cli.a_slow)
                # Version D: slow X first, then fast Y (EXACT SAME L-shaped geometric path & total duration!)
                dx_d = _trap_profile_pos(tm, args_cli.move_dist, args_cli.a_slow)
                dy_d = _trap_profile_pos(tm - t_slow, args_cli.move_dist, args_cli.a_fast)

                dx = torch.where(is_version_c, torch.full((num_envs,), dx_c, device=device), torch.full((num_envs,), dx_d, device=device))
                dy = torch.where(is_version_c, torch.full((num_envs,), dy_c, device=device), torch.full((num_envs,), dy_d, device=device))
                q_target[:, idx["slide_x"]] = init_rig_x + dx
                q_target[:, idx["slide_y"]] = init_rig_y + dy

            rig.set_joint_position_target(q_target)
            scene.write_data_to_sim()
            sim.step()
            scene.update(sim_dt)

            if ref_rel_pos is not None:
                cur_cup_pos = cup.data.root_pos_w.torch
                cur_cup_quat = cup.data.root_quat_w.torch
                q_now = rig.data.joint_pos.torch
                carriage_now = env_origins + torch.stack(
                    [q_now[:, idx["slide_x"]], q_now[:, idx["slide_y"]], q_now[:, idx["slide_z"]]], dim=-1
                )
                rel_err = torch.norm((cur_cup_pos - carriage_now) - ref_rel_pos, dim=-1)
                ang_err = _quat_angle_deg(cur_cup_quat, ref_cup_quat)
                max_slip_m = torch.maximum(max_slip_m, rel_err)
                max_tilt_deg = torch.maximum(max_tilt_deg, ang_err)

                if hasattr(contact_sensor.data, "normal_force_matrix_w") and contact_sensor.data.normal_force_matrix_w is not None:
                    nf = torch.norm(contact_sensor.data.normal_force_matrix_w.torch, dim=-1).sum(dim=(-1, -2))
                    peak_contact_n = torch.maximum(peak_contact_n, nf)
                if hasattr(contact_sensor.data, "friction_force_matrix_w") and contact_sensor.data.friction_force_matrix_w is not None:
                    ff = torch.norm(contact_sensor.data.friction_force_matrix_w.torch, dim=-1).sum(dim=(-1, -2))
                    peak_friction_n = torch.maximum(peak_friction_n, ff)

        # Success criteria: cup did not drop (z > 0.25 m), slip < 15 mm, tilt < 12 deg
        final_z = cup.data.root_pos_w.torch[:, 2]
        succeeded = (final_z > 0.25) & (max_slip_m < 0.015) & (max_tilt_deg < 12.0)

        cell_names = ["AC (Handle + FastX/SlowY)", "AD (Handle + SlowX/FastY)", "BC (Body + FastX/SlowY)", "BD (Body + SlowX/FastY)"]
        summary = {"cup_id": args_cli.cup_id, "grip_force_n": args_cli.grip_force, "a_fast": args_cli.a_fast, "cells": {}}
        print("\n=== REAL GPU PHYSX 6.2 RESULTS (Scheme γ-XY) ===")
        for cid, cname in enumerate(cell_names):
            mask = cell_ids == cid
            sr = float(succeeded[mask].float().mean().item())
            slip_mm = float(max_slip_m[mask].mean().item() * 1000.0)
            tilt_d = float(max_tilt_deg[mask].mean().item())
            fz = float(final_z[mask].mean().item())
            pn = float(peak_contact_n[mask].mean().item())
            pf = float(peak_friction_n[mask].mean().item())
            summary["cells"][cname[:2]] = {
                "success_rate": sr,
                "max_slip_mm": round(slip_mm, 2),
                "max_tilt_deg": round(tilt_d, 2),
                "final_z_m": round(fz, 3),
                "peak_normal_n": round(pn, 2),
                "peak_friction_n": round(pf, 2),
            }
            print(
                f"  {cname:<28s} | SR={sr*100:5.1f}% | slip={slip_mm:6.2f}mm | tilt={tilt_d:6.2f}deg | "
                f"z_end={fz:.3f}m | F_n={pn:5.1f}N F_f={pf:5.1f}N"
            )

        if args_cli.out_json is not None:
            args_cli.out_json.parent.mkdir(parents=True, exist_ok=True)
            args_cli.out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
            print(f"[OK] Saved JSON summary to {args_cli.out_json}")


if __name__ == "__main__":
    main()
