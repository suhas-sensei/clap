"""Runtime configuration — all via environment variables, no secrets in code.

    ANTHROPIC_API_KEY   required for the LLM claim-extraction + outreach steps
    TAVILY_API_KEY      optional — source discovery via Tavily
    EXA_API_KEY         optional — source discovery via Exa
    NEWSAPI_KEY         optional — news discovery via NewsAPI
    JINA_API_KEY        optional — higher rate limits for the Jina Reader fallback

If no discovery provider key is present, clap falls back to a deterministic
"seed" discoverer that uses the official site + a hand-curated query ladder so
the pipeline still runs end-to-end offline-ish (you supply candidate URLs).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

# Politeness: the spec is emphatic about rate-limiting and respecting robots/TOS.
DEFAULT_USER_AGENT = (
    "clap-research/0.1 (+company-intelligence; respectful crawler; "
    "contact: set CLAP_CONTACT env)"
)
REQUEST_TIMEOUT = 25.0
RATE_LIMIT_SECONDS = 2.0          # min delay between requests to the same host
MAX_PAGES_PER_COMPANY = 40        # hard cap — we build briefs, not encyclopedias
LLM_MODEL = "claude-opus-4-8"     # source-grounded extraction wants a strong model
JINA_READER_BASE = "https://r.jina.ai/"   # prepend to a URL -> clean LLM-ready markdown


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str | None
    tavily_api_key: str | None
    exa_api_key: str | None
    newsapi_key: str | None
    jina_api_key: str | None
    contact: str
    respect_robots: bool

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            tavily_api_key=os.getenv("TAVILY_API_KEY"),
            exa_api_key=os.getenv("EXA_API_KEY"),
            newsapi_key=os.getenv("NEWSAPI_KEY"),
            jina_api_key=os.getenv("JINA_API_KEY"),
            contact=os.getenv("CLAP_CONTACT", "unset"),
            respect_robots=os.getenv("CLAP_RESPECT_ROBOTS", "1") != "0",
        )

    @property
    def has_discovery_provider(self) -> bool:
        return bool(self.tavily_api_key or self.exa_api_key or self.newsapi_key)
