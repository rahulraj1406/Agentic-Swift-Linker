"""Simple, explicit Wikidata bootstrapping utilities for entity linking labs."""

from __future__ import annotations

import json
import re
import string
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
DEFAULT_USER_AGENT = "agentic-entity-linking-lab/0.1 (educational notebook)"
PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent.parent
QUERIES_DIR = PROJECT_ROOT / "queries"
DEFAULT_BOOTSTRAP_QUERY_PATH = QUERIES_DIR / "current_living_irish_office_holders.sparql"


def load_sparql_query(query_path: str | Path = DEFAULT_BOOTSTRAP_QUERY_PATH) -> str:
    """Load SPARQL query text from a version-controlled .sparql file."""
    return Path(query_path).read_text(encoding="utf-8").strip()


def execute_sparql_query(
    query: str,
    endpoint: str = DEFAULT_WIKIDATA_ENDPOINT,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: int = 60,
) -> list[dict[str, str]]:
    """Run a SPARQL query and return a simple row-oriented result set."""
    url = endpoint + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": user_agent,
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.load(response)

    rows: list[dict[str, str]] = []
    for binding in payload["results"]["bindings"]:
        row = {}
        for variable, value in binding.items():
            row[variable] = value.get("value", "")
        rows.append(row)
    return rows


def fetch_knowledge_base_from_query(
    query: str,
    *,
    endpoint: str = DEFAULT_WIKIDATA_ENDPOINT,
    timeout: int = 60,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    """Execute a SPARQL query and convert the rows into the local KB format.
    
    Automatically detects the query type and uses the appropriate KB builder:
    - If rows have "collaborator" column: uses build_knowledge_base_from_artist_query()
    - If rows have "person" column: uses build_knowledge_base()
    """
    rows = execute_sparql_query(query, endpoint=endpoint, timeout=timeout)
    
    if not rows:
        return rows, []
    
    # Detect which builder to use based on column names
    first_row = rows[0]
    if "collaborator" in first_row:
        kb = build_knowledge_base_from_artist_query(rows)
    elif "person" in first_row:
        kb = build_knowledge_base(rows)
    else:
        raise ValueError(f"Unknown query format. Expected 'person' or 'collaborator' column, got: {list(first_row.keys())}")
    
    return rows, kb


def build_knowledge_base(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Collapse raw query rows into explicit entity records."""
    entities_by_uri: dict[str, dict[str, Any]] = {}

    for row in rows:
        uri = row["person"]
        label = row["personLabel"]
        office = row.get("officeLabel", "")

        entity = entities_by_uri.setdefault(
            uri,
            {
                "uri": uri,
                "label": label,
                "surface_forms": [label],
                "current_offices": [],
                "metadata": {
                    "wikidata_id": uri.rsplit("/", 1)[-1],
                },
            },
        )

        if office and office not in entity["current_offices"]:
            entity["current_offices"].append(office)

    return sorted(entities_by_uri.values(), key=lambda entity: entity["label"].lower())


def build_knowledge_base_from_artist_query(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Build knowledge base from artist/collaborator query results.
    
    Handles queries where results have 'collaborator', 'collaboratorLabel', and 'collaborationType'.
    This is useful for music/artist domains.
    """
    entities_by_uri: dict[str, dict[str, Any]] = {}

    for row in rows:
        uri = row.get("collaborator", "")
        label = row.get("collaboratorLabel", "")
        collab_type = row.get("collaborationType", "")

        if not uri or not label:
            continue

        entity = entities_by_uri.setdefault(
            uri,
            {
                "uri": uri,
                "label": label,
                "surface_forms": [label],
                "collaboration_types": [],
                "metadata": {
                    "wikidata_id": uri.rsplit("/", 1)[-1],
                },
            },
        )

        if collab_type and collab_type not in entity["collaboration_types"]:
            entity["collaboration_types"].append(collab_type)

    return sorted(entities_by_uri.values(), key=lambda entity: entity["label"].lower())


def fetch_default_bootstrap_knowledge_base(
    *,
    endpoint: str = DEFAULT_WIKIDATA_ENDPOINT,
    query_path: str | Path = DEFAULT_BOOTSTRAP_QUERY_PATH,
    timeout: int = 60,
) -> tuple[str, list[dict[str, str]], list[dict[str, Any]]]:
    """Fetch the default educational KB bootstrap from a named .sparql file."""
    query = load_sparql_query(query_path)
    rows, knowledge_base = fetch_knowledge_base_from_query(
        query,
        endpoint=endpoint,
        timeout=timeout,
    )
    return query, rows, knowledge_base


def normalize_surface_form(text: str) -> str:
    """Normalize text for dictionary lookups."""
    collapsed = re.sub(r"\s+", " ", text.strip())
    return collapsed.casefold()


def remove_accents(text: str) -> str:
    """Remove diacritical marks (accents) from text."""
    nfd = unicodedata.normalize("NFD", text)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def normalize_for_fuzzy_matching(text: str) -> str:
    """Normalize text for fuzzy matching: lowercased, accents removed, minimal punctuation."""
    # Remove accents
    text = remove_accents(text)
    # Lowercase
    text = text.casefold()
    # Remove internal punctuation but keep spaces
    text = re.sub(r"[^\w\s]", "", text)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text.strip())
    return text


def build_surface_form_index(
    entities: list[dict[str, Any]],
    *,
    extra_surface_forms_by_uri: dict[str, list[str]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Build an explicit surface-form index from the KB entities."""
    index: dict[str, list[dict[str, Any]]] = {}
    extra_surface_forms_by_uri = extra_surface_forms_by_uri or {}

    for entity in entities:
        all_forms = list(entity.get("surface_forms", []))
        all_forms.extend(extra_surface_forms_by_uri.get(entity["uri"], []))

        deduped_forms = []
        seen = set()
        for form in all_forms:
            form = re.sub(r"\s+", " ", form.strip())
            if not form:
                continue
            normalized = normalize_surface_form(form)
            if normalized in seen:
                continue
            seen.add(normalized)
            deduped_forms.append(form)

        entity["surface_forms"] = deduped_forms

        for form in deduped_forms:
            normalized = normalize_surface_form(form)
            bucket = index.setdefault(normalized, [])
            if not any(existing["uri"] == entity["uri"] for existing in bucket):
                bucket.append(entity)

    return index


def _surface_form_pattern(surface_form: str) -> re.Pattern[str]:
    """Create a regex pattern that matches a surface form with flexible spacing."""
    parts = [re.escape(part) for part in surface_form.split()]
    body = r"\s+".join(parts)
    return re.compile(rf"(?<!\w){body}(?!\w)", flags=re.IGNORECASE)


def _fuzzy_surface_form_pattern(surface_form: str) -> re.Pattern[str]:
    """Create a regex pattern for fuzzy matching with accent/punctuation tolerance.
    
    This pattern matches text even with removed accents or slight punctuation differences.
    """
    normalized = normalize_for_fuzzy_matching(surface_form)
    # Create word boundaries that account for punctuation
    parts = normalized.split()
    # Build a pattern that allows optional punctuation between words
    pattern_parts = [re.escape(part) for part in parts]
    body = r"[^\w]*".join(pattern_parts)  # Allow optional non-word chars between parts
    return re.compile(rf"(?<!\w){body}(?!\w)", flags=re.IGNORECASE)


def annotate_text(
    text: str,
    surface_form_index: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Annotate spans via explicit string matching against the surface-form index."""
    candidates: list[dict[str, Any]] = []
    occupied_spans: list[tuple[int, int]] = []

    for normalized_surface_form, entities in sorted(
        surface_form_index.items(),
        key=lambda item: (-len(item[0]), item[0]),
    ):
        pattern = _surface_form_pattern(entities[0]["surface_forms"][0] if len(entities) == 1 else normalized_surface_form)
        literal_pattern = _surface_form_pattern(normalized_surface_form)
        patterns = [literal_pattern]

        literal_forms = []
        for entity in entities:
            for form in entity["surface_forms"]:
                if normalize_surface_form(form) == normalized_surface_form:
                    literal_forms.append(form)

        if literal_forms:
            patterns = [_surface_form_pattern(form) for form in sorted(set(literal_forms), key=len, reverse=True)]
        else:
            patterns = [pattern]

        for compiled in patterns:
            for match in compiled.finditer(text):
                start, end = match.span()
                if any(not (end <= left or start >= right) for left, right in occupied_spans):
                    continue

                unique_uri = entities[0]["uri"] if len(entities) == 1 else None
                candidates.append(
                    {
                        "start": start,
                        "end": end,
                        "text": match.group(0),
                        "normalized_surface_form": normalized_surface_form,
                        "uri": unique_uri,
                        "candidate_uris": [entity["uri"] for entity in entities],
                        "candidate_labels": [entity["label"] for entity in entities],
                    }
                )
                occupied_spans.append((start, end))

    return sorted(candidates, key=lambda item: (item["start"], item["end"]))


def annotate_text_with_fuzzy_matching(
    text: str,
    surface_form_index: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Annotate text with fuzzy matching that handles accents and punctuation.
    
    This version is more robust to variations in spelling, accents, and punctuation.
    """
    candidates: list[dict[str, Any]] = []
    occupied_spans: list[tuple[int, int]] = []
    
    # Normalize the input text for matching
    normalized_text = normalize_for_fuzzy_matching(text)
    
    for normalized_surface_form, entities in sorted(
        surface_form_index.items(),
        key=lambda item: (-len(item[0]), item[0]),
    ):
        # Try fuzzy pattern first
        fuzzy_pattern = _fuzzy_surface_form_pattern(normalized_surface_form)
        
        # Also try exact pattern
        literal_forms = []
        for entity in entities:
            for form in entity["surface_forms"]:
                if normalize_surface_form(form) == normalized_surface_form:
                    literal_forms.append(form)
        
        patterns_to_try = []
        if literal_forms:
            patterns_to_try.extend([_surface_form_pattern(form) for form in sorted(set(literal_forms), key=len, reverse=True)])
        patterns_to_try.append(fuzzy_pattern)
        
        for compiled in patterns_to_try:
            for match in compiled.finditer(text):
                start, end = match.span()
                if any(not (end <= left or start >= right) for left, right in occupied_spans):
                    continue
                
                unique_uri = entities[0]["uri"] if len(entities) == 1 else None
                candidates.append(
                    {
                        "start": start,
                        "end": end,
                        "text": match.group(0),
                        "normalized_surface_form": normalized_surface_form,
                        "uri": unique_uri,
                        "candidate_uris": [entity["uri"] for entity in entities],
                        "candidate_labels": [entity["label"] for entity in entities],
                    }
                )
                occupied_spans.append((start, end))
    
    return sorted(candidates, key=lambda item: (item["start"], item["end"]))


def fetch_wikidata_aliases(entity_uris: list[str], endpoint: str = DEFAULT_WIKIDATA_ENDPOINT) -> dict[str, list[str]]:
    """Fetch aliases from Wikidata for given entity URIs.
    
    Returns a dict mapping entity URIs to lists of aliases fetched from Wikidata.
    """
    if not entity_uris:
        return {}
    
    # Build SPARQL query to fetch aliases (skos:altLabel) for all entities
    entity_ids = " ".join([f"wd:{uri.rsplit('/', 1)[-1]}" for uri in entity_uris])
    
    alias_query = f"""
    SELECT ?entity ?alias WHERE {{
      VALUES ?entity {{ {entity_ids} }}
      ?entity skos:altLabel ?alias .
      FILTER(LANG(?alias) = "en")
    }}
    """
    
    try:
        rows = execute_sparql_query(alias_query, endpoint=endpoint, timeout=30)
    except Exception as e:
        print(f"Warning: Could not fetch Wikidata aliases: {e}")
        return {}
    
    aliases_by_uri: dict[str, list[str]] = {}
    for row in rows:
        entity_id = row.get("entity", "").rsplit("/", 1)[-1]
        alias = row.get("alias", "")
        if entity_id and alias:
            entity_uri = f"http://www.wikidata.org/entity/{entity_id}"
            if entity_uri not in aliases_by_uri:
                aliases_by_uri[entity_uri] = []
            if alias not in aliases_by_uri[entity_uri]:
                aliases_by_uri[entity_uri].append(alias)
    
    return aliases_by_uri
