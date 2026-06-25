"""
AWS Neptune Exporter
=====================
Generates Neptune-compatible output files:
  1. Gremlin CSV format (nodes + edges for Neptune bulk loader)
  2. RDF N-Triples format (for SPARQL-based Neptune)

Neptune Bulk Loader CSV format:
  - Nodes: ~id, ~label, property1, property2, ...
  - Edges: ~id, ~from, ~to, ~label, property1, ...
"""

import csv
import json
from pathlib import Path
from typing import Any


class NeptuneExporter:
    """Exports knowledge graph data to AWS Neptune-compatible formats."""

    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.gremlin_dir = output_dir / "gremlin"
        self.rdf_dir = output_dir / "rdf"
        self.gremlin_dir.mkdir(parents=True, exist_ok=True)
        self.rdf_dir.mkdir(parents=True, exist_ok=True)
        self._edge_counter = 0

    def export_all(self, erm_data: dict, metadata: dict, glossary: dict):
        """Export everything to Neptune format."""
        print("\n  [Neptune] Generating Gremlin CSV files...")
        self._generate_gremlin_nodes(erm_data, metadata, glossary)
        self._generate_gremlin_edges(erm_data, glossary)

        print("  [Neptune] Generating RDF N-Triples...")
        self._generate_rdf(erm_data, metadata, glossary)

        print(f"  [Neptune] Output written to: {self.output_dir}")

    def _next_edge_id(self) -> str:
        self._edge_counter += 1
        return f"e{self._edge_counter}"


    def _generate_gremlin_nodes(self, erm_data: dict, metadata: dict, glossary: dict):
        """Generate Neptune Gremlin CSV node files."""
        # Modules
        rows = []
        for code, info in erm_data.get("modules", {}).items():
            rows.append([
                f"module_{code}", "SAPModule",
                code, info.get("name", ""), info.get("description", "")
            ])
        self._write_csv(
            self.gremlin_dir / "nodes_modules.csv",
            ["~id", "~label", "code:String", "name:String", "description:String"],
            rows
        )

        # Tables
        rows = []
        for name, entity in erm_data.get("entities", {}).items():
            rows.append([
                f"table_{name}", "Table",
                name, entity.get("description", ""),
                entity.get("module", ""), entity.get("category", ""),
                entity.get("business_context", "")
            ])
        self._write_csv(
            self.gremlin_dir / "nodes_tables.csv",
            ["~id", "~label", "name:String", "description:String",
             "module:String", "category:String", "business_context:String"],
            rows
        )

        # Fields
        rows = []
        for table_name, entity in erm_data.get("entities", {}).items():
            for attr in entity.get("attributes", []):
                fname = attr.get("name", "")
                if fname:
                    rows.append([
                        f"field_{table_name}_{fname}", "Field",
                        fname, table_name, attr.get("description", ""),
                        attr.get("data_type", ""), str(attr.get("length", 0)),
                        str(attr.get("is_key", False)).lower(),
                        attr.get("data_element", ""), attr.get("domain", "")
                    ])
        self._write_csv(
            self.gremlin_dir / "nodes_fields.csv",
            ["~id", "~label", "name:String", "table:String",
             "description:String", "data_type:String", "length:Int",
             "is_key:Bool", "data_element:String", "domain:String"],
            rows
        )

        # Business Terms
        rows = []
        for key, term in glossary.get("terms", {}).items():
            term_id = f"term_{key.replace(' ', '_')}"
            rows.append([
                term_id, "BusinessTerm",
                term.get("term", ""), term.get("definition", ""),
                term.get("module", ""), term.get("category", ""),
                term.get("example", ""),
                ";".join(term.get("synonyms", []))
            ])
        self._write_csv(
            self.gremlin_dir / "nodes_glossary.csv",
            ["~id", "~label", "name:String", "definition:String",
             "module:String", "category:String", "example:String",
             "synonyms:String"],
            rows
        )

        # Data Elements
        rows = []
        for name, de in metadata.get("data_elements", {}).items():
            rows.append([
                f"de_{name}", "DataElement",
                name, de.get("description", ""),
                de.get("domain", ""), de.get("data_type", ""),
                str(de.get("length", 0))
            ])
        self._write_csv(
            self.gremlin_dir / "nodes_data_elements.csv",
            ["~id", "~label", "name:String", "description:String",
             "domain:String", "data_type:String", "length:Int"],
            rows
        )


    def _generate_gremlin_edges(self, erm_data: dict, glossary: dict):
        """Generate Neptune Gremlin CSV edge files."""
        edges = []

        # Table BELONGS_TO Module
        for name, entity in erm_data.get("entities", {}).items():
            module = entity.get("module", "")
            if module:
                edges.append([
                    self._next_edge_id(), f"table_{name}",
                    f"module_{module}", "BELONGS_TO"
                ])

        # Table HAS_FIELD Field
        for table_name, entity in erm_data.get("entities", {}).items():
            for attr in entity.get("attributes", []):
                fname = attr.get("name", "")
                if fname:
                    edges.append([
                        self._next_edge_id(), f"table_{table_name}",
                        f"field_{table_name}_{fname}", "HAS_FIELD"
                    ])

        # Table-to-table relationships
        for rel in erm_data.get("relationships", []):
            source = rel.get("source", "")
            target = rel.get("target", "")
            label = rel.get("label", "RELATED_TO")

            if source.startswith("MODULE_") and target.startswith("MODULE_"):
                src_id = f"module_{source.replace('MODULE_', '')}"
                tgt_id = f"module_{target.replace('MODULE_', '')}"
            else:
                src_id = f"table_{source}"
                tgt_id = f"table_{target}"

            edges.append([self._next_edge_id(), src_id, tgt_id, label])

        # Glossary BELONGS_TO Module
        for key, term in glossary.get("terms", {}).items():
            term_id = f"term_{key.replace(' ', '_')}"
            module = term.get("module", "")
            if module:
                edges.append([
                    self._next_edge_id(), term_id,
                    f"module_{module}", "BELONGS_TO"
                ])

            # Glossary DEFINED_IN Table
            for table in term.get("sap_tables", []):
                edges.append([
                    self._next_edge_id(), term_id,
                    f"table_{table}", "DEFINED_IN"
                ])

        self._write_csv(
            self.gremlin_dir / "edges.csv",
            ["~id", "~from", "~to", "~label"],
            edges
        )

    def _generate_rdf(self, erm_data: dict, metadata: dict, glossary: dict):
        """Generate RDF N-Triples format for SPARQL-based Neptune."""
        BASE = "http://sap.knowledge.fabric/"
        triples = []

        def uri(entity_type, name):
            safe_name = name.replace(" ", "_").replace("'", "")
            return f"<{BASE}{entity_type}/{safe_name}>"

        def literal(value):
            escaped = str(value).replace('"', '\\"').replace("\n", " ")
            return f'"{escaped}"'

        # Modules
        for code, info in erm_data.get("modules", {}).items():
            subj = uri("module", code)
            triples.append(f'{subj} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <{BASE}ontology/SAPModule> .')
            triples.append(f'{subj} <{BASE}ontology/code> {literal(code)} .')
            triples.append(f'{subj} <{BASE}ontology/name> {literal(info.get("name", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/description> {literal(info.get("description", ""))} .')

        # Tables
        for name, entity in erm_data.get("entities", {}).items():
            subj = uri("table", name)
            triples.append(f'{subj} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <{BASE}ontology/Table> .')
            triples.append(f'{subj} <{BASE}ontology/name> {literal(name)} .')
            triples.append(f'{subj} <{BASE}ontology/description> {literal(entity.get("description", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/module> {literal(entity.get("module", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/category> {literal(entity.get("category", ""))} .')

            module = entity.get("module", "")
            if module:
                triples.append(f'{subj} <{BASE}ontology/belongsTo> {uri("module", module)} .')

        # Relationships
        for rel in erm_data.get("relationships", []):
            source = rel.get("source", "")
            target = rel.get("target", "")
            label = rel.get("label", "relatedTo")

            if source.startswith("MODULE_"):
                src_uri = uri("module", source.replace("MODULE_", ""))
                tgt_uri = uri("module", target.replace("MODULE_", ""))
            else:
                src_uri = uri("table", source)
                tgt_uri = uri("table", target)

            triples.append(f'{src_uri} <{BASE}ontology/{label}> {tgt_uri} .')

        # Glossary Terms
        for key, term in glossary.get("terms", {}).items():
            subj = uri("term", term.get("term", key))
            triples.append(f'{subj} <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <{BASE}ontology/BusinessTerm> .')
            triples.append(f'{subj} <{BASE}ontology/name> {literal(term.get("term", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/definition> {literal(term.get("definition", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/module> {literal(term.get("module", ""))} .')
            triples.append(f'{subj} <{BASE}ontology/category> {literal(term.get("category", ""))} .')

        # Write N-Triples file
        (self.rdf_dir / "knowledge_graph.nt").write_text("\n".join(triples) + "\n")

    def _write_csv(self, filepath: Path, headers: list, rows: list):
        """Write a CSV file."""
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
