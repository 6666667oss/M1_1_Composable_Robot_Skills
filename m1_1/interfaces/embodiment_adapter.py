"""Hardware-agnostic Embodiment Adapter Layer Φ_e: s_t -> z_t.

Because the physical lab arm & dexterous hand models for 2027.01-03 are TBD,
ALL Isaac Lab tasks, compatibility scorers F_Θ, and RUA diagnostic tools talk ONLY
through EmbodimentAdapter. Swapping to a real arm/hand requires adding one YAML
under configs/embodiments/ and one lightweight adapter subclass.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List

import yaml

from .handoff_schema import (
    ContactMode,
    ContactOwner,
    HandoffProtocol,
    HandoffState,
    ResourceEdge,
    ResourceNode,
    ResourceRole,
    SweptCapsuleToken,
    ZDyn,
    ZPose,
    ZResource,
    ZSurface,
)


class EmbodimentAdapter(ABC):
    """Abstract adapter mapping raw simulator or real-robot telemetry into unified HandoffState."""

    def __init__(self, config: Dict[str, Any]) -> None:
        self.config = config
        self.embodiment_id: str = config["embodiment_id"]
        self.embodiment_type: str = config["embodiment_type"]
        self.arm_count: int = int(config["arm_count"])

    @classmethod
    def from_yaml(cls, yaml_path: str | Path) -> "EmbodimentAdapter":
        with open(yaml_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        return cls(cfg)

    @abstractmethod
    def build_resource_graph(self, raw_state: Dict[str, Any]) -> ZResource:
        """Map hardware-specific arms/grippers/fingers into exchangeable physical ResourceRoles."""

    @abstractmethod
    def build_near_field_capsules(self, raw_state: Dict[str, Any]) -> List[SweptCapsuleToken]:
        """Project current & short-horizon FK link capsules into canonical object frame."""

    def extract_handoff_state(
        self,
        raw_state: Dict[str, Any],
        object_id: str,
        goal_id: str,
        protocol: HandoffProtocol,
        is_oracle: bool = True,
    ) -> HandoffState:
        z_pose = ZPose(
            object_pose_w=list(raw_state["object_pose_w"]),
            goal_pose_in_obj=list(raw_state.get("goal_pose_in_obj", [0, 0, 0, 1, 0, 0, 0])),
            metric_dims_m=list(raw_state["metric_dims_m"]),
            pose_cov_diag=list(raw_state.get("pose_cov_diag", [1e-6] * 6)),
        )
        z_surface = ZSurface(
            points=raw_state.get("surface_points", []),
            near_field_capsules=self.build_near_field_capsules(raw_state),
        )
        z_resource = self.build_resource_graph(raw_state)
        z_dyn = ZDyn(
            lin_vel_in_obj=tuple(raw_state.get("lin_vel_in_obj", (0.0, 0.0, 0.0))),
            ang_vel_in_obj=tuple(raw_state.get("ang_vel_in_obj", (0.0, 0.0, 0.0))),
            mass_est_kg=float(raw_state.get("mass_est_kg", 0.25)),
            com_in_obj=tuple(raw_state.get("com_in_obj", (0.0, 0.0, 0.0))),
            friction_est=float(raw_state.get("friction_est", 0.60)),
            wrench_margin=float(raw_state.get("wrench_margin", 0.0)),
            slip_margin=float(raw_state.get("slip_margin", 0.0)),
            support_margin=float(raw_state.get("support_margin", 0.0)),
            release_delay_s=float(raw_state.get("release_delay_s", protocol.release_delay_s)),
            contact_mode=ContactMode(raw_state.get("contact_mode", ContactMode.RIGID.value)),
        )
        return HandoffState(
            z_pose=z_pose,
            z_surface=z_surface,
            z_resource=z_resource,
            z_dyn=z_dyn,
            protocol=protocol,
            object_id=object_id,
            goal_id=goal_id,
            is_oracle=is_oracle,
            kinematic_lock_T_ee_obj=raw_state.get("kinematic_lock_T_ee_obj"),
        )


class PlaceholderParallelAdapter(EmbodimentAdapter):
    """Default MVV-Sim adapter supporting single-arm & bimanual parallel-jaw configurations."""

    def build_resource_graph(self, raw_state: Dict[str, Any]) -> ZResource:
        nodes: List[ResourceNode] = []
        edges: List[ResourceEdge] = []
        arms_cfg = self.config.get("arms", [])
        ee_poses_in_obj: Dict[str, List[float]] = raw_state.get("ee_poses_in_obj", {})
        holding_flags: Dict[str, bool] = raw_state.get("arm_holding", {})
        releasable_flags: Dict[str, bool] = raw_state.get("arm_releasable", {})

        for idx, arm in enumerate(arms_cfg):
            name = arm["name"]
            is_holding = bool(holding_flags.get(name, idx == 0))
            is_releasable = bool(releasable_flags.get(name, self.arm_count > 1))
            if is_holding:
                owner = (
                    ContactOwner.RELEASABLE_ACTUATOR
                    if is_releasable
                    else ContactOwner.INHERITABLE_ACTUATOR
                )
                role = ResourceRole.SUPPORTING
            else:
                owner = ContactOwner.FREE
                role = ResourceRole.RECEIVING

            gripper_cfg = arm.get("gripper", self.config.get("gripper", {}))
            nodes.append(
                ResourceNode(
                    resource_id=name,
                    embodiment_type=self.embodiment_type,
                    role=role,
                    pose_in_obj=ee_poses_in_obj.get(name, [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]),
                    owner=owner,
                    occupied=is_holding,
                    releasable=is_releasable,
                    max_force_n=float(gripper_cfg.get("nominal_grip_force_n", 20.0)),
                )
            )

        if len(nodes) == 2:
            edges.append(
                ResourceEdge(
                    src_id=nodes[0].resource_id,
                    dst_id=nodes[1].resource_id,
                    relation="collision_coupled",
                )
            )
            if nodes[0].occupied and nodes[1].occupied:
                edges.append(
                    ResourceEdge(
                        src_id=nodes[0].resource_id,
                        dst_id=nodes[1].resource_id,
                        relation="co_support",
                    )
                )

        return ZResource(nodes=nodes, edges=edges)

    def build_near_field_capsules(self, raw_state: Dict[str, Any]) -> List[SweptCapsuleToken]:
        # Accepts pre-projected link capsules from Isaac Lab FK or real-robot FK at τ ∈ {0, 0.15, 0.35, 0.6}s
        raw_capsules = raw_state.get("near_field_capsules", [])
        tokens: List[SweptCapsuleToken] = []
        for c in raw_capsules:
            tokens.append(
                SweptCapsuleToken(
                    p0_in_obj=tuple(c["p0_in_obj"]),
                    p1_in_obj=tuple(c["p1_in_obj"]),
                    radius_m=float(c["radius_m"]),
                    owner=ContactOwner(c.get("owner", ContactOwner.INHERITABLE_ACTUATOR.value)),
                    resource_id=str(c["resource_id"]),
                    t_start_s=float(c.get("t_start_s", 0.0)),
                    t_end_s=float(c.get("t_end_s", 0.15)),
                )
            )
        return tokens
