from llm_client import get_llm_client
from rdf_utils import SparqlValidator
from loguru import logger

class SparqlGenerator:
    def __init__(self, llm_client=None):
        self.llm_client = llm_client or get_llm_client()
    
    def generate(self, symptoms_text: str, schema_info: dict) -> str:
        classes = ", ".join(schema_info.get("classes", [])[:20])
        properties = ", ".join(schema_info.get("properties", [])[:30])
        prompt = f"""
You are an expert in SPARQL queries for medical ontologies. Given the ontology schema below and patient symptoms, write a SPARQL SELECT query that finds possible diseases.

Schema:
Classes: {classes}
Properties: {properties}

Patient symptoms: {symptoms_text}

Write a SPARQL query that returns disease URIs and optionally their probabilities (if property :has_probability exists). Order by probability descending or by number of matching symptoms. Use appropriate FILTER and OPTIONAL.

Return ONLY the SPARQL query, no extra text. Use standard SPARQL 1.1 syntax.
"""
        for attempt in range(3):
            sparql = self.llm_client.generate(str(prompt))
            valid, error = SparqlValidator.validate_syntax(sparql)
            if valid:
                return sparql
            if attempt < 2:
                prompt = self.llm_client.generate_with_feedback(
                    original_prompt=str(prompt),
                    error=error,
                    previous_output=sparql
                )
        raise RuntimeError(f"Failed to generate valid SPARQL after retries. Last error: {error}")