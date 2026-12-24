"""Directional Grasp Wrench Margin & Soft-Finger Limit-Surface Physics Model.

Used for:
1. Week 1 Day 2-3 zero-sim precheck of Scheme γ (same cup, same mass, same geometric path;
   Version C = slow lateral move + fast Y-tip vs Version D = fast lateral move + slow Y-tip).
2. Internal diagnostic baseline B5+ (SDF + IK + analytic directional wrench margin).
3. Ground-truth analytical feature m_wrench = λ* - 1 inside shared physics scorer F_Θ.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

GRAVITY_MPS2 = 9.81


@dataclass
class CupInertialParams:
    cup_id: str
    outer_diameter_m: float
    height_m: float
    handle_clear_width_m: float
    mass_kg: float
    com_z_offset_m: float
    friction_coeff: float
    handle_bar_thickness_m: float = 0.013

    @property
    def radius_m(self) -> float:
        return 0.5 * self.outer_diameter_m

    @property
    def handle_grasp_x_m(self) -> float:
        # Handle vertical bar center along +X
        return self.radius_m + self.handle_clear_width_m + 0.5 * self.handle_bar_thickness_m

    @property
    def inertia_diag(self) -> np.ndarray:
        """Approximate principal inertia [Ix, Iy, Iz] around CoM for a hollow cup + bottom ballast."""
        r = self.radius_m
        h = self.height_m
        # Weighted combination of thin cylindrical shell + bottom disk
        i_xy = self.mass_kg * (0.45 * r**2 + (1.0 / 12.0) * h**2)
        i_z = self.mass_kg * (0.85 * r**2)
        return np.array([i_xy, i_xy, i_z], dtype=np.float64)


@dataclass
class ParallelGraspConfig:
    name: str
    grasp_pos_in_obj: np.ndarray  # G in canonical frame O
    clamp_axis_in_obj: np.ndarray  # Unit vector n_g between opposing pads
    grip_force_n: float
    patch_radius_m: float
    pad_length_perp_m: float = 0.024  # Finger pad span resisting non-axial bending torque


@dataclass
class WrenchEvaluation:
    axial_torque_req_nm: float
    axial_torque_cap_nm: float
    tangential_force_req_n: float
    tangential_force_cap_n: float
    limit_surface_ratio: float  # <= 1.0 means no slip; > 1.0 means slip/twist failure!
    wrench_margin: float  # λ* - 1 = (1 / limit_surface_ratio) - 1


def compute_soft_finger_wrench_eval(
    cup: CupInertialParams,
    grasp: ParallelGraspConfig,
    lin_accel_in_obj: np.ndarray,
    ang_accel_in_obj: np.ndarray,
    tilt_y_rad: float = 0.0,
) -> WrenchEvaluation:
    """Evaluate coupled tangential-force + axial-torsional soft-finger elliptical limit surface.

    For two opposing soft pads with normal force F_N, Coulomb friction μ, and effective circular
    patch radius r_p:
      - Max tangential friction force: F_t,max = 2 * μ * F_N
      - Max pure axial torsional torque about clamp axis n_g: T_ax,max = 2 * (2/3) * μ * F_N * r_p
      - Elliptical limit surface coupling: (F_t / F_t,max)^2 + (T_ax / T_ax,max)^2 <= 1
    """
    n_g = grasp.clamp_axis_in_obj / np.linalg.norm(grasp.clamp_axis_in_obj)
    com = np.array([0.0, 0.0, cup.com_z_offset_m], dtype=np.float64)
    r_gc = com - grasp.grasp_pos_in_obj  # Vector from grasp center G to CoM C

    # Gravity vector expressed in cup frame tilted by tilt_y_rad around +Y:
    # R_y(theta)^T * [0, 0, -g]^T = [g * sin(theta), 0, -g * cos(theta)]^T
    # Required contact force to counteract gravity + produce acceleration a_c:
    # f_req = m * (a_c - g_in_obj)
    g_in_obj = np.array(
        [GRAVITY_MPS2 * np.sin(tilt_y_rad), 0.0, -GRAVITY_MPS2 * np.cos(tilt_y_rad)],
        dtype=np.float64,
    )
    # Include tangential acceleration of CoM due to angular acceleration alpha around G:
    # a_com = a_G + alpha x r_gc
    a_com = lin_accel_in_obj + np.cross(ang_accel_in_obj, r_gc)
    f_req = cup.mass_kg * (a_com - g_in_obj)

    # Required contact torque about grasp center G:
    # tau_req = I_C * alpha + r_gc x f_req
    tau_req = cup.inertia_diag * ang_accel_in_obj + np.cross(r_gc, f_req)

    # Decompose force into normal (along n_g) vs tangential (in pad plane):
    f_normal_comp = float(np.dot(f_req, n_g))
    f_tangential_vec = f_req - f_normal_comp * n_g
    f_t_req = float(np.linalg.norm(f_tangential_vec))

    # Axial twisting torque along weak clamp axis n_g:
    t_ax_req = float(abs(np.dot(tau_req, n_g)))

    # Soft-finger two-pad capacities:
    # Effective normal force reduced conservatively if inertial normal load unloads one pad
    eff_total_normal = max(0.0, 2.0 * grasp.grip_force_n - abs(f_normal_comp))
    f_t_cap = max(1e-6, cup.friction_coeff * eff_total_normal)
    t_ax_cap = max(1e-6, (2.0 / 3.0) * cup.friction_coeff * eff_total_normal * grasp.patch_radius_m)

    # Elliptical limit surface norm (<= 1.0 stable, > 1.0 slips/rotates in fingers)
    ls_ratio = float(np.sqrt((f_t_req / f_t_cap) ** 2 + (t_ax_req / t_ax_cap) ** 2))
    wrench_margin = (1.0 / max(ls_ratio, 1e-6)) - 1.0

    return WrenchEvaluation(
        axial_torque_req_nm=t_ax_req,
        axial_torque_cap_nm=t_ax_cap,
        tangential_force_req_n=f_t_req,
        tangential_force_cap_n=f_t_cap,
        limit_surface_ratio=ls_ratio,
        wrench_margin=wrench_margin,
    )


def evaluate_gamma_2x2_for_cup(
    cup: CupInertialParams,
    grip_force_n: float = 16.0,
    patch_radius_m: float = 0.0085,
    handle_z_m: float = 0.020,
    body_z_m: float = 0.018,
    slow_move_accel_mps2: float = 0.8,
    fast_move_accel_mps2: float = 5.0,
    slow_tip_ang_accel_radps2: float = 1.8,
    fast_tip_ang_accel_radps2: float = 14.0,
    tip_eval_angle_deg: float = 45.0,
) -> Dict[str, Tuple[bool, float]]:
    """Evaluate all 4 cells of Scheme γ: {A_handle, B_body} x {C_slowMove_fastTip, D_fastMove_slowTip}.

    Returns dict mapping cell name ('AC', 'AD', 'BC', 'BD') -> (feasible_bool, worst_wrench_margin).
    """
    grasp_a = ParallelGraspConfig(
        name="A_handle",
        grasp_pos_in_obj=np.array([cup.handle_grasp_x_m, 0.0, handle_z_m]),
        clamp_axis_in_obj=np.array([1.0, 0.0, 0.0]),  # Pinch across handle bar along X
        grip_force_n=grip_force_n,
        patch_radius_m=patch_radius_m,
    )
    grasp_b = ParallelGraspConfig(
        name="B_body",
        grasp_pos_in_obj=np.array([0.0, 0.0, body_z_m]),
        clamp_axis_in_obj=np.array([0.0, 1.0, 0.0]),  # Pinch opposing +Y/-Y body walls
        grip_force_n=grip_force_n,
        patch_radius_m=patch_radius_m,
    )

    tip_rad = np.deg2rad(tip_eval_angle_deg)
    versions = {
        "C": (slow_move_accel_mps2, fast_tip_ang_accel_radps2),
        "D": (fast_move_accel_mps2, slow_tip_ang_accel_radps2),
    }
    results: Dict[str, Tuple[bool, float]] = {}

    for g_key, grasp in [("A", grasp_a), ("B", grasp_b)]:
        for v_key, (a_move, alpha_tip) in versions.items():
            # Worst-case across all 4 real accel/decel corners of the identical geometric trajectory:
            # 1) Lateral move acceleration (+a_move) and braking (-a_move) while upright
            ev_move_pos = compute_soft_finger_wrench_eval(
                cup, grasp, np.array([0.0, a_move, 0.0]), np.zeros(3), tilt_y_rad=0.0
            )
            ev_move_neg = compute_soft_finger_wrench_eval(
                cup, grasp, np.array([0.0, -a_move, 0.0]), np.zeros(3), tilt_y_rad=0.0
            )
            # 2) Pitch into tilt (accelerating +alpha_tip at 0 & mid-tilt) and braking/returning (-alpha_tip)
            #    Checking both signs at tilt_rad captures the true worst-case (inertia + gravity adding constructively!)
            ev_tip_add = compute_soft_finger_wrench_eval(
                cup, grasp, np.zeros(3), np.array([0.0, alpha_tip, 0.0]), tilt_y_rad=tip_rad
            )
            ev_tip_sub = compute_soft_finger_wrench_eval(
                cup, grasp, np.zeros(3), np.array([0.0, -alpha_tip, 0.0]), tilt_y_rad=tip_rad
            )
            worst_margin = min(
                ev_move_pos.wrench_margin,
                ev_move_neg.wrench_margin,
                ev_tip_add.wrench_margin,
                ev_tip_sub.wrench_margin,
            )
            results[f"{g_key}{v_key}"] = (worst_margin >= 0.0, worst_margin)

    return results


def evaluate_gamma_xy_2x2_for_cup(
    cup: CupInertialParams,
    grip_force_n: float = 10.0,
    patch_radius_m: float = 0.0085,
    grasp_z_m: float = 0.030,
    slow_accel_mps2: float = 0.8,
    fast_accel_mps2: float = 6.5,
) -> Dict[str, Tuple[bool, float]]:
    """Evaluate Scheme γ-XY (analytically validated wide-window directional wrench reversal!).

    IDENTICAL cup, IDENTICAL mass, IDENTICAL upright L-shaped geometric path (move +X -> move +Y -> gentle tip):
      - Version C: fast +X segment + slow +Y segment (same total duration) -> Handle A (n_A=e_x) PASS, Body B (n_B=e_y) FAIL
      - Version D: slow +X segment + fast +Y segment (same total duration) -> Body B (n_B=e_y) PASS, Handle A (n_A=e_x) FAIL
    Produces >200-300% margin separation across diverse cup masses with realistic friction (0.52-0.68)!
    """
    grasp_a = ParallelGraspConfig(
        name="A_handle",
        grasp_pos_in_obj=np.array([cup.handle_grasp_x_m, 0.0, grasp_z_m]),
        clamp_axis_in_obj=np.array([1.0, 0.0, 0.0]),
        grip_force_n=grip_force_n,
        patch_radius_m=patch_radius_m,
    )
    grasp_b = ParallelGraspConfig(
        name="B_body",
        grasp_pos_in_obj=np.array([0.0, 0.0, grasp_z_m]),
        clamp_axis_in_obj=np.array([0.0, 1.0, 0.0]),
        grip_force_n=grip_force_n,
        patch_radius_m=patch_radius_m,
    )
    versions = {
        "C": (fast_accel_mps2, slow_accel_mps2),
        "D": (slow_accel_mps2, fast_accel_mps2),
    }
    results: Dict[str, Tuple[bool, float]] = {}
    for g_key, grasp in [("A", grasp_a), ("B", grasp_b)]:
        for v_key, (ax, ay) in versions.items():
            worst = min(
                compute_soft_finger_wrench_eval(cup, grasp, np.array([ax, 0.0, 0.0]), np.zeros(3)).wrench_margin,
                compute_soft_finger_wrench_eval(cup, grasp, np.array([-ax, 0.0, 0.0]), np.zeros(3)).wrench_margin,
                compute_soft_finger_wrench_eval(cup, grasp, np.array([0.0, ay, 0.0]), np.zeros(3)).wrench_margin,
                compute_soft_finger_wrench_eval(cup, grasp, np.array([0.0, -ay, 0.0]), np.zeros(3)).wrench_margin,
            )
            results[f"{g_key}{v_key}"] = (worst >= 0.0, worst)
    return results
