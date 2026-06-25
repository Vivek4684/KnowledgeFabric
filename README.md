# KnowledgeFabric

**SAP S/4HANA Knowledge Graph Generator**

An AI-powered agent that processes SAP S/4HANA documentation to generate Neo4j and AWS Neptune-compatible graph database files containing:

- **Entity Relationship Model** — Tables, fields, foreign keys, and cross-module relationships
- **Technical Metadata** — Data elements, domains, data types, and table categories
- **Business Glossary** — Business term definitions, synonyms, and SAP-to-business mappings

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                  KnowledgeFabric Agent                │
├─────────────────────────────────────────────────────┤
│                                                      │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐  │
│  │ Crawler  │───▶│Extractors│───▶│  Exporters   │  │
│  │(LLM+Web) │    │(ERM/Meta)│    │(Neo4j/Neptune)│ │
│  └──────────┘    └──────────┘    └──────────────┘  │
│       │                │                │           │
│       ▼                ▼                ▼           │
│  ┌──────────┐    ┌──────────┐    ┌──────────────┐  │
│  │  Gemini  │    │ Glossary │    │ Cypher/CSV   │  │
│  │  Vision  │    │Generator │    │ Gremlin/RDF  │  │
│  └──────────┘    └──────────┘    └──────────────┘  │
└─────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Prerequisites

- Python 3.10+
- A Gemini API key (free) or OpenAI API key

### 2. Setup

```bash
# Clone the repository
git clone https://github.com/Vivek4684/KnowledgeFabric.git
cd KnowledgeFabric

# Install dependencies
pip install -r requirements.txt

# Configure API key
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### 3. Run

```bash
# Process all SAP modules (FI, CO, MM, SD, PP, HCM, PM, QM, WM, PS)
python main.py

# Process specific modules only
python main.py --modules FI,CO,MM

# Export only to Neo4j
python main.py --modules SD --export neo4j

# Export only to Neptune
python main.py --modules MM --export neptune

# Dry run (preview without API calls)
python main.py --dry-run
```

## Output Structure

```
output/
├── raw/
│   └── crawled_data.json           # Raw LLM-generated SAP data
├── neo4j/
│   ├── cypher/
│   │   ├── 01_schema.cypher       # Constraints & indexes
│   │   ├── 02_modules.cypher      # SAP module nodes
│   │   ├── 03_tables.cypher       # Table/entity nodes
│   │   ├── 04_fields.cypher       # Field nodes
│   │   ├── 05_metadata.cypher     # Data elements & domains
│   │   ├── 06_glossary.cypher     # Business terms
│   │   ├── 07_relationships.cypher# All edges
│   │   └── full_import.cypher     # Combined script
│   ├── csv/
│   │   ├── nodes_modules.csv
│   │   ├── nodes_tables.csv
│   │   ├── nodes_fields.csv
│   │   ├── nodes_glossary.csv
│   │   ├── edges_belongs_to.csv
│   │   ├── edges_has_field.csv
│   │   └── edges_references.csv
│   └── import.json                 # APOC import format
└── neptune/
    ├── gremlin/
    │   ├── nodes_modules.csv       # Neptune bulk loader format
    │   ├── nodes_tables.csv
    │   ├── nodes_fields.csv
    │   ├── nodes_glossary.csv
    │   ├── nodes_data_elements.csv
    │   └── edges.csv
    └── rdf/
        └── knowledge_graph.nt      # RDF N-Triples (SPARQL)
```

## Loading into Neo4j

```cypher
// Option 1: Run the combined Cypher script
:source output/neo4j/cypher/full_import.cypher

// Option 2: Use LOAD CSV
LOAD CSV WITH HEADERS FROM 'file:///nodes_tables.csv' AS row
CREATE (t:Table {name: row.`name:ID`, description: row.description});
```

## Loading into AWS Neptune

```bash
# Use Neptune bulk loader with Gremlin CSV format
aws neptune start-loader \
  --source "s3://your-bucket/neptune/gremlin/" \
  --format "csv" \
  --iam-role-arn "arn:aws:iam::account:role/NeptuneLoadRole"
```

## SAP Modules Covered

| Module | Name | Key Areas |
|--------|------|-----------|
| FI | Financial Accounting | GL, AP, AR, Asset Accounting |
| CO | Controlling | Cost Centers, Profit Centers, Internal Orders |
| MM | Materials Management | Purchasing, Inventory, Material Master |
| SD | Sales & Distribution | Sales Orders, Deliveries, Billing |
| PP | Production Planning | BOM, Routing, Work Centers |
| HCM | Human Capital Management | Personnel, Payroll, Org Management |
| PM | Plant Maintenance | Equipment, Maintenance Orders |
| QM | Quality Management | Inspections, Notifications |
| WM | Warehouse Management | Storage, Transfer Orders |
| PS | Project System | WBS, Networks, Projects |

## Graph Schema

### Node Types
- `SAPModule` — SAP functional modules
- `Table` — SAP database tables
- `Field` — Table columns/fields
- `DataElement` — SAP data elements (semantic layer)
- `Domain` — SAP domains (technical layer)
- `BusinessTerm` — Business glossary terms
- `TransactionCode` — SAP transaction codes

### Edge Types
- `BELONGS_TO` — Table/Term belongs to a module
- `HAS_FIELD` — Table has a field
- `REFERENCES` — Foreign key reference
- `RELATED_TO` — General relationship
- `INTEGRATES_WITH` — Module integration
- `DEFINED_IN` — Term defined in a table
- `HAS_DOMAIN` — Data element has a domain
- `ACCESSED_BY` — Table accessed by transaction

## Configuration

Environment variables (set in `.env`):

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | LLM backend (gemini/openai) | gemini |
| `GEMINI_API_KEY` | Google Gemini API key | — |
| `OPENAI_API_KEY` | OpenAI API key (alternative) | — |
| `LLM_MODEL` | Model name | gemini-2.5-flash |

## License

MIT
