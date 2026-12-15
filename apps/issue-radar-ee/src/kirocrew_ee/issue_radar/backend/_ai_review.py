"""#661: the factory AI review verdict shown beside a closing merge request.

The issue page's "Closed by !N · AI review passed/blocked" informs a person's
approval, so the verdict must come from the factory's OWN review, not from any CI
job an author could add. The merger trusts exactly the jobs it configured
(``cfg.review_models`` in ``merger/factory-merger.py``, each ``ai-review-<slug>``);
this module mirrors that: the UI counts a job only when its name is one the
repository's ``factory.yml`` lists under ``review.models``. A repository with no
such config (or one that cannot be read) yields no job names, so the verdict is
omitted rather than guessed. The slug rule is the merger's ``review_job`` — the
same file the factory copies into every repository as
``.kcfactory/factory-merger.py`` — so it is a stable contract, not a private
detail duplicated here.

Both provider clients read their own forge (GitLab pipeline jobs, GitHub check
rollup) and share the two pure helpers here: which job names to trust, and how to
fold several jobs' outcomes into one verdict.
"""
from __future__ import annotations

import re
import time
from typing import Any

import yaml

#: How long a repository's configured review-model job names are cached, so the
#: issue page does not re-read ``factory.yml`` on every detail view.
_CONFIG_TTL_SEC = 300.0
_cache: dict[tuple[str, str, str], tuple[float, frozenset[str]]] = {}


def review_job_slug(model: str) -> str:
    """The CI job name of the review on one model — ``ai-review-<slug>``, the
    merger's ``review_job``: lower-cased, every run of non-alphanumerics a dash."""
    return "ai-review-" + re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def review_job_names(factory_yml_text: str) -> frozenset[str]:
    """The trusted ``ai-review-<slug>`` job names from a repository's ``factory.yml``
    text (``review.models``). Empty when the text does not parse, is not the expected
    shape, or lists no models — the caller then omits the verdict."""
    try:
        doc = yaml.safe_load(factory_yml_text)
    except yaml.YAMLError:
        return frozenset()
    if not isinstance(doc, dict):
        return frozenset()
    review = doc.get("review")
    models = review.get("models") if isinstance(review, dict) else None
    if not isinstance(models, list):
        return frozenset()
    return frozenset(review_job_slug(m) for m in models if isinstance(m, str) and m.strip())


def verdict_from_jobs(statuses: list[str]) -> str | None:
    """Fold the per-job verdicts of a head's configured review jobs into one word:
    ``"block"`` if any blocked, else ``"running"`` if any is still going, else
    ``"pass"`` if any passed, else ``None`` (no configured review job on the head).

    Each element of *statuses* is already one of ``"pass"``, ``"block"`` or
    ``"running"`` — the provider maps its own forge's job state to these."""
    s = set(statuses)
    if "block" in s:
        return "block"
    if "running" in s:
        return "running"
    if "pass" in s:
        return "pass"
    return None


def cached_review_jobs(key: tuple[str, str, str], read_text: Any) -> frozenset[str]:
    """The trusted job-name set for a repository, cached for :data:`_CONFIG_TTL_SEC`.

    *key* identifies the repository (owner, repo, host/``""``). *read_text* is a
    zero-argument callable that returns the repository's ``factory.yml`` text, or
    ``""`` when it cannot be read; it is called only on a cache miss."""
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and now - hit[0] < _CONFIG_TTL_SEC:
        return hit[1]
    names = review_job_names(read_text() or "")
    _cache[key] = (now, names)
    return names
