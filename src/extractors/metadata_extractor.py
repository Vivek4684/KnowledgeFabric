"""
Metadata Extractor
===================
Extracts and organizes technical metadata from SAP S/4HANA entities:
- Table metadata (type, category, package)
- Field metadata (data types, domains, data elements)
- Technical attributes (buffering, delivery class, etc.)
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DataElement:
    """SAP Data Element metadata."""
    name: str
    description: str = ""
    domain: str = ""
    data_type: str = ""
    length: int = 0
    decimals: int = 0
    label_short: str = ""
    label_medium: str = ""
    label_long: str = ""


@dataclass
class Domain:
    """SAP Domain metadata."""
    name: str
    description: str = ""
    data_type: str = ""
    length: int = 0
    decimals: int = 0
    value_range: list = field(default_factory=list)
    fixed_values: list = field(default_factory=list)


@dataclass
class TableMetadata:
    """Complete metadata for an SAP table."""
    name: str
    description: str = ""
    module: str = ""
    delivery_class: str = ""  # A, C, L, G, E, S, W
    table_category: str = ""  # TRANSP, CLUSTER, POOL, VIEW
    buffering: str = ""
    package: str = ""
    created_by: str = "SAP"
    field_count: int = 0
    record_count_estimate: str = ""


class MetadataExtractor:
    """
    Extracts and organizes technical metadata from the ERM data.
    Produces metadata nodes suitable for the knowledge graph.
    """

    def __init__(self):
        self.data_elements: dict[str, DataElement] = {}
        self.domains: dict[str, Domain] = {}
        self.table_metadata: dict[str, TableMetadata] = {}

    def process_erm(self, erm_data: dict) -> dict:
        """
        Process ERM data to extract all technical metadata.
        Returns organized metadata ready for graph export.
        """
        for entity_name, entity_data in erm_data.get("entities", {}).items():
            # Extract table-level metadata
            self._extract_table_metadata(entity_name, entity_data)

            # Extract field-level metadata (data elements, domains)
            for attr in entity_data.get("attributes", []):
                self._extract_field_metadata(attr)

        return self.get_metadata()

    def _extract_table_metadata(self, table_name: str, entity_data: dict):
        """Extract table-level metadata."""
        category = entity_data.get("category", "")

        # Map category to delivery class
        delivery_class_map = {
            "Master Data": "A",
            "Transaction Data": "A",
            "Configuration": "C",
            "Text": "A",
            "Index": "A",
        }

        self.table_metadata[table_name] = TableMetadata(
            name=table_name,
            description=entity_data.get("description", ""),
            module=entity_data.get("module", ""),
            delivery_class=delivery_class_map.get(category, "A"),
            table_category="TRANSP",  # Default transparent table
            field_count=len(entity_data.get("attributes", [])),
        )

    def _extract_field_metadata(self, field_data: dict):
        """Extract data element and domain metadata from a field."""
        de_name = field_data.get("data_element", "")
        if de_name and de_name not in self.data_elements:
            self.data_elements[de_name] = DataElement(
                name=de_name,
                description=field_data.get("description", ""),
                domain=field_data.get("domain", ""),
                data_type=field_data.get("data_type", ""),
                length=field_data.get("length", 0),
            )

        domain_name = field_data.get("domain", "")
        if domain_name and domain_name not in self.domains:
            self.domains[domain_name] = Domain(
                name=domain_name,
                data_type=field_data.get("data_type", ""),
                length=field_data.get("length", 0),
            )

    def get_metadata(self) -> dict:
        """Return all metadata as a serializable dictionary."""
        return {
            "tables": {
                name: {
                    "name": tm.name,
                    "description": tm.description,
                    "module": tm.module,
                    "delivery_class": tm.delivery_class,
                    "table_category": tm.table_category,
                    "buffering": tm.buffering,
                    "package": tm.package,
                    "field_count": tm.field_count,
                }
                for name, tm in self.table_metadata.items()
            },
            "data_elements": {
                name: {
                    "name": de.name,
                    "description": de.description,
                    "domain": de.domain,
                    "data_type": de.data_type,
                    "length": de.length,
                    "decimals": de.decimals,
                }
                for name, de in self.data_elements.items()
            },
            "domains": {
                name: {
                    "name": d.name,
                    "description": d.description,
                    "data_type": d.data_type,
                    "length": d.length,
                    "decimals": d.decimals,
                    "fixed_values": d.fixed_values,
                }
                for name, d in self.domains.items()
            },
        }
