"""
SAP Documentation Crawler
==========================
Fetches and parses SAP S/4HANA documentation from web sources
including SAP Help Portal, SAP API Business Hub, and community resources.

Uses LLM (Gemini/OpenAI) to enrich extracted data with relationships
and business context when web sources are insufficient.
"""

import hashlib
import json
import os
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional

from config.settings import AppConfig, CrawlerConfig


class SAPDocsCrawler:
    """
    Crawls SAP documentation sources to extract table definitions,
    field information, relationships, and business context.
    """

    def __init__(self, config: AppConfig):
        self.config = config
        self.crawler_config = config.crawler
        self.cache_dir = self.crawler_config.cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(self, url: str) -> str:
        """Generate cache key from URL."""
        return hashlib.md5(url.encode()).hexdigest()

    def _get_cached(self, url: str) -> Optional[str]:
        """Retrieve cached response if available and not expired."""
        if not self.crawler_config.use_cache:
            return None
        cache_file = self.cache_dir / f"{self._cache_key(url)}.json"
        if cache_file.exists():
            data = json.loads(cache_file.read_text())
            # Check TTL
            cached_time = data.get("timestamp", 0)
            ttl_seconds = self.crawler_config.cache_ttl_hours * 3600
            if (time.time() - cached_time) < ttl_seconds:
                return data.get("content")
        return None

    def _set_cache(self, url: str, content: str):
        """Cache a response."""
        cache_file = self.cache_dir / f"{self._cache_key(url)}.json"
        cache_file.write_text(json.dumps({
            "url": url,
            "content": content,
            "timestamp": time.time(),
        }))

    def fetch_url(self, url: str) -> Optional[str]:
        """Fetch a URL with caching, rate limiting, and retry logic."""
        # Check cache first
        cached = self._get_cached(url)
        if cached:
            return cached

        for attempt in range(self.crawler_config.max_retries):
            try:
                time.sleep(self.crawler_config.request_delay)
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "KnowledgeFabric/1.0 SAP-Documentation-Crawler",
                        "Accept": "text/html,application/json",
                    }
                )
                with urllib.request.urlopen(req, timeout=self.crawler_config.timeout) as resp:
                    content = resp.read().decode("utf-8", errors="replace")
                    self._set_cache(url, content)
                    return content
            except (urllib.error.HTTPError, urllib.error.URLError, Exception) as e:
                if attempt == self.crawler_config.max_retries - 1:
                    print(f"  [WARN] Failed to fetch {url}: {e}")
                    return None
                time.sleep(2 ** attempt)  # Exponential backoff

        return None

    def get_table_info_from_llm(self, table_name: str, module: str, module_desc: str) -> dict:
        """
        Use LLM to generate comprehensive table information including
        fields, descriptions, relationships, and business context.
        """
        prompt = f"""You are an SAP S/4HANA technical expert. Provide detailed information about the SAP table '{table_name}' from the '{module}' ({module_desc}) module.

Return a JSON object with this exact structure:
{{
    "table_name": "{table_name}",
    "description": "Brief description of the table's purpose",
    "module": "{module}",
    "category": "Master Data|Transaction Data|Configuration|Text|Index",
    "fields": [
        {{
            "field_name": "FIELD_NAME",
            "data_element": "DATA_ELEMENT_NAME",
            "domain": "DOMAIN_NAME",
            "data_type": "CHAR|NUMC|DATS|TIMS|DEC|CURR|QUAN|INT4|STRING",
            "length": 10,
            "description": "Field description",
            "is_key": true/false,
            "is_nullable": true/false
        }}
    ],
    "primary_key": ["FIELD1", "FIELD2"],
    "foreign_keys": [
        {{
            "field": "LOCAL_FIELD",
            "references_table": "FOREIGN_TABLE",
            "references_field": "FOREIGN_FIELD",
            "relationship_type": "1:1|1:N|N:M"
        }}
    ],
    "related_tables": [
        {{
            "table": "RELATED_TABLE",
            "relationship": "Description of how they relate",
            "type": "parent|child|reference|extension"
        }}
    ],
    "transaction_codes": ["TCODE1", "TCODE2"],
    "business_objects": ["Business Object 1", "Business Object 2"],
    "business_context": "Explanation of how this table fits in business processes"
}}

Provide accurate SAP-specific information. Include at least the key fields and important foreign key relationships. Only return valid JSON, no markdown fences or extra text."""

        return self._call_llm(prompt)

    def get_module_relationships(self, module: str, module_info: dict) -> dict:
        """Use LLM to generate cross-module relationships."""
        tables_str = ", ".join(module_info["key_tables"][:10])
        prompt = f"""You are an SAP S/4HANA integration expert. For the '{module}' ({module_info['name']}) module with key tables [{tables_str}], describe how it integrates with other SAP modules.

Return a JSON object:
{{
    "module": "{module}",
    "integrations": [
        {{
            "target_module": "MODULE_CODE",
            "relationship": "Description of integration",
            "integration_points": ["Table or interface names"],
            "data_flow": "inbound|outbound|bidirectional",
            "business_process": "Which business process connects them"
        }}
    ],
    "key_business_processes": [
        {{
            "process_name": "Process Name",
            "description": "What the process does",
            "tables_involved": ["TABLE1", "TABLE2"],
            "steps": ["Step 1", "Step 2"]
        }}
    ]
}}

Only return valid JSON."""

        return self._call_llm(prompt)

    def get_business_glossary_for_module(self, module: str, module_info: dict) -> dict:
        """Use LLM to generate business glossary terms for a module."""
        prompt = f"""You are an SAP S/4HANA business analyst. Generate a comprehensive business glossary for the '{module}' ({module_info['name']}) module.

{module_info['description']}

Return a JSON object:
{{
    "module": "{module}",
    "terms": [
        {{
            "term": "Business Term",
            "definition": "Clear business definition accessible to non-technical users",
            "synonyms": ["Synonym 1", "Synonym 2"],
            "related_terms": ["Related Term 1"],
            "sap_tables": ["TABLE1", "TABLE2"],
            "sap_transactions": ["TCODE1"],
            "category": "Master Data|Transaction|Process|Organization|Document",
            "example": "Real-world example of this concept"
        }}
    ]
}}

Generate at least 15-20 key business terms for this module. Focus on terms that business users need to understand. Only return valid JSON."""

        return self._call_llm(prompt)

    def _call_llm(self, prompt: str) -> dict:
        """Call the configured LLM (Gemini or OpenAI) and parse JSON response."""
        llm_config = self.config.llm

        if llm_config.provider == "gemini":
            return self._call_gemini(prompt, llm_config)
        elif llm_config.provider == "openai":
            return self._call_openai(prompt, llm_config)
        else:
            raise ValueError(f"Unsupported LLM provider: {llm_config.provider}")

    def _call_gemini(self, prompt: str, llm_config) -> dict:
        """Call Google Gemini API."""
        api_key = llm_config.api_key
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY not set. Set it in .env or environment variables.\n"
                "Get a free key at: https://aistudio.google.com/app/apikey"
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{llm_config.model}:generateContent?key={api_key}"
        )

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": llm_config.temperature,
                "maxOutputTokens": llm_config.max_tokens,
            }
        }

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Gemini API error {exc.code}: {detail}")

        try:
            text = result["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError):
            return {}

        return self._parse_json_response(text)

    def _call_openai(self, prompt: str, llm_config) -> dict:
        """Call OpenAI API."""
        api_key = llm_config.api_key
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set.")

        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": llm_config.model,
            "messages": [
                {"role": "system", "content": "You are an SAP S/4HANA expert. Always respond with valid JSON only."},
                {"role": "user", "content": prompt}
            ],
            "temperature": llm_config.temperature,
            "max_tokens": llm_config.max_tokens,
        }

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI API error {exc.code}: {detail}")

        try:
            text = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError):
            return {}

        return self._parse_json_response(text)

    def _parse_json_response(self, text: str) -> dict:
        """Parse JSON from LLM response, handling markdown fences."""
        text = text.strip()
        # Remove markdown code fences
        if text.startswith("```"):
            text = re.sub(r"^```[a-z]*\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
            text = text.strip()

        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            # Try to find JSON object in the text
            match = re.search(r'\{[\s\S]*\}', text)
            if match:
                try:
                    return json.loads(match.group())
                except (json.JSONDecodeError, ValueError):
                    pass
            print(f"  [WARN] Could not parse LLM JSON response")
            return {}

    def crawl_module(self, module_code: str) -> dict:
        """
        Crawl all information for a single SAP module.
        Returns structured data with tables, fields, relationships, and glossary.
        """
        module_info = self.config.sap.modules.get(module_code)
        if not module_info:
            return {}

        print(f"\n{'='*60}")
        print(f"  Processing Module: {module_code} - {module_info['name']}")
        print(f"{'='*60}")

        result = {
            "module_code": module_code,
            "module_name": module_info["name"],
            "description": module_info["description"],
            "tables": [],
            "relationships": {},
            "glossary": {},
        }

        # 1. Get table definitions
        print(f"\n  [1/3] Extracting table definitions...")
        for table_name in module_info["key_tables"]:
            print(f"    Processing table: {table_name}")
            table_data = self.get_table_info_from_llm(table_name, module_code, module_info["name"])
            if table_data:
                result["tables"].append(table_data)

        # 2. Get module relationships
        print(f"\n  [2/3] Extracting module relationships...")
        result["relationships"] = self.get_module_relationships(module_code, module_info)

        # 3. Get business glossary
        print(f"\n  [3/3] Generating business glossary...")
        result["glossary"] = self.get_business_glossary_for_module(module_code, module_info)

        return result

    def crawl_all(self, modules: list[str] = None) -> list[dict]:
        """Crawl all configured modules."""
        if modules is None:
            modules = self.config.modules_to_process

        all_results = []
        for module_code in modules:
            try:
                result = self.crawl_module(module_code)
                if result:
                    all_results.append(result)
            except Exception as e:
                print(f"  [ERROR] Failed to process module {module_code}: {e}")
                continue

        return all_results
