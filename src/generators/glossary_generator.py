"""
Business Glossary Generator
=============================
Generates and organizes a comprehensive business glossary for SAP S/4HANA.
Combines LLM-generated terms with structured metadata to produce a
graph-ready business glossary.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class GlossaryTerm:
    """A single business glossary term."""
    term: str
    definition: str
    module: str
    category: str = ""  # Master Data, Transaction, Process, Organization, Document
    synonyms: list = field(default_factory=list)
    related_terms: list = field(default_factory=list)
    sap_tables: list = field(default_factory=list)
    sap_transactions: list = field(default_factory=list)
    example: str = ""
    domain: str = ""  # Business domain


class GlossaryGenerator:
    """
    Generates and manages the business glossary from crawled SAP data.
    """

    def __init__(self):
        self.terms: dict[str, GlossaryTerm] = {}
        self.categories: dict[str, list] = {}
        self.modules: dict[str, list] = {}

    def process_crawled_data(self, crawled_data: list[dict]) -> dict:
        """
        Process all crawled data to build the business glossary.
        """
        for module_data in crawled_data:
            module_code = module_data.get("module_code", "")
            glossary_data = module_data.get("glossary", {})

            if glossary_data:
                self._process_module_glossary(module_code, glossary_data)

            # Also extract terms from table business objects
            for table_data in module_data.get("tables", []):
                self._extract_terms_from_table(table_data, module_code)

        # Build cross-references between terms
        self._build_cross_references()

        return self.get_glossary()

    def _process_module_glossary(self, module_code: str, glossary_data: dict):
        """Process glossary terms for a module."""
        for term_data in glossary_data.get("terms", []):
            term_name = term_data.get("term", "")
            if not term_name:
                continue

            term = GlossaryTerm(
                term=term_name,
                definition=term_data.get("definition", ""),
                module=module_code,
                category=term_data.get("category", ""),
                synonyms=term_data.get("synonyms", []),
                related_terms=term_data.get("related_terms", []),
                sap_tables=term_data.get("sap_tables", []),
                sap_transactions=term_data.get("sap_transactions", []),
                example=term_data.get("example", ""),
            )

            # Use lowercase key for deduplication
            key = term_name.lower().strip()
            if key not in self.terms:
                self.terms[key] = term
            else:
                # Merge with existing term
                existing = self.terms[key]
                existing.synonyms = list(set(existing.synonyms + term.synonyms))
                existing.related_terms = list(set(existing.related_terms + term.related_terms))
                existing.sap_tables = list(set(existing.sap_tables + term.sap_tables))
                existing.sap_transactions = list(set(existing.sap_transactions + term.sap_transactions))

            # Index by category and module
            if term.category:
                self.categories.setdefault(term.category, []).append(key)
            self.modules.setdefault(module_code, []).append(key)

    def _extract_terms_from_table(self, table_data: dict, module_code: str):
        """Extract glossary terms from table business objects."""
        for bo in table_data.get("business_objects", []):
            key = bo.lower().strip()
            if key and key not in self.terms:
                self.terms[key] = GlossaryTerm(
                    term=bo,
                    definition=f"Business object represented in SAP table {table_data.get('table_name', '')}",
                    module=module_code,
                    category="Business Object",
                    sap_tables=[table_data.get("table_name", "")],
                )

    def _build_cross_references(self):
        """Build cross-references between related terms."""
        all_term_names = set(self.terms.keys())

        for key, term in self.terms.items():
            # Check if related_terms reference existing terms
            resolved_related = []
            for related in term.related_terms:
                related_key = related.lower().strip()
                if related_key in all_term_names:
                    resolved_related.append(related)
            term.related_terms = resolved_related

    def get_glossary(self) -> dict:
        """Return the complete glossary as a serializable dictionary."""
        return {
            "terms": {
                key: {
                    "term": t.term,
                    "definition": t.definition,
                    "module": t.module,
                    "category": t.category,
                    "synonyms": t.synonyms,
                    "related_terms": t.related_terms,
                    "sap_tables": t.sap_tables,
                    "sap_transactions": t.sap_transactions,
                    "example": t.example,
                }
                for key, t in self.terms.items()
            },
            "categories": self.categories,
            "modules": self.modules,
            "stats": {
                "total_terms": len(self.terms),
                "categories": len(self.categories),
                "modules_covered": len(self.modules),
            },
        }
