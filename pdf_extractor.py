from abc import ABC, abstractmethod
import pdfplumber
from loguru import logger

class TextExtractor(ABC):
    @abstractmethod
    def extract(self, source: str) -> str:
        pass

class PdfTextExtractor(TextExtractor):
    def extract(self, path: str) -> str:
        try:
            text = ""
            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if not text.strip():
                raise ValueError("No text extracted from PDF")
            return text
        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            raise RuntimeError(f"Failed to extract text from PDF: {e}")

class PlainTextExtractor(TextExtractor):
    def extract(self, source: str) -> str:
        with open(source, 'r', encoding='utf-8') as f:
            return f.read()