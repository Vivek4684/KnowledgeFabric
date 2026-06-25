"""
KnowledgeFabric Configuration
==============================
Central configuration for the SAP S/4HANA Knowledge Graph Generator.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

# Project root
PROJECT_ROOT = Path(__file__).parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
NEO4J_OUTPUT = OUTPUT_DIR / "neo4j"
NEPTUNE_OUTPUT = OUTPUT_DIR / "neptune"


@dataclass
class LLMConfig:
    """Configuration for LLM-based generation (Gemini/OpenAI)."""
    provider: str = os.environ.get("LLM_PROVIDER", "gemini")  # gemini or openai
    api_key: str = os.environ.get("GEMINI_API_KEY", "") or os.environ.get("OPENAI_API_KEY", "")
    model: str = os.environ.get("LLM_MODEL", "gemini-2.5-flash")
    temperature: float = 0.1
    max_tokens: int = 8192


@dataclass
class CrawlerConfig:
    """Configuration for SAP documentation crawling."""
    # SAP Help Portal base URLs
    sap_help_base: str = "https://help.sap.com/docs/SAP_S4HANA_ON_PREMISE"
    sap_api_hub: str = "https://api.sap.com"

    # Rate limiting
    request_delay: float = 1.0  # seconds between requests
    max_retries: int = 3
    timeout: int = 30

    # Caching
    cache_dir: Path = field(default_factory=lambda: PROJECT_ROOT / ".cache")
    use_cache: bool = True
    cache_ttl_hours: int = 168  # 1 week


@dataclass
class SAPModules:
    """SAP S/4HANA modules to process."""
    # Core modules with their key table prefixes
    modules: dict = field(default_factory=lambda: {
        "FI": {
            "name": "Financial Accounting",
            "description": "General Ledger, Accounts Payable/Receivable, Asset Accounting",
            "key_tables": ["BKPF", "BSEG", "SKA1", "SKB1", "LFA1", "LFB1", "KNA1", "KNB1",
                          "ANLA", "ANLZ", "BSIS", "BSAS", "BSID", "BSAD", "BSIK", "BSAK"],
        },
        "CO": {
            "name": "Controlling",
            "description": "Cost Center Accounting, Profit Center Accounting, Internal Orders",
            "key_tables": ["CSKS", "CSKA", "CEPC", "AUFK", "COBK", "COEP", "COSS", "COSP"],
        },
        "MM": {
            "name": "Materials Management",
            "description": "Purchasing, Inventory Management, Material Master",
            "key_tables": ["MARA", "MARC", "MARD", "MAKT", "EKKO", "EKPO", "EBAN",
                          "MKPF", "MSEG", "MCHB", "MBEW", "EINE", "EINA", "EKET"],
        },
        "SD": {
            "name": "Sales & Distribution",
            "description": "Sales Orders, Deliveries, Billing, Pricing",
            "key_tables": ["VBAK", "VBAP", "VBUK", "VBUP", "LIKP", "LIPS", "VBRK",
                          "VBRP", "KONV", "KNVV", "KNVP", "VBPA"],
        },
        "PP": {
            "name": "Production Planning",
            "description": "BOM, Routing, Work Centers, Production Orders",
            "key_tables": ["MAST", "STKO", "STPO", "PLKO", "PLPO", "CRHD", "AFKO",
                          "AFPO", "AFVC", "AFVV"],
        },
        "HCM": {
            "name": "Human Capital Management",
            "description": "Personnel Administration, Payroll, Organizational Management",
            "key_tables": ["PA0000", "PA0001", "PA0002", "PA0008", "HRP1000",
                          "HRP1001", "T500P", "T001P"],
        },
        "PM": {
            "name": "Plant Maintenance",
            "description": "Equipment, Functional Locations, Maintenance Orders",
            "key_tables": ["EQUI", "IFLOT", "AUFK", "AFIH", "ILOA", "JEST", "QMEL"],
        },
        "QM": {
            "name": "Quality Management",
            "description": "Inspection Lots, Quality Notifications, Quality Plans",
            "key_tables": ["QALS", "QAVE", "QMEL", "QMFE", "QAPO", "PLMK"],
        },
        "WM": {
            "name": "Warehouse Management",
            "description": "Storage Bins, Transfer Orders, Warehouse Structures",
            "key_tables": ["LQUA", "LTBK", "LTBP", "LAGP", "T300", "T301"],
        },
        "PS": {
            "name": "Project System",
            "description": "WBS Elements, Networks, Project Definitions",
            "key_tables": ["PROJ", "PRPS", "AUFK", "AFVC", "JEST"],
        },
    })


@dataclass
class GraphConfig:
    """Configuration for graph database output."""
    # Node labels/types
    node_types: list = field(default_factory=lambda: [
        "SAPModule",
        "Table",
        "Field",
        "DataElement",
        "Domain",
        "BusinessObject",
        "BusinessTerm",
        "TransactionCode",
        "Relationship",
    ])

    # Edge types
    edge_types: list = field(default_factory=lambda: [
        "BELONGS_TO",          # Table -> Module
        "HAS_FIELD",           # Table -> Field
        "REFERENCES",          # Field -> Table (FK)
        "USES_DATA_ELEMENT",   # Field -> DataElement
        "HAS_DOMAIN",          # DataElement -> Domain
        "RELATED_TO",          # Table -> Table
        "PART_OF",             # Table -> BusinessObject
        "DEFINED_BY",          # BusinessTerm -> BusinessObject
        "ACCESSED_BY",         # Table -> TransactionCode
        "DEPENDS_ON",          # Module -> Module
        "CHILD_OF",            # Hierarchy relationships
        "SYNONYM_OF",          # Glossary synonym links
    ])


@dataclass
class AppConfig:
    """Main application configuration."""
    llm: LLMConfig = field(default_factory=LLMConfig)
    crawler: CrawlerConfig = field(default_factory=CrawlerConfig)
    sap: SAPModules = field(default_factory=SAPModules)
    graph: GraphConfig = field(default_factory=GraphConfig)

    # Processing options
    modules_to_process: list = field(default_factory=lambda: [
        "FI", "CO", "MM", "SD", "PP", "HCM", "PM", "QM", "WM", "PS"
    ])
    parallel_workers: int = 4
    verbose: bool = True


def load_config() -> AppConfig:
    """Load configuration from environment and defaults."""
    return AppConfig()
