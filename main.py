#!/usr/bin/env python3
"""
KnowledgeFabric - SAP S/4HANA Knowledge Graph Generator
=========================================================
Main orchestrator that runs the full pipeline:
  1. Crawl SAP documentation (using LLM + web)
  2. Extract Entity Relationship Model
  3. Extract technical metadata
  4. Generate business glossary
  5. Export to Neo4j (Cypher, CSV, JSON)
  6. Export to Neptune (Gremlin CSV, RDF N-Triples)

Usage:
  python main.py                      # Process all modules
  python main.py --modules FI,CO,MM   # Process specific modules
  python main.py --export neo4j       # Export only to Neo4j
  python main.py --export neptune     # Export only to Neptune
  python main.py --dry-run            # Show what would be processed
"""

import argparse
import json
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import load_config, OUTPUT_DIR, NEO4J_OUTPUT, NEPTUNE_OUTPUT
from src.crawlers.sap_docs_crawler import SAPDocsCrawler
from src.extractors.erm_extractor import ERMExtractor
from src.extractors.metadata_extractor import MetadataExtractor
from src.generators.glossary_generator import GlossaryGenerator
from src.exporters.neo4j_exporter import Neo4jExporter
from src.exporters.neptune_exporter import NeptuneExporter


def print_banner():
    """Print application banner."""
    print("""
╔══════════════════════════════════════════════════════════════╗
║           KnowledgeFabric v1.0                               ║
║   SAP S/4HANA Knowledge Graph Generator                      ║
║                                                              ║
║   Generates: Entity Relationship Model                       ║
║              Business Glossary                                ║
║              Technical Metadata                               ║
║                                                              ║
║   Exports:   Neo4j (Cypher/CSV/JSON)                         ║
║              AWS Neptune (Gremlin CSV / RDF N-Triples)        ║
╚══════════════════════════════════════════════════════════════╝
""")


def run_pipeline(modules: list[str] = None, export_target: str = "all",
                 dry_run: bool = False, verbose: bool = True):
    """
    Run the complete KnowledgeFabric pipeline.
    """
    start_time = time.time()

    # Load configuration
    config = load_config()
    if modules:
        config.modules_to_process = modules

    if verbose:
        print(f"\n  Configuration:")
        print(f"    LLM Provider: {config.llm.provider}")
        print(f"    LLM Model:    {config.llm.model}")
        print(f"    Modules:      {', '.join(config.modules_to_process)}")
        print(f"    Export:       {export_target}")
        print(f"    Output Dir:   {OUTPUT_DIR}")

    if dry_run:
        print("\n  [DRY RUN] Would process the following:")
        for module_code in config.modules_to_process:
            module_info = config.sap.modules.get(module_code, {})
            print(f"    - {module_code}: {module_info.get('name', 'Unknown')}")
            print(f"      Tables: {', '.join(module_info.get('key_tables', []))}")
        return

    # Validate API key
    if not config.llm.api_key:
        print("\n  [ERROR] No LLM API key configured!")
        print("  Set GEMINI_API_KEY or OPENAI_API_KEY in your environment or .env file.")
        print("  Get a free Gemini key at: https://aistudio.google.com/app/apikey")
        sys.exit(1)

    # ═══════════════════════════════════════════════════════════
    # STEP 1: Crawl SAP Documentation
    # ═══════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("  STEP 1: Crawling SAP Documentation")
    print("═" * 60)

    crawler = SAPDocsCrawler(config)
    crawled_data = crawler.crawl_all(config.modules_to_process)

    # Save raw crawled data
    raw_output = OUTPUT_DIR / "raw"
    raw_output.mkdir(parents=True, exist_ok=True)
    (raw_output / "crawled_data.json").write_text(
        json.dumps(crawled_data, indent=2, ensure_ascii=False)
    )
    print(f"\n  Raw data saved to: {raw_output / 'crawled_data.json'}")

    # ═══════════════════════════════════════════════════════════
    # STEP 2: Extract Entity Relationship Model
    # ═══════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("  STEP 2: Extracting Entity Relationship Model")
    print("═" * 60)

    erm_extractor = ERMExtractor()
    erm_data = erm_extractor.process_crawled_data(crawled_data)

    entities_count = len(erm_data.get("entities", {}))
    rels_count = len(erm_data.get("relationships", []))
    print(f"\n  Extracted: {entities_count} entities, {rels_count} relationships")

    # ═══════════════════════════════════════════════════════════
    # STEP 3: Extract Technical Metadata
    # ═══════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("  STEP 3: Extracting Technical Metadata")
    print("═" * 60)

    metadata_extractor = MetadataExtractor()
    metadata = metadata_extractor.process_erm(erm_data)

    de_count = len(metadata.get("data_elements", {}))
    dom_count = len(metadata.get("domains", {}))
    print(f"\n  Extracted: {de_count} data elements, {dom_count} domains")

    # ═══════════════════════════════════════════════════════════
    # STEP 4: Generate Business Glossary
    # ═══════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("  STEP 4: Generating Business Glossary")
    print("═" * 60)

    glossary_generator = GlossaryGenerator()
    glossary = glossary_generator.process_crawled_data(crawled_data)

    terms_count = glossary.get("stats", {}).get("total_terms", 0)
    print(f"\n  Generated: {terms_count} business terms")

    # ═══════════════════════════════════════════════════════════
    # STEP 5: Export to Graph Databases
    # ═══════════════════════════════════════════════════════════
    print("\n" + "═" * 60)
    print("  STEP 5: Exporting to Graph Databases")
    print("═" * 60)

    if export_target in ("all", "neo4j"):
        neo4j_exporter = Neo4jExporter(NEO4J_OUTPUT)
        neo4j_exporter.export_all(erm_data, metadata, glossary)

    if export_target in ("all", "neptune"):
        neptune_exporter = NeptuneExporter(NEPTUNE_OUTPUT)
        neptune_exporter.export_all(erm_data, metadata, glossary)

    # ═══════════════════════════════════════════════════════════
    # DONE
    # ═══════════════════════════════════════════════════════════
    elapsed = time.time() - start_time
    print("\n" + "═" * 60)
    print("  PIPELINE COMPLETE")
    print("═" * 60)
    print(f"\n  Time elapsed: {elapsed:.1f}s")
    print(f"  Entities:     {entities_count}")
    print(f"  Relationships:{rels_count}")
    print(f"  Glossary:     {terms_count} terms")
    print(f"  Metadata:     {de_count} data elements, {dom_count} domains")
    print(f"\n  Output directory: {OUTPUT_DIR}")
    if export_target in ("all", "neo4j"):
        print(f"    Neo4j:   {NEO4J_OUTPUT}")
    if export_target in ("all", "neptune"):
        print(f"    Neptune: {NEPTUNE_OUTPUT}")
    print()


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="KnowledgeFabric - SAP S/4HANA Knowledge Graph Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                           # Full run, all modules
  python main.py --modules FI,CO,MM        # Only FI, CO, MM modules
  python main.py --modules SD --export neo4j  # SD module, Neo4j only
  python main.py --dry-run                 # Preview without processing
        """
    )
    parser.add_argument(
        "--modules", "-m",
        type=str,
        default=None,
        help="Comma-separated list of SAP modules to process (e.g., FI,CO,MM,SD)"
    )
    parser.add_argument(
        "--export", "-e",
        choices=["all", "neo4j", "neptune"],
        default="all",
        help="Export target (default: all)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without making API calls"
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Reduce output verbosity"
    )

    args = parser.parse_args()

    print_banner()

    modules = None
    if args.modules:
        modules = [m.strip().upper() for m in args.modules.split(",")]

    run_pipeline(
        modules=modules,
        export_target=args.export,
        dry_run=args.dry_run,
        verbose=not args.quiet,
    )


if __name__ == "__main__":
    main()
