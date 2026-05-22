from rdflib import Graph
import owlrl
from pathlib import Path
from loguru import logger

class OntologyReasoner:
    def __init__(self, graph: Graph = None):
        self.graph = graph if graph else Graph()
    
    def materialize(self, axioms=['RDFS', 'OWLRL'], max_retries=3):
        """Apply reasoning rules to materialize inferred triples."""
        try:
            if 'RDFS' in axioms:
                owlrl.RDFSClosure.RDFS_Semantics(self.graph, False, False, False).closure()
            if 'OWLRL' in axioms:
                owlrl.OWLRL.OWLRL_Semantics(self.graph, False, False, False).closure()
            logger.info(f"Reasoning applied, total triples now: {len(self.graph)}")
        except Exception as e:
            logger.error(f"Reasoning failed: {e}")
            raise
    
    def expand(self, graph: Graph) -> Graph:
        """Return a new graph with inferred triples (no materialization in original)."""
        new_graph = Graph()
        new_graph += graph
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(new_graph)
        return new_graph