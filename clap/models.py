"""Core data structures.

The whole point of clap is that the LLM may never assert a fact without a source
trail. These dataclasses encode that contract: a `Claim` cannot be constructed
without a `source_url` and a `source_type`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import date
from enum import Enum
from typing import Any


class SourceType(str, Enum):
    OFFICIAL_SITE = "official_site"
    NEWS = "news"
    REGISTRY = "registry"          # MCA / OpenCorporates / Tracxn legal entity
    REVIEW = "review"              # Trustpilot, app store, Google reviews
    FORUM = "forum"               # Reddit, Quora, communities
    SOCIAL = "social"
    JOB = "job"
    APP_STORE = "app_store"
    MARKETPLACE = "marketplace"
    PRESS_RELEASE = "press_release"
    OTHER = "other"


class TrustLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class UseFor(str, Enum):
    FACTS = "facts"
    SENTIMENT = "sentiment"
    HYPOTHESIS = "hypothesis"
    IGNORE = "ignore"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    MEDIUM_LOW = "medium_low"
    LOW = "low"


# Source-type -> default trust. Press releases are deliberately demoted: they are
# company-authored marketing, not independent reporting.
DEFAULT_TRUST: dict[SourceType, TrustLevel] = {
    SourceType.OFFICIAL_SITE: TrustLevel.HIGH,
    SourceType.REGISTRY: TrustLevel.HIGH,
    SourceType.NEWS: TrustLevel.MEDIUM,
    SourceType.MARKETPLACE: TrustLevel.MEDIUM,
    SourceType.APP_STORE: TrustLevel.MEDIUM,
    SourceType.REVIEW: TrustLevel.MEDIUM,
    SourceType.FORUM: TrustLevel.LOW,
    SourceType.SOCIAL: TrustLevel.LOW,
    SourceType.JOB: TrustLevel.MEDIUM,
    SourceType.PRESS_RELEASE: TrustLevel.LOW,
    SourceType.OTHER: TrustLevel.LOW,
}

DEFAULT_USE_FOR: dict[SourceType, UseFor] = {
    SourceType.OFFICIAL_SITE: UseFor.FACTS,
    SourceType.REGISTRY: UseFor.FACTS,
    SourceType.NEWS: UseFor.FACTS,
    SourceType.MARKETPLACE: UseFor.FACTS,
    SourceType.APP_STORE: UseFor.SENTIMENT,
    SourceType.REVIEW: UseFor.SENTIMENT,
    SourceType.FORUM: UseFor.SENTIMENT,
    SourceType.SOCIAL: UseFor.SENTIMENT,
    SourceType.JOB: UseFor.HYPOTHESIS,
    SourceType.PRESS_RELEASE: UseFor.HYPOTHESIS,
    SourceType.OTHER: UseFor.IGNORE,
}


@dataclass
class Source:
    """A candidate URL discovered for a company."""
    url: str
    title: str = ""
    source_type: SourceType = SourceType.OTHER
    trust_level: TrustLevel = TrustLevel.LOW
    use_for: UseFor = UseFor.IGNORE
    discovered_via: str = ""           # which query / provider surfaced it
    snippet: str = ""
    content_hash: str = ""             # set after extraction
    fetched_at: str = ""

    def to_row(self) -> dict[str, str]:
        return {
            "url": self.url,
            "title": self.title,
            "source_type": self.source_type.value,
            "trust_level": self.trust_level.value,
            "use_for": self.use_for.value,
            "discovered_via": self.discovered_via,
            "content_hash": self.content_hash,
            "fetched_at": self.fetched_at,
        }


@dataclass
class Claim:
    """A single extracted fact with a mandatory source trail."""
    field: str                         # e.g. "gmv", "founders", "monthly_active_users"
    value: str
    source_url: str
    source_type: SourceType
    extracted_at: str
    confidence: Confidence = Confidence.MEDIUM
    conflict_status: str = "no_conflict"
    reason: str = ""                   # why this confidence (e.g. "press release")

    def __post_init__(self) -> None:
        if not self.source_url:
            raise ValueError(f"Claim {self.field!r} has no source_url — forbidden.")
        if not isinstance(self.source_type, SourceType):
            self.source_type = SourceType(self.source_type)
        if not isinstance(self.confidence, Confidence):
            self.confidence = Confidence(self.confidence)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["source_type"] = self.source_type.value
        d["confidence"] = self.confidence.value
        return d


@dataclass
class Conflict:
    """Two or more claims for the same field that disagree."""
    field: str
    claims: list[dict[str, Any]] = field(default_factory=list)
    resolution: str = "verify_on_call"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CompanyInput:
    company_name: str
    website: str
    country: str = ""
    category: str = ""

    @property
    def slug(self) -> str:
        return self.company_name.strip().lower().replace(" ", "-").replace("/", "-")


def today() -> str:
    """Injectable 'now' — pipeline passes a fixed date so runs are reproducible."""
    return date.today().isoformat()


def dumps(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)
