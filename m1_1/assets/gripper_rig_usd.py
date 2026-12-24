"""Self-contained 5-DoF + Opposing Force-Limited Parallel-Jaw Articulation USD Builder.

Used for Week 1 Stage 1A pure contact/wrench/torsional-friction verification in PhysX 6.2
(isolating real contact physics from arm-IK tracking lag before Stage 1B full 7-DoF Franka!):
  - 5 carriage joints: slide_x, slide_y, slide_z, yaw_z (0 deg = clamp X on handle, 90 deg = clamp Y on body), pitch_y
  - 2 real opposing prismatic finger pads (jaw_pos, jaw_neg) with explicit UsdPhysics.DriveAPI maxForce = F_N,
    high-friction rubber pad material, and PhysxCollisionAPI torsionalPatchRadius!
  - ZERO fixed-joint welding: the measuring cup is a 100% free 21-part convex RigidObject held purely by friction!
"""

from __future__ import annotations

from pathlib import Path


def build_parallel_jaw_rig_usd(
    usd_path: Path,
    pad_friction: float = 0.65,
    torsional_patch_radius_m: float = 0.0085,
    pad_height_z_m: float = 0.024,
    pad_width_perp_m: float = 0.018,
    pad_thickness_m: float = 0.010,
) -> Path:
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

    try:
        from pxr import PhysxSchema  # type: ignore
    except Exception:
        PhysxSchema = None

    if usd_path.exists():
        usd_path.unlink()
    usd_path.parent.mkdir(parents=True, exist_ok=True)

    stage = Usd.Stage.CreateNew(str(usd_path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)

    root = UsdGeom.Xform.Define(stage, "/Rig")
    root_prim = root.GetPrim()
    stage.SetDefaultPrim(root_prim)
    UsdPhysics.ArticulationRootAPI.Apply(root_prim)
    if PhysxSchema is not None:
        art_api = PhysxSchema.PhysxArticulationAPI.Apply(root_prim)
        art_api.CreateSolverPositionIterationCountAttr(32)
        art_api.CreateSolverVelocityIterationCountAttr(16)
        art_api.CreateEnabledSelfCollisionsAttr(False)

    # Rubber pad physics material
    phys_mat_prim = stage.DefinePrim("/Rig/PadPhysicsMaterial", "Material")
    phys_mat = UsdShade.Material(phys_mat_prim)
    usd_pm = UsdPhysics.MaterialAPI.Apply(phys_mat_prim)
    usd_pm.CreateStaticFrictionAttr(pad_friction)
    usd_pm.CreateDynamicFrictionAttr(round(0.92 * pad_friction, 4))
    usd_pm.CreateRestitutionAttr(0.01)
    if PhysxSchema is not None:
        pm_api = PhysxSchema.PhysxMaterialAPI.Apply(phys_mat_prim)
        pm_api.CreateFrictionCombineModeAttr("average")
        pm_api.CreateRestitutionCombineModeAttr("min")

    # Visual material for finger pads
    vis_mat = UsdShade.Material.Define(stage, "/Rig/Looks/PadMat")
    shader = UsdShade.Shader.Define(stage, "/Rig/Looks/PadMat/PreviewSurface")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.18, 0.20, 0.24))
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.6)
    vis_mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")

    def define_link(name: str, mass: float = 0.25) -> Usd.Prim:
        xf = UsdGeom.Xform.Define(stage, f"/Rig/{name}")
        p = xf.GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(p)
        m = UsdPhysics.MassAPI.Apply(p)
        m.CreateMassAttr(mass)
        m.CreateDiagonalInertiaAttr(Gf.Vec3f(0.002, 0.002, 0.002))
        if PhysxSchema is not None:
            rb = PhysxSchema.PhysxRigidBodyAPI.Apply(p)
            rb.CreateDisableGravityAttr(True)
        return p

    # Fixed root link anchored to world
    base_link = define_link("base_link", mass=10.0)
    fixed_j = UsdPhysics.FixedJoint.Define(stage, "/Rig/joints/world_fixed")
    fixed_j.CreateBody1Rel().SetTargets([base_link.GetPath()])

    link_x = define_link("link_x")
    link_y = define_link("link_y")
    link_z = define_link("link_z")
    link_yaw = define_link("link_yaw")
    palm_link = define_link("palm_link", mass=0.5)

    def add_prismatic(name: str, parent: Usd.Prim, child: Usd.Prim, axis: str, low: float, high: float, kp: float, kd: float, max_f: float) -> None:
        j = UsdPhysics.PrismaticJoint.Define(stage, f"/Rig/joints/{name}")
        j.CreateAxisAttr(axis)
        j.CreateLowerLimitAttr(low)
        j.CreateUpperLimitAttr(high)
        j.CreateBody0Rel().SetTargets([parent.GetPath()])
        j.CreateBody1Rel().SetTargets([child.GetPath()])
        drv = UsdPhysics.DriveAPI.Apply(j.GetPrim(), "linear")
        drv.CreateTypeAttr("force")
        drv.CreateStiffnessAttr(kp)
        drv.CreateDampingAttr(kd)
        drv.CreateMaxForceAttr(max_f)
        drv.CreateTargetPositionAttr(0.0)

    def add_revolute(name: str, parent: Usd.Prim, child: Usd.Prim, axis: str, low_deg: float, high_deg: float, kp: float, kd: float, max_t: float) -> None:
        j = UsdPhysics.RevoluteJoint.Define(stage, f"/Rig/joints/{name}")
        j.CreateAxisAttr(axis)
        j.CreateLowerLimitAttr(low_deg)
        j.CreateUpperLimitAttr(high_deg)
        j.CreateBody0Rel().SetTargets([parent.GetPath()])
        j.CreateBody1Rel().SetTargets([child.GetPath()])
        drv = UsdPhysics.DriveAPI.Apply(j.GetPrim(), "angular")
        drv.CreateTypeAttr("force")
        drv.CreateStiffnessAttr(kp)
        drv.CreateDampingAttr(kd)
        drv.CreateMaxForceAttr(max_t)
        drv.CreateTargetPositionAttr(0.0)

    add_prismatic("slide_x", base_link, link_x, "X", -1.0, 1.0, kp=40000.0, kd=1200.0, max_f=5000.0)
    add_prismatic("slide_y", link_x, link_y, "Y", -1.0, 1.0, kp=40000.0, kd=1200.0, max_f=5000.0)
    add_prismatic("slide_z", link_y, link_z, "Z", -0.5, 1.0, kp=40000.0, kd=1200.0, max_f=5000.0)
    add_revolute("yaw_z", link_z, link_yaw, "Z", -180.0, 180.0, kp=8000.0, kd=300.0, max_t=500.0)
    add_revolute("pitch_y", link_yaw, palm_link, "Y", -120.0, 120.0, kp=8000.0, kd=300.0, max_t=500.0)

    # Two opposing finger pads moving along local X of palm_link:
    #   When yaw_z = 0 deg  -> pads clamp along world +X/-X (handle vertical bar!)
    #   When yaw_z = 90 deg -> pads clamp along world +Y/-Y (cup body wall!)
    def add_finger_pad(name: str, sign_x: float) -> None:
        link = define_link(name, mass=0.06)
        cube = UsdGeom.Cube.Define(stage, f"/Rig/{name}/pad_geom")
        cube.CreateSizeAttr(1.0)
        xf_api = UsdGeom.XformCommonAPI(cube)
        # Offset pad center by sign_x * pad_thickness/2 so joint_pos = inner face distance from center!
        xf_api.SetTranslate(Gf.Vec3d(sign_x * 0.5 * pad_thickness_m, 0.0, 0.0))
        xf_api.SetScale(Gf.Vec3f(pad_thickness_m, pad_width_perp_m, pad_height_z_m))

        c_prim = cube.GetPrim()
        UsdPhysics.CollisionAPI.Apply(c_prim)
        if PhysxSchema is not None:
            col_px = PhysxSchema.PhysxCollisionAPI.Apply(c_prim)
            col_px.CreateTorsionalPatchRadiusAttr(float(torsional_patch_radius_m))
            col_px.CreateMinTorsionalPatchRadiusAttr(float(0.5 * torsional_patch_radius_m))
            col_px.CreateContactOffsetAttr(0.0015)
            col_px.CreateRestOffsetAttr(0.0)
        bind_api = UsdShade.MaterialBindingAPI.Apply(c_prim)
        bind_api.Bind(phys_mat, UsdShade.Tokens.weakerThanDescendants, "physics")
        bind_api.Bind(vis_mat)

        # Prismatic joint along +X: pad_pos moves in [0.0, 0.09], pad_neg moves in [-0.09, 0.0]
        low, high = (0.0, 0.09) if sign_x > 0 else (-0.09, 0.0)
        add_prismatic(
            f"jaw_{'pos' if sign_x > 0 else 'neg'}",
            palm_link,
            link,
            "X",
            low,
            high,
            kp=2000.0,
            kd=40.0,
            max_f=15.0,  # Overridden dynamically per sweep trial!
        )

    add_finger_pad("pad_pos", +1.0)
    add_finger_pad("pad_neg", -1.0)

    stage.GetRootLayer().Save()
    return usd_path
