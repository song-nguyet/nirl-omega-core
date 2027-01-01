"""NIRL Omega-Infinity (v3.2.0): 15 layers, 60 institutes, 30 engines,
12 scales, 10 foundation systems. Implemented/tested/verified/proposed
are kept separate; no AGI/ASI/discovery claims."""
from .ekf import ExtendedKalmanFilter
from .engines import ENGINE_META, ENGINES
from .kalman import KalmanFilter, smooth_trajectory
from .observatory import CivilizationObservatory
from .protocols import PROTOCOLS, get_protocol, verify_protocols
from .registries import (
                         ECOSYSTEM_DECISION,
                         FOUNDATION_SYSTEMS,
                         INSTITUTES_60,
                         LAYERS,
                         SCALE_RECORDS,
                         cross_scale_link,
                         validate_registries,
)
from .systems import (
                         AGENT_ROLES_INF,
                         EVIDENCE_FIELDS,
                         RISK_POLICIES,
                         WORKFLOW_STEPS,
                         ExperimentCloud,
                         IndependentScienceNetwork,
                         KnowledgeFabric,
                         ModelRouter,
                         ResearchProject,
                         ScientificMemory,
                         governance_gate,
                         ontology_map,
                         validate_evidence_constitution,
)
from .ukf import UnscentedKalmanFilter
from .world_model import WorldModel

__all__ = [
                         "AGENT_ROLES_INF",
                         "ECOSYSTEM_DECISION",
                         "ENGINES",
                         "ENGINE_META",
                         "EVIDENCE_FIELDS",
                         "FOUNDATION_SYSTEMS",
                         "INSTITUTES_60",
                         "LAYERS",
                         "PROTOCOLS",
                         "RISK_POLICIES",
                         "SCALE_RECORDS",
                         "WORKFLOW_STEPS",
                         "CivilizationObservatory",
                         "ExperimentCloud",
                         "ExtendedKalmanFilter",
                         "IndependentScienceNetwork",
                         "KalmanFilter",
                         "KnowledgeFabric",
                         "ModelRouter",
                         "ResearchProject",
                         "ScientificMemory",
                         "UnscentedKalmanFilter",
                         "WorldModel",
                         "cross_scale_link",
                         "get_protocol",
                         "governance_gate",
                         "ontology_map",
                         "smooth_trajectory",
                         "validate_evidence_constitution",
                         "validate_registries",
                         "verify_protocols",
]
