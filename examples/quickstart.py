"""Quickstart: institutes, knowledge graph, ledger verify."""
from nirl_omega.institutes import validate_institutes
from nirl_omega.knowledge_graph import KnowledgeGraph

print(validate_institutes())
kg = KnowledgeGraph()
kg.add_node("lcdm", "theory", "LambdaCDM", "theory", "example")
kg.add_node("h0", "observation", "H0 tension", "observation", "example")
kg.add_edge("h0", "lcdm", "contradicts", "example")
print("nodes", len(kg.nodes), "edges", len(kg.edges))
