"""Clients of the data services shared by several sources.

Modules:
    wikidata: cached SPARQL queries to Wikidata.
"""

from .wikidata import SparqlClient

__all__ = ["SparqlClient"]
