"""
Neo4j Exporter
===============
Generates Neo4j-compatible output files:
  1. Cypher scripts (.cypher) - For direct execution in Neo4j
  2. CSV files - For neo4j-admin import or LOAD CSV
  3. JSON import file - For APOC import

Output structure:
  output/neo4j/
    ├── cypher/
    │   ├── 01_schema.cypher        (constraints & indexes)
    │   ├── 02_modules.cypher       (module nodes)
    │   ├── 03_tables.cypher        (table/entity nodes)
    │   ├── 04_fields.cypher        (field nodes)
    │   ├── 05_metadata.cypher      (data elements, domains)
    │   ├── 06_glossary.cypher      (business terms)
    │   ├── 07_relationships.cypher (all edges)
    │   └── full_import.cypher      (combined)
    ├── csv/
    │   ├── nodes_modules.csv
    │   ├── nodes_tables.csv
    │   ├── nodes_fields.csv
    │   ├── nodes_glossary.csv
    │   ├── edges_belongs_to.csv
    │   ├── edges_has_field.csv
    │   ├── edges_references.csv
    │   └── ...
    └── import.json
"""

import csv
import json
from pathlib import Path
from typing import Any


class Neo4jExporter:
    """Exports knowledge graph data to Neo4j-compatible formats."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.cypher_dir = output_dir / "cypher"
        self.csv_dir = output_dir / "csv"
        self.cypher_dir.mkdir(parents=True, exist_ok=True)
        self.csv_dir.mkdir(parents=True, exist_ok=True)

    def export_all(self, erm_data: dict, metadata: dict, glossary: dict):
        """Export everything to Neo4j format."""
        print("\n  [Neo4j] Generating Cypher scripts...")
        self._generate_schema_cypher()
        self._generate_module_cypher(erm_data)
        self._generate_table_cypher(erm_data)
        self._generate_field_cypher(erm_data)
        self._generate_metadata_cypher(metadata)
        self._generate_glossary_cypher(glossary)
        self._generate_relationship_cypher(erm_data)
        self._generate_full_import_cypher()

        print("  [Neo4j] Generating CSV import files...")
        self._generate_node_csvs(erm_data, metadata, glossary)
        self._generate_edge_csvs(erm_data, glossary)

        print("  [Neo4j] Generating JSON import file...")
        self._generate_json_import(erm_data, metadata, glossary)

        print(f"  [Neo4j] Output written to: {self.output_dir}")

    def _escape_cypher(self, text: str) -> str:
        """Escape a string for Cypher."""
        if not text:
            return ""
        return text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')

    def _generate_schema_cypher(self):
        """Generate schema constraints and indexes."""
        cypher = """// ============================================================
// SAP S/4HANA Knowledge Fabric - Schema Definition
// ============================================================
// Run this first to create constraints and indexes

// Uniqueness constraints
CREATE CONSTRAINT IF NOT EXISTS FOR (m:SAPModule) REQUIRE m.code IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (t:Table) REQUIRE t.name IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (f:Field) REQUIRE f.id IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (de:DataElement) REQUIRE de.name IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (d:Domain) REQUIRE d.name IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (bt:BusinessTerm) REQUIRE bt.name IS UNIQUE;
CREATE CONSTRAINT IF NOT EXISTS FOR (tc:TransactionCode) REQUIRE tc.code IS UNIQUE;

// Indexes for performance
CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.module);
CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.category);
CREATE INDEX IF NOT EXISTS FOR (f:Field) ON (f.table);
CREATE INDEX IF NOT EXISTS FOR (f:Field) ON (f.data_type);
CREATE INDEX IF NOT EXISTS FOR (bt:BusinessTerm) ON (bt.module);
CREATE INDEX IF NOT EXISTS FOR (bt:BusinessTerm) ON (bt.category);

// Full-text search indexes
CREATE FULLTEXT INDEX tableSearch IF NOT EXISTS FOR (t:Table) ON EACH [t.name, t.description];
CREATE FULLTEXT INDEX glossarySearch IF NOT EXISTS FOR (bt:BusinessTerm) ON EACH [bt.name, bt.definition];
"""
        (self.cypher_dir / "01_schema.cypher").write_text(cypher)

    def _generate_module_cypher(self, erm_data: dict):
        """Generate module node creation."""
        lines = ["// SAP Modules\n"]
        for code, info in erm_data.get("modules", {}).items():
            desc = self._escape_cypher(info.get("description", ""))
            name = self._escape_cypher(info.get("name", ""))
            lines.append(
                f"MERGE (m:SAPModule {{code: '{code}'}}) "
                f"SET m.name = '{name}', "
                f"m.description = '{desc}';\n"
            )
        (self.cypher_dir / "02_modules.cypher").write_text("".join(lines))

    def _generate_table_cypher(self, erm_data: dict):
        """Generate table node creation."""
        lines = ["// Tables/Entities\n"]
        for name, entity in erm_data.get("entities", {}).items():
            desc = self._escape_cypher(entity.get("description", ""))
            cat = self._escape_cypher(entity.get("category", ""))
            module = entity.get("module", "")
            context = self._escape_cypher(entity.get("business_context", ""))
            pk = json.dumps(entity.get("primary_key", []))

            lines.append(
                f"MERGE (t:Table {{name: '{name}'}}) "
                f"SET t.description = '{desc}', "
                f"t.module = '{module}', "
                f"t.category = '{cat}', "
                f"t.primary_key = {pk}, "
                f"t.business_context = '{context}';\n"
            )

            # Link to module
            if module:
                lines.append(
                    f"MATCH (t:Table {{name: '{name}'}}), (m:SAPModule {{code: '{module}'}}) "
                    f"MERGE (t)-[:BELONGS_TO]->(m);\n"
                )

            # Transaction codes
            for tcode in entity.get("transaction_codes", []):
                tcode_esc = self._escape_cypher(tcode)
                lines.append(
                    f"MERGE (tc:TransactionCode {{code: '{tcode_esc}'}});\n"
                    f"MATCH (t:Table {{name: '{name}'}}), (tc:TransactionCode {{code: '{tcode_esc}'}}) "
                    f"MERGE (t)-[:ACCESSED_BY]->(tc);\n"
                )

        (self.cypher_dir / "03_tables.cypher").write_text("".join(lines))

    def _generate_field_cypher(self, erm_data: dict):
        """Generate field node creation."""
        lines = ["// Fields\n"]
        for table_name, entity in erm_data.get("entities", {}).items():
            for attr in entity.get("attributes", []):
                field_name = attr.get("name", "")
                if not field_name:
                    continue
                field_id = f"{table_name}.{field_name}"
                desc = self._escape_cypher(attr.get("description", ""))
                de = self._escape_cypher(attr.get("data_element", ""))
                dom = self._escape_cypher(attr.get("domain", ""))

                lines.append(
                    f"MERGE (f:Field {{id: '{field_id}'}}) "
                    f"SET f.name = '{field_name}', "
                    f"f.table = '{table_name}', "
                    f"f.description = '{desc}', "
                    f"f.data_type = '{attr.get('data_type', '')}', "
                    f"f.length = {attr.get('length', 0)}, "
                    f"f.is_key = {str(attr.get('is_key', False)).lower()}, "
                    f"f.data_element = '{de}', "
                    f"f.domain = '{dom}';\n"
                )

                # Link field to table
                lines.append(
                    f"MATCH (t:Table {{name: '{table_name}'}}), (f:Field {{id: '{field_id}'}}) "
                    f"MERGE (t)-[:HAS_FIELD]->(f);\n"
                )

        (self.cypher_dir / "04_fields.cypher").write_text("".join(lines))

    def _generate_metadata_cypher(self, metadata: dict):
        """Generate data elements and domain nodes."""
        lines = ["// Data Elements and Domains\n"]

        for name, de in metadata.get("data_elements", {}).items():
            desc = self._escape_cypher(de.get("description", ""))
            dom = self._escape_cypher(de.get("domain", ""))
            lines.append(
                f"MERGE (de:DataElement {{name: '{self._escape_cypher(name)}'}}) "
                f"SET de.description = '{desc}', "
                f"de.domain = '{dom}', "
                f"de.data_type = '{de.get('data_type', '')}', "
                f"de.length = {de.get('length', 0)};\n"
            )

        for name, d in metadata.get("domains", {}).items():
            lines.append(
                f"MERGE (d:Domain {{name: '{self._escape_cypher(name)}'}}) "
                f"SET d.data_type = '{d.get('data_type', '')}', "
                f"d.length = {d.get('length', 0)};\n"
            )

        # Link data elements to domains
        for name, de in metadata.get("data_elements", {}).items():
            domain = de.get("domain", "")
            if domain:
                lines.append(
                    f"MATCH (de:DataElement {{name: '{self._escape_cypher(name)}'}}), "
                    f"(d:Domain {{name: '{self._escape_cypher(domain)}'}}) "
                    f"MERGE (de)-[:HAS_DOMAIN]->(d);\n"
                )

        (self.cypher_dir / "05_metadata.cypher").write_text("".join(lines))

    def _generate_glossary_cypher(self, glossary: dict):
        """Generate business term nodes and relationships."""
        lines = ["// Business Glossary Terms\n"]

        for key, term in glossary.get("terms", {}).items():
            name = self._escape_cypher(term.get("term", ""))
            definition = self._escape_cypher(term.get("definition", ""))
            module = term.get("module", "")
            category = self._escape_cypher(term.get("category", ""))
            example = self._escape_cypher(term.get("example", ""))
            synonyms = json.dumps(term.get("synonyms", []))

            lines.append(
                f"MERGE (bt:BusinessTerm {{name: '{name}'}}) "
                f"SET bt.definition = '{definition}', "
                f"bt.module = '{module}', "
                f"bt.category = '{category}', "
                f"bt.example = '{example}', "
                f"bt.synonyms = {synonyms};\n"
            )

            # Link to module
            if module:
                lines.append(
                    f"MATCH (bt:BusinessTerm {{name: '{name}'}}), (m:SAPModule {{code: '{module}'}}) "
                    f"MERGE (bt)-[:BELONGS_TO]->(m);\n"
                )

            # Link to related tables
            for table in term.get("sap_tables", []):
                table_esc = self._escape_cypher(table)
                lines.append(
                    f"MATCH (bt:BusinessTerm {{name: '{name}'}}), (t:Table {{name: '{table_esc}'}}) "
                    f"MERGE (bt)-[:DEFINED_IN]->(t);\n"
                )

        # Synonym relationships
        for key, term in glossary.get("terms", {}).items():
            name = self._escape_cypher(term.get("term", ""))
            for related in term.get("related_terms", []):
                related_esc = self._escape_cypher(related)
                lines.append(
                    f"MATCH (bt1:BusinessTerm {{name: '{name}'}}), "
                    f"(bt2:BusinessTerm {{name: '{related_esc}'}}) "
                    f"MERGE (bt1)-[:RELATED_TO]->(bt2);\n"
                )

        (self.cypher_dir / "06_glossary.cypher").write_text("".join(lines))

    def _generate_relationship_cypher(self, erm_data: dict):
        """Generate all relationship edges."""
        lines = ["// Relationships (Foreign Keys, References, etc.)\n"]

        for rel in erm_data.get("relationships", []):
            source = self._escape_cypher(rel.get("source", ""))
            target = self._escape_cypher(rel.get("target", ""))
            label = rel.get("label", "RELATED_TO")
            desc = self._escape_cypher(rel.get("description", ""))
            rel_type = rel.get("type", "")

            if source.startswith("MODULE_") and target.startswith("MODULE_"):
                # Module-to-module relationship
                src_code = source.replace("MODULE_", "")
                tgt_code = target.replace("MODULE_", "")
                lines.append(
                    f"MATCH (m1:SAPModule {{code: '{src_code}'}}), "
                    f"(m2:SAPModule {{code: '{tgt_code}'}}) "
                    f"MERGE (m1)-[:{label} {{description: '{desc}'}}]->(m2);\n"
                )
            else:
                # Table-to-table relationship
                lines.append(
                    f"MATCH (t1:Table {{name: '{source}'}}), "
                    f"(t2:Table {{name: '{target}'}}) "
                    f"MERGE (t1)-[:{label} {{description: '{desc}', "
                    f"type: '{rel_type}'}}]->(t2);\n"
                )

        (self.cypher_dir / "07_relationships.cypher").write_text("".join(lines))

    def _generate_full_import_cypher(self):
        """Combine all Cypher files into one."""
        combined = []
        for f in sorted(self.cypher_dir.glob("0*.cypher")):
            combined.append(f"// === {f.name} ===\n")
            combined.append(f.read_text())
            combined.append("\n\n")

        (self.cypher_dir / "full_import.cypher").write_text("".join(combined))

    def _generate_node_csvs(self, erm_data: dict, metadata: dict, glossary: dict):
        """Generate CSV files for node import."""
        # Modules CSV
        self._write_csv(
            self.csv_dir / "nodes_modules.csv",
            ["code:ID", "name", "description", ":LABEL"],
            [
                [code, info.get("name", ""), info.get("description", ""), "SAPModule"]
                for code, info in erm_data.get("modules", {}).items()
            ]
        )

        # Tables CSV
        self._write_csv(
            self.csv_dir / "nodes_tables.csv",
            ["name:ID", "description", "module", "category", "business_context", ":LABEL"],
            [
                [name, e.get("description", ""), e.get("module", ""),
                 e.get("category", ""), e.get("business_context", ""), "Table"]
                for name, e in erm_data.get("entities", {}).items()
            ]
        )

        # Fields CSV
        fields_rows = []
        for table_name, entity in erm_data.get("entities", {}).items():
            for attr in entity.get("attributes", []):
                field_name = attr.get("name", "")
                if field_name:
                    fields_rows.append([
                        f"{table_name}.{field_name}",
                        field_name, table_name,
                        attr.get("description", ""),
                        attr.get("data_type", ""),
                        str(attr.get("length", 0)),
                        str(attr.get("is_key", False)).lower(),
                        attr.get("data_element", ""),
                        "Field"
                    ])
        self._write_csv(
            self.csv_dir / "nodes_fields.csv",
            ["id:ID", "name", "table", "description", "data_type", "length:int", "is_key:boolean", "data_element", ":LABEL"],
            fields_rows
        )

        # Glossary CSV
        self._write_csv(
            self.csv_dir / "nodes_glossary.csv",
            ["name:ID", "definition", "module", "category", "example", ":LABEL"],
            [
                [t.get("term", ""), t.get("definition", ""), t.get("module", ""),
                 t.get("category", ""), t.get("example", ""), "BusinessTerm"]
                for t in glossary.get("terms", {}).values()
            ]
        )

    def _generate_edge_csvs(self, erm_data: dict, glossary: dict):
        """Generate CSV files for edge import."""
        # BELONGS_TO edges (Table -> Module)
        belongs_to = []
        for name, entity in erm_data.get("entities", {}).items():
            module = entity.get("module", "")
            if module:
                belongs_to.append([name, module, "BELONGS_TO"])
        self._write_csv(
            self.csv_dir / "edges_belongs_to.csv",
            [":START_ID", ":END_ID", ":TYPE"],
            belongs_to
        )

        # HAS_FIELD edges (Table -> Field)
        has_field = []
        for table_name, entity in erm_data.get("entities", {}).items():
            for attr in entity.get("attributes", []):
                field_name = attr.get("name", "")
                if field_name:
                    has_field.append([table_name, f"{table_name}.{field_name}", "HAS_FIELD"])
        self._write_csv(
            self.csv_dir / "edges_has_field.csv",
            [":START_ID", ":END_ID", ":TYPE"],
            has_field
        )

        # REFERENCES edges
        references = []
        for rel in erm_data.get("relationships", []):
            if not rel.get("source", "").startswith("MODULE_"):
                references.append([
                    rel.get("source", ""),
                    rel.get("target", ""),
                    rel.get("label", "RELATED_TO"),
                ])
        self._write_csv(
            self.csv_dir / "edges_references.csv",
            [":START_ID", ":END_ID", ":TYPE"],
            references
        )

    def _generate_json_import(self, erm_data: dict, metadata: dict, glossary: dict):
        """Generate a single JSON file for APOC import."""
        import_data = {
            "nodes": {
                "modules": list(erm_data.get("modules", {}).values()),
                "tables": list(erm_data.get("entities", {}).values()),
                "glossary_terms": list(glossary.get("terms", {}).values()),
                "data_elements": list(metadata.get("data_elements", {}).values()),
                "domains": list(metadata.get("domains", {}).values()),
            },
            "relationships": erm_data.get("relationships", []),
        }
        (self.output_dir / "import.json").write_text(
            json.dumps(import_data, indent=2, ensure_ascii=False)
        )

    def _write_csv(self, filepath: Path, headers: list, rows: list):
        """Write a CSV file."""
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
