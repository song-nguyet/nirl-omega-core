"""NIRL Omega-Infinity (v3.2.0): 15 layers, 60 institutes, 26 engines,
12 scales, 10 foundation systems. Implemented/tested/verified/proposed
are kept separate; no AGI/ASI/discovery claims."""
from .engines import ENGINE_META, ENGINES
from .kalman import KalmanFilter
from .observatory import CivilizationObservatory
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
                         "RISK_POLICIES",
                         "SCALE_RECORDS",
                         "WORKFLOW_STEPS",
                         "CivilizationObservatory",
                         "ExperimentCloud",
                         "IndependentScienceNetwork",
                         "KalmanFilter",
                         "KnowledgeFabric",
                         "ModelRouter",
                         "ResearchProject",
                         "ScientificMemory",
                         "WorldModel",
                         "cross_scale_link",
                         "governance_gate",
                         "ontology_map",
                         "validate_evidence_constitution",
                         "validate_registries",
]
