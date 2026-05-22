import tempfile
from pathlib import Path
from loguru import logger
from rdf_utils import RdfStore, RdfValidator, SparqlValidator
from ontology_generator import OntologyGenerator
from sparql_generator import SparqlGenerator
from reasoner import Reasoner
from pdf_extractor import PdfTextExtractor, PlainTextExtractor
from config import settings


class BuildOntologyUseCase:
    def __init__(self):
        self.llm_client = None
        self.ontology_generator = None

    def _get_generator(self):
        if self.ontology_generator is None:
            from llm_client import get_llm_client
            self.llm_client = get_llm_client()
            self.ontology_generator = OntologyGenerator(self.llm_client)
        return self.ontology_generator

    def execute(self, source_path: str, is_pdf: bool = True, external_ontologies: list[Path] = None,
                auto_validate: bool = False, max_retries: int = 1) -> tuple[str, Path]:
        """
        Returns: (rdf_string, output_file_path)
        """
        # Extract text
        if is_pdf:
            extractor = PdfTextExtractor()
        else:
            extractor = PlainTextExtractor()
        text = extractor.extract(source_path)

        external_hints = []
        if external_ontologies:
            external_hints = [ont_path.stem for ont_path in external_ontologies]

        generator = self._get_generator()

        if auto_validate:
            rdf_string = generator.generate_with_validation(text, external_hints, max_retries)
        else:
            rdf_string = generator.generate_once(text, external_hints)

        # Store and merge external ontologies if provided
        store = RdfStore()
        store.load_string(rdf_string)

        if external_ontologies:
            for ont_path in external_ontologies:
                ext_store = RdfStore()
                ext_store.load_file(ont_path)
                store.merge(ext_store.graph)

        # Save to file
        timestamp = tempfile.NamedTemporaryFile().name.split('/')[-1]
        output_path = settings.ontology_dir / f"ontology_{timestamp}.ttl"
        store.save(output_path)
        logger.info(f"Ontology saved to {output_path}")
        return rdf_string, output_path


class QueryDiagnosisUseCase:
    # ... (оставляем без изменений)
    def __init__(self, ontology_path: Path):
        self.ontology_path = ontology_path
        self.store = RdfStore()
        self.store.load_file(ontology_path)
        self.sparql_generator = None
        self.llm_client = None

    def _get_generator(self):
        if self.sparql_generator is None:
            from llm_client import get_llm_client
            self.llm_client = get_llm_client()
            self.sparql_generator = SparqlGenerator(self.llm_client)
        return self.sparql_generator

    def execute(self, symptoms: str) -> list:
        schema = self.store.get_schema_info()
        generator = self._get_generator()
        sparql = generator.generate(symptoms, schema)

        valid_syntax, err = SparqlValidator.validate_syntax(sparql)
        if not valid_syntax:
            raise RuntimeError(f"Generated SPARQL invalid syntax: {err}")

        valid_exec, exec_err, results = SparqlValidator.validate_execution(sparql, self.store.graph)
        if not valid_exec:
            logger.warning(f"SPARQL execution failed: {exec_err}. Falling back to simple query.")
            fallback_sparql = "SELECT DISTINCT ?disease WHERE { ?disease rdf:type :Disease . }"
            _, _, results = SparqlValidator.validate_execution(fallback_sparql, self.store.graph)

        ranked = Reasoner.rank_results(results)
        return ranked