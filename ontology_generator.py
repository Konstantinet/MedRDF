from llm_client import get_llm_client
from rdf_utils import RdfValidator, RdfStore
from loguru import logger

class OntologyGenerator:
    def __init__(self, llm_client=None):
        self.llm_client = llm_client or get_llm_client()

    def generate_once(self, text: str, external_schemas: list[str] = None) -> str:
        """Single generation without validation loop."""
        prompt = self._build_prompt(text, external_schemas)
        return self.llm_client.generate(prompt)

    def generate_with_validation(self, text: str, external_schemas: list[str] = None, max_retries: int = 3) -> str:
        """Generate with retries and validation."""
        prompt = self._build_prompt(text, external_schemas)
        last_error = "No generation attempts"
        for attempt in range(max_retries):
            rdf_string = self.llm_client.generate(prompt)
            valid, error = RdfValidator.validate_syntax(rdf_string)
            if valid:
                # optionally integrity check
                store = RdfStore()
                try:
                    store.load_string(rdf_string)
                    valid_int, int_error = RdfValidator.validate_integrity(store.graph)
                    if valid_int:
                        return rdf_string
                    else:
                        error = int_error
                except Exception as e:
                    error = str(e)
            last_error = error
            if attempt < max_retries - 1:
                # Provide feedback to LLM
                prompt = self.llm_client.generate_with_feedback(
                    original_prompt=prompt,
                    error=error,
                    previous_output=rdf_string
                )
        raise RuntimeError(f"Failed to generate valid RDF after {max_retries} attempts. Last error: {last_error}")

    def _build_prompt(self, text: str, external_schemas: list[str] = None) -> str:
        schema_hint = ""
        if external_schemas:
            schema_hint = f"Use terms from these external ontologies if relevant: {', '.join(external_schemas)}. Use their URIs (e.g., snomed:12345)."
        return f"""
You are an expert in medical ontologies and RDF. Based on the following clinical guideline text, create an RDF ontology in Turtle format.

The ontology should represent:
- Diseases (class: :Disease)
- Symptoms (class: :Symptom)
- Diagnostic tests (class: :DiagnosticTest)
- Treatments (class: :Treatment)
- Relationships: :has_symptom (linking Disease to Symptom), :indicates (linking Symptom to Disease), :has_probability (literal value, optional), :recommends (linking Disease to Treatment or DiagnosticTest)

Use meaningful URIs (e.g., :Diabetes, :Fever). If probability is mentioned, include it as a literal with datatype xsd:double.

{schema_hint}

Return ONLY valid Turtle RDF code, no explanations. Do not wrap in ```turtle or any markdown. Start directly with @prefix definitions.

Text:
{text[:8000]}
"""