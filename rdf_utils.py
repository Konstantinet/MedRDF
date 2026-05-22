import rdflib
from rdflib import Graph, URIRef, Literal, Namespace
from rdflib.exceptions import ParserError
from rdflib.plugins.sparql import prepareQuery
from loguru import logger
from pathlib import Path

class RdfValidator:
    @staticmethod
    def validate_syntax(rdf_string: str, format: str = "turtle") -> tuple[bool, str]:
        """Check syntax and basic integrity. Returns (is_valid, error_message)"""
        try:
            g = Graph()
            g.parse(data=rdf_string, format=format)
            return True, ""
        except ParserError as e:
            return False, f"RDF syntax error: {e}"
        except Exception as e:
            return False, f"Unexpected error: {e}"
    
    @staticmethod
    def validate_integrity(graph: Graph) -> tuple[bool, str]:
        """Check required classes/properties exist"""
        # Example check: at least one triple
        if len(graph) == 0:
            return False, "Graph is empty"
        # Check for common required predicates if we have a schema
        # This is minimal; can be extended
        return True, ""

class SparqlValidator:
    @staticmethod
    def validate_syntax(query_string: str) -> tuple[bool, str]:
        try:
            prepareQuery(query_string)
            return True, ""
        except Exception as e:
            return False, f"SPARQL syntax error: {e}"
    
    @staticmethod
    def validate_execution(query_string: str, graph: Graph) -> tuple[bool, str, list]:
        """Test execution on given graph. Returns (is_valid, error_message, results)"""
        try:
            results = graph.query(query_string)
            # convert results to list of dicts for easy use
            rows = []
            for row in results:
                rows.append({str(k): row[k] for k in results.vars})
            return True, "", rows
        except Exception as e:
            return False, f"SPARQL execution error: {e}", []

class RdfStore:
    def __init__(self, graph: Graph = None, enable_reasoning: bool = False):
        self.graph = graph if graph else Graph()
        self.enable_reasoning = enable_reasoning
    
    def load_string(self, rdf_string: str, format: str = "turtle"):
        self.graph.parse(data=str(rdf_string), format=format)
        if self.enable_reasoning:
            self.apply_reasoning()
    
    def load_file(self, path: Path, format: str = "turtle"):
        self.graph.parse(str(path), format=format)
    
    def merge(self, other_graph: Graph):
        self.graph += other_graph
    
    def query(self, sparql: str) -> list:
        """Execute query and return list of dicts results"""
        try:
            results = self.graph.query(sparql)
            rows = []
            for row in results:
                rows.append({str(k): row[k] for k in results.vars})
            return rows
        except Exception as e:
            logger.error(f"Query failed: {e}")
            raise RuntimeError(f"SPARQL query failed: {e}")
    
    def serialize(self, format: str = "turtle") -> str:
        return self.graph.serialize(format=format)
    
    def save(self, path: Path, format: str = "turtle"):
        self.graph.serialize(destination=str(path), format=format)
    def apply_reasoning(self, axioms=['RDFS', 'OWLRL']):
        from reasoner_engine import OntologyReasoner
        reasoner = OntologyReasoner(self.graph)
        reasoner.materialize(axioms)
    
    def get_schema_info(self) -> dict:
        """Extract classes and properties for prompting"""
        classes = set()
        properties = set()
        for s, p, o in self.graph:
            if isinstance(o, rdflib.term.URIRef) and p == rdflib.RDF.type:
                classes.add(str(s))
            elif p == rdflib.RDF.type and str(s).startswith("http://www.w3.org/1999/02/22-rdf-syntax-ns#Property"):
                properties.add(str(o))
            # also collect all predicates
            properties.add(str(p))
        return {"classes": list(classes)[:50], "properties": list(properties)[:100]}