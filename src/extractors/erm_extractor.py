"""
Entity Relationship Model Extractor
=====================================
Processes crawled SAP data to build a comprehensive Entity Relationship Model.
Identifies entities (tables), attributes (fields), and relationships (FKs/references).
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Attribute:
    """Represents a field/column in a table."""
    name: str
    data_element: str = ""
    domain: str = ""
    data_type: str = ""
    length: int = 0
    description: str = ""
    is_key: bool = False
    is_nullable: bool = True


@dataclass
class Relationship:
    """Represents a relationship between two entities."""
    source_entity: str
    target_entity: str
    source_field: str = ""
    target_field: str = ""
    relationship_type: str = "1:N"  # 1:1, 1:N, N:M
    label: str = "REFERENCES"
    description: str = ""


@dataclass
class Entity:
    """Represents a table/entity in the ERM."""
    name: str
    module: str
    description: str = ""
    category: str = ""  # Master Data, Transaction Data, etc.
    attributes: list = field(default_factory=list)
    primary_key: list = field(default_factory=list)
    relationships: list = field(default_factory=list)
    transaction_codes: list = field(default_factory=list)
    business_objects: list = field(default_factory=list)
    business_context: str = ""


class ERMExtractor:
    """
    Extracts and builds the Entity Relationship Model from crawled SAP data.
    """

    def __init__(self):
        self.entities: dict[str, Entity] = {}
        self.relationships: list[Relationship] = []
        self.modules: dict[str, dict] = {}

    def process_crawled_data(self, crawled_data: list[dict]) -> dict:
        """
        Process all crawled module data and build the ERM.
        Returns structured ERM data ready for graph export.
        """
        for module_data in crawled_data:
            self._process_module(module_data)

        # Build cross-references
        self._resolve_relationships()

        return self.get_erm()

    def _process_module(self, module_data: dict):
        """Process a single module's crawled data."""
        module_code = module_data.get("module_code", "")
        module_name = module_data.get("module_name", "")

        self.modules[module_code] = {
            "code": module_code,
            "name": module_name,
            "description": module_data.get("description", ""),
        }

        # Process tables
        for table_data in module_data.get("tables", []):
            entity = self._extract_entity(table_data, module_code)
            if entity:
                self.entities[entity.name] = entity

        # Process module-level relationships
        relationships_data = module_data.get("relationships", {})
        if relationships_data:
            self._process_module_relationships(module_code, relationships_data)

    def _extract_entity(self, table_data: dict, module_code: str) -> Optional[Entity]:
        """Extract an Entity from table data."""
        table_name = table_data.get("table_name", "")
        if not table_name:
            return None

        # Extract attributes
        attributes = []
        for field_data in table_data.get("fields", []):
            attr = Attribute(
                name=field_data.get("field_name", ""),
                data_element=field_data.get("data_element", ""),
                domain=field_data.get("domain", ""),
                data_type=field_data.get("data_type", ""),
                length=field_data.get("length", 0),
                description=field_data.get("description", ""),
                is_key=field_data.get("is_key", False),
                is_nullable=field_data.get("is_nullable", True),
            )
            if attr.name:
                attributes.append(attr)

        # Extract relationships from foreign keys
        relationships = []
        for fk in table_data.get("foreign_keys", []):
            rel = Relationship(
                source_entity=table_name,
                target_entity=fk.get("references_table", ""),
                source_field=fk.get("field", ""),
                target_field=fk.get("references_field", ""),
                relationship_type=fk.get("relationship_type", "1:N"),
                label="REFERENCES",
                description=f"{table_name}.{fk.get('field', '')} -> {fk.get('references_table', '')}.{fk.get('references_field', '')}",
            )
            if rel.target_entity:
                relationships.append(rel)
                self.relationships.append(rel)

        # Extract related table relationships
        for related in table_data.get("related_tables", []):
            rel_type_map = {
                "parent": "CHILD_OF",
                "child": "HAS_CHILD",
                "reference": "REFERENCES",
                "extension": "EXTENDS",
            }
            rel = Relationship(
                source_entity=table_name,
                target_entity=related.get("table", ""),
                label=rel_type_map.get(related.get("type", ""), "RELATED_TO"),
                description=related.get("relationship", ""),
            )
            if rel.target_entity:
                relationships.append(rel)
                self.relationships.append(rel)

        entity = Entity(
            name=table_name,
            module=module_code,
            description=table_data.get("description", ""),
            category=table_data.get("category", ""),
            attributes=attributes,
            primary_key=table_data.get("primary_key", []),
            relationships=relationships,
            transaction_codes=table_data.get("transaction_codes", []),
            business_objects=table_data.get("business_objects", []),
            business_context=table_data.get("business_context", ""),
        )

        return entity

    def _process_module_relationships(self, module_code: str, relationships_data: dict):
        """Process module-level integration relationships."""
        for integration in relationships_data.get("integrations", []):
            target_module = integration.get("target_module", "")
            if target_module:
                rel = Relationship(
                    source_entity=f"MODULE_{module_code}",
                    target_entity=f"MODULE_{target_module}",
                    label="INTEGRATES_WITH",
                    description=integration.get("relationship", ""),
                )
                self.relationships.append(rel)

    def _resolve_relationships(self):
        """
        Resolve and deduplicate relationships,
        ensuring both ends reference known entities.
        """
        resolved = []
        seen = set()

        for rel in self.relationships:
            key = (rel.source_entity, rel.target_entity, rel.label)
            if key not in seen:
                seen.add(key)
                resolved.append(rel)

        self.relationships = resolved

    def get_erm(self) -> dict:
        """Return the complete ERM as a serializable dictionary."""
        return {
            "modules": self.modules,
            "entities": {
                name: {
                    "name": entity.name,
                    "module": entity.module,
                    "description": entity.description,
                    "category": entity.category,
                    "attributes": [
                        {
                            "name": a.name,
                            "data_element": a.data_element,
                            "domain": a.domain,
                            "data_type": a.data_type,
                            "length": a.length,
                            "description": a.description,
                            "is_key": a.is_key,
                            "is_nullable": a.is_nullable,
                        }
                        for a in entity.attributes
                    ],
                    "primary_key": entity.primary_key,
                    "transaction_codes": entity.transaction_codes,
                    "business_objects": entity.business_objects,
                    "business_context": entity.business_context,
                }
                for name, entity in self.entities.items()
            },
            "relationships": [
                {
                    "source": r.source_entity,
                    "target": r.target_entity,
                    "source_field": r.source_field,
                    "target_field": r.target_field,
                    "type": r.relationship_type,
                    "label": r.label,
                    "description": r.description,
                }
                for r in self.relationships
            ],
        }
