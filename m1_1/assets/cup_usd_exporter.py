"""Export M1.1 multi-part convex measuring-cup OBJs to PhysX/Newton-ready OpenUSD (.usd).

Each cup USD has:
  - Root Xform /Cup with UsdPhysics.RigidBodyAPI + UsdPhysics.MassAPI (exact mass & CoM)
  - 21 child UsdGeom.Mesh prims under /Cup/parts/<part_name>, each analytically convex with
    UsdPhysics.MeshCollisionAPI(approximation="convexHull") -> GUARANTEED hollow cavity & open handle!
  - Explicit physics material (static/dynamic friction) & PhysxCollisionAPI torsionalPatchRadius
    so PhysX models real soft-finger torsional resistance (no zero-friction hacks).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple


def _parse_grouped_obj(obj_path: Path) -> List[Tuple[str, List[Tuple[float, float, float]], List[Tuple[int, int, int]]]]:
    """Parse our multi-group OBJ into (group_name, local_vertices, local_tri_faces)."""
    all_verts: List[Tuple[float, float, float]] = []
    groups: List[Tuple[str, List[Tuple[int, int, int]]]] = []
    cur_name = "default"
    cur_faces: List[Tuple[int, int, int]] = []

    for raw in obj_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("g "):
            if cur_faces:
                groups.append((cur_name, cur_faces))
                cur_faces = []
            cur_name = line[2:].strip()
        elif line.startswith("v "):
            parts = line.split()
            all_verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif line.startswith("f "):
            parts = line.split()[1:4]
            idx = tuple(int(p.split("/")[0]) - 1 for p in parts)
            cur_faces.append(idx)  # type: ignore[arg-type]

    if cur_faces:
        groups.append((cur_name, cur_faces))

    result: List[Tuple[str, List[Tuple[float, float, float]], List[Tuple[int, int, int]]]] = []
    for name, g_faces in groups:
        used = sorted({i for f in g_faces for i in f})
        remap = {old: new for new, old in enumerate(used)}
        local_v = [all_verts[old] for old in used]
        local_f = [(remap[a], remap[b], remap[c]) for a, b, c in g_faces]
        result.append((name, local_v, local_f))
    return result


def export_cup_to_usd(
    cup_dir: Path,
    torsional_patch_radius_m: float = 0.0085,
    override_friction: float | None = None,
) -> Path:
    """Convert <cup_id>.obj + <cup_id>_canonical.json inside cup_dir into <cup_id>.usd."""
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt

    try:
        from pxr import PhysxSchema  # type: ignore
    except Exception:
        PhysxSchema = None

    cup_id = cup_dir.name
    obj_path = cup_dir / f"{cup_id}.obj"
    meta_path = cup_dir / f"{cup_id}_canonical.json"
    usd_path = cup_dir / f"{cup_id}.usd"

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    spec: Dict = meta["spec"]
    mass_kg = float(spec["mass_kg"])
    com_z = float(spec["com_z_offset_m"])
    mu = float(override_friction if override_friction is not None else spec["friction_coeff"])

    if usd_path.exists():
        usd_path.unlink()

    stage = Usd.Stage.CreateNew(str(usd_path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)

    root_xform = UsdGeom.Xform.Define(stage, "/Cup")
    root_prim = root_xform.GetPrim()
    stage.SetDefaultPrim(root_prim)

    # Rigid body + exact mass & CoM (with bottom ballast offset!)
    UsdPhysics.RigidBodyAPI.Apply(root_prim)
    mass_api = UsdPhysics.MassAPI.Apply(root_prim)
    mass_api.CreateMassAttr(mass_kg)
    mass_api.CreateCenterOfMassAttr(Gf.Vec3f(0.0, 0.0, com_z))

    if PhysxSchema is not None:
        rb_physx = PhysxSchema.PhysxRigidBodyAPI.Apply(root_prim)
        rb_physx.CreateSolverPositionIterationCountAttr(16)
        rb_physx.CreateSolverVelocityIterationCountAttr(8)
        rb_physx.CreateEnableCCDAttr(True)
        rb_physx.CreateLinearDampingAttr(0.05)
        rb_physx.CreateAngularDampingAttr(0.05)

    # Physics material
    phys_mat_prim = stage.DefinePrim("/Cup/PhysicsMaterial", "Material")
    phys_mat = UsdShade.Material(phys_mat_prim)
    usd_phys_mat = UsdPhysics.MaterialAPI.Apply(phys_mat_prim)
    usd_phys_mat.CreateStaticFrictionAttr(mu)
    usd_phys_mat.CreateDynamicFrictionAttr(round(0.92 * mu, 4))
    usd_phys_mat.CreateRestitutionAttr(0.02)
    if PhysxSchema is not None:
        pm_api = PhysxSchema.PhysxMaterialAPI.Apply(phys_mat_prim)
        pm_api.CreateFrictionCombineModeAttr("average")
        pm_api.CreateRestitutionCombineModeAttr("min")

    # Simple matte visual materials (distinct color for body vs handle vs spout!)
    def make_vis_mat(path: str, rgb: Tuple[float, float, float]) -> UsdShade.Material:
        mat = UsdShade.Material.Define(stage, path)
        shader = UsdShade.Shader.Define(stage, f"{path}/PreviewSurface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*rgb))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.75)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.05)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        return mat

    mat_body = make_vis_mat("/Cup/Looks/BodyMat", (0.20, 0.55, 0.72))
    mat_handle = make_vis_mat("/Cup/Looks/HandleMat", (0.90, 0.42, 0.15))
    mat_spout = make_vis_mat("/Cup/Looks/SpoutMat", (0.85, 0.80, 0.20))

    UsdGeom.Xform.Define(stage, "/Cup/parts")
    parts = _parse_grouped_obj(obj_path)

    for part_name, verts, faces in parts:
        prim_path = f"/Cup/parts/{part_name}"
        mesh = UsdGeom.Mesh.Define(stage, prim_path)
        mesh.CreatePointsAttr(Vt.Vec3fArray([Gf.Vec3f(*v) for v in verts]))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(faces)))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray([idx for f in faces for idx in f]))
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)

        prim = mesh.GetPrim()
        UsdPhysics.CollisionAPI.Apply(prim)
        mesh_col = UsdPhysics.MeshCollisionAPI.Apply(prim)
        mesh_col.CreateApproximationAttr(UsdPhysics.Tokens.convexHull)

        if PhysxSchema is not None:
            col_physx = PhysxSchema.PhysxCollisionAPI.Apply(prim)
            col_physx.CreateTorsionalPatchRadiusAttr(float(torsional_patch_radius_m))
            col_physx.CreateMinTorsionalPatchRadiusAttr(float(0.5 * torsional_patch_radius_m))
            col_physx.CreateContactOffsetAttr(0.002)
            col_physx.CreateRestOffsetAttr(0.0)

        # Bind physics & visual materials
        bind_api = UsdShade.MaterialBindingAPI.Apply(prim)
        bind_api.Bind(phys_mat, UsdShade.Tokens.weakerThanDescendants, "physics")
        if part_name.startswith("handle"):
            bind_api.Bind(mat_handle)
        elif part_name == "spout":
            bind_api.Bind(mat_spout)
        else:
            bind_api.Bind(mat_body)

    stage.GetRootLayer().Save()
    return usd_path


def export_all_cups(assets_root: Path, torsional_patch_radius_m: float = 0.0085) -> int:
    count = 0
    for split in ("train", "calib", "dev", "blind"):
        split_dir = assets_root / split
        if not split_dir.exists():
            continue
        for cup_dir in sorted(p for p in split_dir.iterdir() if p.is_dir()):
            if (cup_dir / f"{cup_dir.name}.obj").exists():
                export_cup_to_usd(cup_dir, torsional_patch_radius_m=torsional_patch_radius_m)
                count += 1
    return count
