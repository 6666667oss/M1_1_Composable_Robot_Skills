"""Frozen M1.1 Contact-Aware Handoff Interface & 2027H2 Reserve Data Schema.

This module freezes:
1. Unified object-canonical state z = (z_pose, z_surface + near-field 3D Ω^r, z_resource, z_dyn)
2. Explicit handoff protocol h & contact mode M_t for soft kinematic locking
3. Factorized skill demand signature d_j = {C_j, V_j, R_j, W_j, K_j}
4. The 9 verifiable physical diagnostic error codes for frozen RUAs (Claude Opus 5.6 / GPT-6.3 Astra)
5. Forward-compatible 2027H2 SMPL-X / 4D HOI reserve records (triangle barycentric coords + multi-hypothesis provenance)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class ContactMode(str, Enum):
    FREE = "FREE"
    RIGID = "RIGID"
    DUAL = "DUAL"
    ROLLING = "ROLLING"
    SLIPPING = "SLIPPING"
    UNKNOWN = "UNKNOWN"


class ContactOwner(str, Enum):
    FREE = "free"
    INHERITABLE_ACTUATOR = "inheritable_actuator"
    BLOCKING_ACTUATOR = "blocking_actuator"
    RELEASABLE_ACTUATOR = "releasable_actuator"
    ENVIRONMENT_SUPPORT = "environment_support"
    UNOBSERVED = "unobserved"


class ResourceRole(str, Enum):
    SUPPORTING = "supporting_resource"
    RECEIVING = "receiving_resource"
    PRECISION_CONTACT = "precision_contact_resource"
    OPPOSING = "opposing_resource"
    RELEASABLE = "releasable_resource"
    COUPLED = "coupled_resource"


class DiagnosticCode(str, Enum):
    """Nine physically verifiable failure/warning codes exposed to frozen RUAs.
    NOTE: Deliberately never leaks a 'recommended_skill' field so RUA reasoning stays authentic.
    """

    CONTACT_REGION_OCCUPIED = "CONTACT_REGION_OCCUPIED"
    WRIST_SWEEP_COLLISION = "WRIST_SWEEP_COLLISION"
    INSUFFICIENT_SUPPORT = "INSUFFICIENT_SUPPORT"
    WRENCH_MARGIN_LOW = "WRENCH_MARGIN_LOW"
    RELEASE_TIMING_MISMATCH = "RELEASE_TIMING_MISMATCH"
    RESOURCE_LOCKED = "RESOURCE_LOCKED"
    VISUAL_OBSERVABILITY_LOW = "VISUAL_OBSERVABILITY_LOW"
    STATE_OUT_OF_SUPPORT = "STATE_OUT_OF_SUPPORT"
    POSE_ESTIMATION_UNCERTAIN = "POSE_ESTIMATION_UNCERTAIN"


# ---------------------------------------------------------------------------
# 1. Unified Object-Canonical Handoff Interface z = (z_pose, z_surface, z_resource, z_dyn)
# ---------------------------------------------------------------------------


@dataclass
class ZPose:
    """Metric-scale object-canonical reference frame (NEVER normalize away metric dimensions)."""

    object_pose_w: List[float]  # [x, y, z, qw, qx, qy, qz] in world frame
    goal_pose_in_obj: List[float]  # [x, y, z, qw, qx, qy, qz]
    metric_dims_m: List[float]  # e.g. [outer_diam, height, handle_clear_w, handle_clear_h]
    pose_cov_diag: List[float] = field(default_factory=lambda: [1e-6] * 6)
    aux_poses_in_obj: Dict[str, List[float]] = field(default_factory=dict)
    symmetry_order: int = 1


@dataclass
class SurfacePoint:
    """Object-surface point anchored by mesh triangle_id + barycentric coords (2027H2 safe)."""

    triangle_id: int
    barycentric: Tuple[float, float, float]
    pos_in_obj: Tuple[float, float, float]
    normal_in_obj: Tuple[float, float, float]
    functional_region: str  # handle_inner, handle_outer, body_wall, rim, spout, base
    contact_prob: float = 0.0
    owner: ContactOwner = ContactOwner.FREE
    normal_force_n: float = 0.0
    tangential_force_n: float = 0.0
    slip_speed_mps: float = 0.0
    visibility: float = 1.0


@dataclass
class SweptCapsuleToken:
    """Short-horizon 3D near-field swept volume token Ω^r(u, τ) in object frame (SI units & real seconds)."""

    p0_in_obj: Tuple[float, float, float]
    p1_in_obj: Tuple[float, float, float]
    radius_m: float
    owner: ContactOwner
    resource_id: str
    t_start_s: float
    t_end_s: float
    uncertainty_m: float = 0.002


@dataclass
class ZSurface:
    """Ownership-aware object surface contact field + short-horizon 3D near-field occupancy."""

    points: List[SurfacePoint] = field(default_factory=list)
    near_field_capsules: List[SweptCapsuleToken] = field(default_factory=list)
    query_horizons_s: Tuple[float, ...] = (0.0, 0.15, 0.35, 0.60)


@dataclass
class ResourceNode:
    """Embodiment-agnostic actuator resource graph node."""

    resource_id: str
    embodiment_type: str
    role: ResourceRole
    pose_in_obj: List[float]  # [x, y, z, qw, qx, qy, qz]
    owner: ContactOwner
    occupied: bool
    releasable: bool
    max_force_n: float
    mobility_score: float = 1.0


@dataclass
class ResourceEdge:
    src_id: str
    dst_id: str
    relation: str  # kinematic_chain | control_coupled | shared_actuator | collision_coupled | co_support


@dataclass
class ZResource:
    nodes: List[ResourceNode] = field(default_factory=list)
    edges: List[ResourceEdge] = field(default_factory=list)
    retention_probs: Dict[str, float] = field(default_factory=dict)  # e.g. {"index": 0.91}


@dataclass
class ZDyn:
    lin_vel_in_obj: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    ang_vel_in_obj: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    mass_est_kg: float = 0.25
    com_in_obj: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    friction_est: float = 0.60
    wrench_margin: float = 0.0  # λ* - 1 (>= 0 feasible along required wrench ray)
    slip_margin: float = 0.0
    support_margin: float = 0.0
    release_delay_s: float = 0.0
    contact_mode: ContactMode = ContactMode.FREE


@dataclass
class HandoffProtocol:
    protocol_id: str = "inherited_hold_v1"  # or "bimanual_load_transfer_v1"
    transfer_ownership: bool = False
    load_transfer_force_threshold_n: float = 1.5
    release_delay_s: float = 0.10
    timeout_s: float = 3.0


@dataclass
class HandoffState:
    """Full physical boundary state ξ = (z, h, G, g)."""

    z_pose: ZPose
    z_surface: ZSurface
    z_resource: ZResource
    z_dyn: ZDyn
    protocol: HandoffProtocol
    object_id: str
    goal_id: str
    is_oracle: bool = True  # Explicitly separates Oracle z vs Observable z_hat!
    kinematic_lock_T_ee_obj: Optional[List[float]] = None


# ---------------------------------------------------------------------------
# 2. Factorized Skill Demand Signature d_j = {C_j, V_j, R_j, W_j, K_j} & Contracts
# ---------------------------------------------------------------------------


@dataclass
class ContactDemandToken:
    pos_in_obj: Tuple[float, float, float]
    normal_in_obj: Tuple[float, float, float]
    region: str
    required_role: ResourceRole
    t_on_s: float
    t_off_s: float
    cov_diag: Tuple[float, float, float] = (1e-4, 1e-4, 1e-4)


@dataclass
class WrenchPhaseDemand:
    phase_name: str
    t_start_s: float
    t_end_s: float
    peak_force_in_obj: Tuple[float, float, float]
    peak_torque_in_obj: Tuple[float, float, float]
    peak_lin_accel_mps2: float
    peak_ang_accel_radps2: float


@dataclass
class DemandSignature:
    """Compact embodiment-agnostic demand signature d_j extracted from independent rollouts.
    Preserves REAL physical time (seconds), never time-normalized away, so Scheme γ stays distinguishable!
    """

    skill_id: str
    policy_hash: str
    contact_tokens: List[ContactDemandToken] = field(default_factory=list)
    swept_tokens: List[SweptCapsuleToken] = field(default_factory=list)
    required_roles: List[ResourceRole] = field(default_factory=list)
    wrench_phases: List[WrenchPhaseDemand] = field(default_factory=list)
    reactivity_stats: Dict[str, float] = field(default_factory=dict)  # K_j closed-loop probes


@dataclass
class DiagnosticEntry:
    code: DiagnosticCode
    confidence: float
    is_observed_fact: bool  # Distinguishes observed physical fact vs predicted failure mode
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillContract:
    schema_version: str
    skill_id: str
    semantic_name: str
    policy_version: str
    policy_hash: str
    embodiment_type: str
    arm_count: int
    adapter_id: str
    handoff_protocols: List[str]
    onboarding_rollouts: int
    support_threshold: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# 3. Frozen 2027H2 Reserve Records (SMPL-X / 4D HOI / Articulated Objects)
# ---------------------------------------------------------------------------


@dataclass
class ObservationRecord:
    sequence_id: str
    source_video_id: str
    timestamp_s: float
    camera_intrinsics_3x3: List[float]
    camera_extrinsics_4x4: List[float]
    metric_scale: float = 1.0
    depth_confidence: float = 1.0


@dataclass
class HumanStateRecord:
    """SMPL-X / MANO fields allowed to be None in MVV-Sim; frozen now for 2027H2 zero-refactor."""

    body_model_type: str = "mano_or_smplx_reserved"
    body_model_version: str = "0.0"
    smplx_shape: Optional[List[float]] = None
    root_transform: Optional[List[float]] = None
    left_hand_pose: Optional[List[float]] = None
    right_hand_pose: Optional[List[float]] = None
    observation_confidence: float = 0.0


@dataclass
class ObjectStateRecord:
    object_instance_id: str
    semantic_category: str
    mesh_id: str
    mesh_version: str
    object_transform: List[float]
    metric_dimensions_m: List[float]
    articulation_graph: Optional[Dict[str, Any]] = None  # Future lids / hinges / drawers
    joint_state: Optional[Dict[str, float]] = None


@dataclass
class InteractionEventRecord:
    event_type: str  # approach|touch|establish_grasp|lift|maintain|transfer|release|retreat
    start_time_s: float
    end_time_s: float
    actor_role: str
    object_role: str
    contact_region: str
    contact_mode: ContactMode
    confidence: float = 1.0


@dataclass
class MultiHypothesisProvenance:
    """Separates visual reconstruction fidelity from robot-executability re-ranking."""

    hypothesis_id: str
    generator_version: str
    visual_posterior_weight: float
    provenance_source: str  # observed_rgbd | generative_4d_hoi | sim_physics_feedback
    robot_executability_score: Optional[float] = None
    occluded_regions: List[str] = field(default_factory=list)
