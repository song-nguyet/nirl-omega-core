"""NIRL Omega core: cosmic-scale universal research infrastructure.

Extracted from song-nguyet/nirl-research-lab v4.0.0-omega
(head 1fcb33dd0571). Evidence before claims; simulations labelled
simulation; absent hardware/credentials = NOT_RUN, never fabricated.
"""
from .institutes import INSTITUTES, get_institute, validate_institutes
from .knowledge_graph import HypothesisEngine, KnowledgeGraph
from .systems import UniversalResearchRegistry, compute_adapters, governance_check, validate_evidence_metadata

__all__ = [
                      "INSTITUTES",
                      "HypothesisEngine",
                      "KnowledgeGraph",
                      "UniversalResearchRegistry",
                      "compute_adapters",
                      "get_institute",
                      "governance_check",
                      "validate_evidence_metadata",
                      "validate_institutes",
]
__version__ = "3.23.0"
