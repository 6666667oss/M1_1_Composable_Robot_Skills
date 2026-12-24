"""Parametric Hollow Measuring-Cup Family Generator (Zero-Dependency Pure NumPy OBJ + Canonical Surface Metadata).

CRITICAL ISAAC LAB ENGINEERING GUARANTEES (from Week 1 checklist):
1. NEVER wrap the cup in a single convex hull (which fills both the hollow interior and handle loop!).
2. Instead, construct EVERY cup from explicit, analytically convex sub-parts:
   - Base disk (1 convex prism)
   - Hollow cylindrical wall decomposed into N_seg = 16 thin convex trapezoidal wall staves
   - Directional pouring spout lip (1 convex wedge at -X rim)
   - Open-loop handle decomposed into 3 explicit convex box bars (top strut, bottom strut, vertical grip bar at +X)
   -> Every sub-part is 100% convex natively for PhysX/Newton GPU collision with ZERO hole-filling bugs!
3. Exports canonical surface samples with exact (triangle_id, barycentric_coords, functional_region)
   matching the frozen 2027H2 SMPL-X / 4D HOI Surface Correspondence schema!
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


@dataclass
class CupSpec:
    cup_id: str
    split: str
    outer_diameter_m: float
    height_m: float
    wall_thickness_m: float
    handle_clear_width_m: float
    handle_clear_height_m: float
    handle_bar_thickness_m: float
    mass_kg: float
    com_z_offset_m: float
    friction_coeff: float


def _box_mesh(center: np.ndarray, extents: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Axis-aligned convex box vertices (8, 3) and outward triangles (12, 3)."""
    hx, hy, hz = 0.5 * extents
    cx, cy, cz = center
    verts = np.array(
        [
            [cx - hx, cy - hy, cz - hz],
            [cx + hx, cy - hy, cz - hz],
            [cx + hx, cy + hy, cz - hz],
            [cx - hx, cy + hy, cz - hz],
            [cx - hx, cy - hy, cz + hz],
            [cx + hx, cy - hy, cz + hz],
            [cx + hx, cy + hy, cz + hz],
            [cx - hx, cy + hy, cz + hz],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],  # -Z
            [4, 5, 6], [4, 6, 7],  # +Z
            [0, 1, 5], [0, 5, 4],  # -Y
            [2, 3, 7], [2, 7, 6],  # +Y
            [1, 2, 6], [1, 6, 5],  # +X
            [3, 0, 4], [3, 4, 7],  # -X
        ],
        dtype=np.int32,
    )
    return verts, faces


def _wedge_stave_mesh(
    r_in: float, r_out: float, z0: float, z1: float, theta0: float, theta1: float
) -> Tuple[np.ndarray, np.ndarray]:
    """Single convex trapezoidal wall stave spanning [theta0, theta1] and [z0, z1]."""
    c0, s0 = np.cos(theta0), np.sin(theta0)
    c1, s1 = np.cos(theta1), np.sin(theta1)
    verts = np.array(
        [
            [r_in * c0, r_in * s0, z0],
            [r_out * c0, r_out * s0, z0],
            [r_out * c1, r_out * s1, z0],
            [r_in * c1, r_in * s1, z0],
            [r_in * c0, r_in * s0, z1],
            [r_out * c0, r_out * s0, z1],
            [r_out * c1, r_out * s1, z1],
            [r_in * c1, r_in * s1, z1],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],
            [4, 5, 6], [4, 6, 7],
            [0, 1, 5], [0, 5, 4],
            [2, 3, 7], [2, 7, 6],
            [1, 2, 6], [1, 6, 5],
            [3, 0, 4], [3, 4, 7],
        ],
        dtype=np.int32,
    )
    return verts, faces


def _write_obj(path: Path, parts: List[Tuple[str, np.ndarray, np.ndarray]]) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Write multi-group OBJ where each group 'g <part_name>' is natively convex for USD/PhysX."""
    all_verts: List[np.ndarray] = []
    all_faces: List[np.ndarray] = []
    tri_regions: List[str] = []
    v_offset = 0

    lines = [
        "# M1.1 Parametric Measuring Cup (Analytical Convex Sub-Part Decomposition)",
        "# Units: meters | Canonical Frame O: origin=body center, +Z=up, +X=handle, -X=spout",
    ]
    for part_name, verts, faces in parts:
        lines.append(f"g {part_name}")
        for v in verts:
            lines.append(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}")
        for f in faces:
            lines.append(f"f {f[0] + v_offset + 1} {f[1] + v_offset + 1} {f[2] + v_offset + 1}")
        all_verts.append(verts)
        all_faces.append(faces + v_offset)
        tri_regions.extend([part_name] * len(faces))
        v_offset += len(verts)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return np.vstack(all_verts), np.vstack(all_faces), tri_regions


def _region_label(part_name: str, pos: np.ndarray, spec: CupSpec) -> str:
    if part_name.startswith("handle"):
        return "handle_inner" if pos[0] < (0.5 * spec.outer_diameter_m + spec.handle_clear_width_m) else "handle_outer"
    if part_name == "spout":
        return "spout"
    if part_name == "base":
        return "base"
    if pos[2] > (0.5 * spec.height_m - 0.015):
        return "rim"
    return "body_wall"


def generate_cup_asset(
    spec: CupSpec,
    out_dir: Path,
    num_surface_samples: int = 1024,
    num_wall_segments: int = 16,
    rng_seed: int = 42,
) -> Dict[str, object]:
    """Generate convex-decomposed OBJ mesh + canonical barycentric surface metadata JSON."""
    r_out = 0.5 * spec.outer_diameter_m
    r_in = max(0.015, r_out - spec.wall_thickness_m)
    z_bot = -0.5 * spec.height_m
    z_top = 0.5 * spec.height_m
    base_thick = max(spec.wall_thickness_m, 0.008)

    parts: List[Tuple[str, np.ndarray, np.ndarray]] = []

    # 1. Base disk (convex polygon prism decomposed into radial wedges or single cylinder prism)
    base_verts = []
    base_faces = []
    angles = np.linspace(0.0, 2.0 * np.pi, num_wall_segments, endpoint=False)
    for z in (z_bot, z_bot + base_thick):
        for a in angles:
            base_verts.append([r_out * np.cos(a), r_out * np.sin(a), z])
    base_verts.append([0.0, 0.0, z_bot])
    base_verts.append([0.0, 0.0, z_bot + base_thick])
    c_bot = 2 * num_wall_segments
    c_top = c_bot + 1
    for k in range(num_wall_segments):
        kn = (k + 1) % num_wall_segments
        base_faces.append([c_bot, kn, k])
        base_faces.append([c_top, num_wall_segments + k, num_wall_segments + kn])
        base_faces.append([k, kn, num_wall_segments + kn])
        base_faces.append([k, num_wall_segments + kn, num_wall_segments + k])
    parts.append(("base", np.array(base_verts, dtype=np.float64), np.array(base_faces, dtype=np.int32)))

    # 2. Hollow wall: 16 explicit convex staves (guaranteed hollow interior!)
    for k in range(num_wall_segments):
        t0 = 2.0 * np.pi * k / num_wall_segments
        t1 = 2.0 * np.pi * (k + 1) / num_wall_segments
        v_s, f_s = _wedge_stave_mesh(r_in, r_out, z_bot + base_thick, z_top, t0, t1)
        parts.append((f"wall_stave_{k:02d}", v_s, f_s))

    # 3. Directional pouring spout lip at -X top rim
    spout_center = np.array([-(r_out + 0.006), 0.0, z_top - 0.006])
    spout_extents = np.array([0.014, 0.018, 0.012])
    parts.append(("spout", *_box_mesh(spout_center, spout_extents)))

    # 4. Open-loop handle at +X (3 convex bars -> guaranteed open handle hole!)
    tb = spec.handle_bar_thickness_m
    hw = spec.handle_clear_width_m
    hh = min(spec.handle_clear_height_m, spec.height_m - 2.0 * tb - 0.012)
    z_h_center = 0.004  # Slightly above geometric center
    strut_len_x = hw + tb
    strut_cx = r_out + 0.5 * strut_len_x - 0.002  # 2 mm overlap into wall for clean union
    bar_cx = r_out + hw + 0.5 * tb

    parts.append(
        (
            "handle_top_strut",
            *_box_mesh(np.array([strut_cx, 0.0, z_h_center + 0.5 * (hh + tb)]), np.array([strut_len_x, tb, tb])),
        )
    )
    parts.append(
        (
            "handle_bot_strut",
            *_box_mesh(np.array([strut_cx, 0.0, z_h_center - 0.5 * (hh + tb)]), np.array([strut_len_x, tb, tb])),
        )
    )
    parts.append(
        (
            "handle_vert_bar",
            *_box_mesh(np.array([bar_cx, 0.0, z_h_center]), np.array([tb, tb, hh + 2.0 * tb])),
        )
    )

    cup_dir = out_dir / spec.split / spec.cup_id
    obj_path = cup_dir / f"{spec.cup_id}.obj"
    all_verts, all_faces, tri_parts = _write_obj(obj_path, parts)

    # Sample canonical surface points with exact (triangle_id, barycentric) for 2027H2 schema!
    v0 = all_verts[all_faces[:, 0]]
    v1 = all_verts[all_faces[:, 1]]
    v2 = all_verts[all_faces[:, 2]]
    cross = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    normals = cross / np.maximum(2.0 * areas[:, None], 1e-12)
    probs = areas / np.sum(areas)

    rng = np.random.default_rng(rng_seed)
    tri_ids = rng.choice(len(all_faces), size=num_surface_samples, p=probs)
    r1 = np.sqrt(rng.random(num_surface_samples))
    r2 = rng.random(num_surface_samples)
    b0 = 1.0 - r1
    b1 = r1 * (1.0 - r2)
    b2 = r1 * r2

    pts = b0[:, None] * v0[tri_ids] + b1[:, None] * v1[tri_ids] + b2[:, None] * v2[tri_ids]
    pt_normals = normals[tri_ids]

    surface_records = []
    region_counts: Dict[str, int] = {}
    for i in range(num_surface_samples):
        tid = int(tri_ids[i])
        reg = _region_label(tri_parts[tid], pts[i], spec)
        region_counts[reg] = region_counts.get(reg, 0) + 1
        surface_records.append(
            {
                "triangle_id": tid,
                "barycentric": [round(float(b0[i]), 5), round(float(b1[i]), 5), round(float(b2[i]), 5)],
                "pos_in_obj": [round(float(x), 5) for x in pts[i]],
                "normal_in_obj": [round(float(x), 5) for x in pt_normals[i]],
                "functional_region": reg,
            }
        )

    metadata = {
        "spec": asdict(spec),
        "mesh_file": str(obj_path.name),
        "convex_subpart_count": len(parts),
        "convex_subparts": [p[0] for p in parts],
        "hollow_clearance_verified": bool(r_in > 0.025 and hw >= 0.025 and hh >= 0.035),
        "handle_clear_box_m": {
            "x_range": [round(r_out, 4), round(r_out + hw, 4)],
            "z_range": [round(z_h_center - 0.5 * hh, 4), round(z_h_center + 0.5 * hh, 4)],
        },
        "region_sample_counts": region_counts,
        "surface_samples": surface_records,
    }
    meta_path = cup_dir / f"{spec.cup_id}_canonical.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
