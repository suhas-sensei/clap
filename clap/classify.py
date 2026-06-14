"""Step 4: classify each discovered URL by source type, trust, and intended use.

Pure heuristics over the hostname + path — cheap, deterministic, and good enough
to route a URL to facts / sentiment / hypothesis / ignore before we spend any
extraction or LLM budget on it.
"""
from __future__ import annotations

from urllib.parse import urlparse

from .models import (
    DEFAULT_TRUST,
    DEFAULT_USE_FOR,
    Source,
    SourceType,
)

# host substring -> source type
_HOST_RULES: list[tuple[str, SourceType]] = [
    # registries / legal-entity data
    ("opencorporates.com", SourceType.REGISTRY),
    ("mca.gov.in", SourceType.REGISTRY),
    ("tracxn.com", SourceType.REGISTRY),
    ("thecompanycheck.com", SourceType.REGISTRY),
    ("zaubacorp.com", SourceType.REGISTRY),
    ("instafinancials.com", SourceType.REGISTRY),
    ("companyhouse.in", SourceType.REGISTRY),
    ("find-and-update.company-information.service.gov.uk", SourceType.REGISTRY),
    ("sec.gov", SourceType.REGISTRY),
    ("crunchbase.com", SourceType.REGISTRY),
    # reviews
    ("trustpilot.com", SourceType.REVIEW),
    ("g2.com", SourceType.REVIEW),
    ("mouthshut.com", SourceType.REVIEW),
    # app stores
    ("apps.apple.com", SourceType.APP_STORE),
    ("play.google.com", SourceType.APP_STORE),
    # forums / community
    ("reddit.com", SourceType.FORUM),
    ("quora.com", SourceType.FORUM),
    ("ycombinator.com", SourceType.FORUM),
    # social
    ("instagram.com", SourceType.SOCIAL),
    ("twitter.com", SourceType.SOCIAL),
    ("x.com", SourceType.SOCIAL),
    ("youtube.com", SourceType.SOCIAL),
    ("linkedin.com", SourceType.SOCIAL),
    # jobs
    ("linkedin.com/jobs", SourceType.JOB),
    ("naukri.com", SourceType.JOB),
    ("wellfound.com", SourceType.JOB),
    # marketplaces
    ("amazon.", SourceType.MARKETPLACE),
    ("flipkart.com", SourceType.MARKETPLACE),
    # news (Indian + global business press)
    ("economictimes.indiatimes.com", SourceType.NEWS),
    ("yourstory.com", SourceType.NEWS),
    ("entrackr.com", SourceType.NEWS),
    ("inc42.com", SourceType.NEWS),
    ("vccircle.com", SourceType.NEWS),
    ("business-standard.com", SourceType.NEWS),
    ("indianretailer.com", SourceType.NEWS),
    ("techcrunch.com", SourceType.NEWS),
    ("reuters.com", SourceType.NEWS),
]

# Press releases hide inside news domains — catch them by path.
_PRESS_RELEASE_MARKERS = ("press-release", "press-releases", "ani-press", "/prnewswire", "/businesswire")


def classify(source: Source, official_domain: str) -> Source:
    host = urlparse(source.url).netloc.removeprefix("www.").lower()
    path = urlparse(source.url).path.lower()
    full = host + path

    stype = SourceType.OTHER
    if official_domain and host.endswith(official_domain):
        stype = SourceType.OFFICIAL_SITE
    else:
        for needle, t in _HOST_RULES:
            if needle in full:
                stype = t
                break

    # Press-release override: a news host serving a press release is marketing.
    if stype in (SourceType.NEWS, SourceType.OTHER) and any(m in full for m in _PRESS_RELEASE_MARKERS):
        stype = SourceType.PRESS_RELEASE

    source.source_type = stype
    source.trust_level = DEFAULT_TRUST[stype]
    source.use_for = DEFAULT_USE_FOR[stype]
    return source
