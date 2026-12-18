"""Find one fresh, niche-relevant topic for today's blog post.

Sources are free and do not need an API key:
1. Google Trends daily trending RSS for India.
2. Google News RSS top stories for India (English, then Hindi if needed).
3. At most 2 Google News keyword searches if nothing relevant trends.
4. Groq AI as the final fallback.

Google Custom Search is used only when its optional keys are configured.
"""

from __future__ import annotations

import html
import json
import logging
import re
import shutil
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import requests
from groq import Groq
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 20
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 BloggerAgent/1.0"
)

# The old Trends RSS endpoint is tried only if the new one fails.
TRENDS_FALLBACK_URL = (
    "https://trends.google.com/trends/trendingsearches/daily/rss"
    f"?geo={config.TRENDS_GEO}"
)


# Pre-compile keyword patterns once. For English keywords, word boundaries
# avoid matching "ai" inside words such as "said". Hindi keywords use simple
# substring matching so "परीक्षा" also matches "परीक्षाएं".
def _compile_keyword_pattern(keyword: str) -> re.Pattern[str]:
    keyword = keyword.lower()
    if keyword.isascii():
        return re.compile(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)")
    return re.compile(re.escape(keyword))


_KEYWORD_PATTERNS = [
    (keyword, _compile_keyword_pattern(keyword)) for keyword in config.NICHE_KEYWORDS
]


class TopicFinderError(Exception):
    """Raised when no topic can be found from any source."""


def _make_session() -> requests.Session:
    """Create a requests session that retries temporary network failures."""

    retry = Retry(
        total=2,
        connect=2,
        read=2,
        backoff_factor=0.8,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": USER_AGENT})
    return session


SESSION = _make_session()


def normalize_topic(topic: str) -> str:
    """Normalize a topic so small spelling/case differences count as repeats."""

    topic = html.unescape(topic).lower()
    topic = re.sub(r"[^\w\s]", " ", topic)
    return re.sub(r"\s+", " ", topic).strip()


def _is_used(topic: str, used_topics: set[str]) -> bool:
    return normalize_topic(topic) in used_topics


def _read_history_file(path: Path) -> list[dict[str, Any]]:
    """Read used_topics.json and support old string-only history files."""

    if not path.exists():
        return []

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        backup = path.with_suffix(".json.bak")
        shutil.copy2(path, backup)
        logger.warning(
            "used_topics.json is not valid JSON. A backup was saved to %s.",
            backup.name,
        )
        return []

    if isinstance(raw, dict):
        raw = raw.get("topics", [])

    if not isinstance(raw, list):
        logger.warning("used_topics.json should contain a list. Ignoring it.")
        return []

    history: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            history.append({"topic": item.strip()})
        elif isinstance(item, dict) and str(item.get("topic", "")).strip():
            history.append(item)
    return history


def load_used_topics(path: Path | None = None) -> set[str]:
    """Load normalized topics already used. The history file is auto-created."""

    path = path or config.USED_TOPICS_FILE
    if not path.exists():
        path.write_text("[]\n", encoding="utf-8")
        return set()

    return {
        normalize_topic(str(item["topic"]))
        for item in _read_history_file(path)
        if normalize_topic(str(item["topic"]))
    }


def save_used_topic(
    topic: str,
    post_url: str | None = None,
    path: Path | None = None,
) -> None:
    """Save a topic only after a successful publish/draft run."""

    path = path or config.USED_TOPICS_FILE
    history = _read_history_file(path)
    normalized = normalize_topic(topic)

    if any(normalize_topic(str(item["topic"])) == normalized for item in history):
        logger.info("Topic is already present in used_topics.json; not adding again.")
        return

    history.append(
        {
            "topic": topic,
            "used_on": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "url": post_url or "",
        }
    )

    # Write atomically so an interrupted run cannot corrupt the history file.
    temp_path = path.with_suffix(".json.tmp")
    temp_path.write_text(
        json.dumps(history, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(path)
    logger.info("Saved topic to %s", path.name)


def _fetch_rss(url: str, params: dict[str, str] | None = None) -> bytes | None:
    """Download an RSS feed, returning None instead of crashing on failure."""

    try:
        response = SESSION.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.content
    except requests.RequestException as exc:
        logger.warning("Could not load RSS feed %s: %s", url, exc)
        return None


def _strip_html(value: str | None) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _parse_published(raw_date: str | None) -> datetime:
    """Convert an RSS date to an aware UTC datetime."""

    if not raw_date:
        return datetime.min.replace(tzinfo=timezone.utc)
    try:
        parsed = parsedate_to_datetime(raw_date)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return datetime.min.replace(tzinfo=timezone.utc)


def _parse_rss_items(content: bytes, source_name: str) -> list[dict[str, Any]]:
    """Turn RSS XML into simple dictionaries we can filter and sort."""

    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        logger.warning("Could not parse RSS from %s: %s", source_name, exc)
        return []

    candidates: list[dict[str, Any]] = []
    for item in root.findall(".//item"):
        title = _strip_html(item.findtext("title"))
        if not title:
            continue

        source_element = item.find("source")
        publisher = _strip_html(
            source_element.text if source_element is not None else ""
        )
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -(len(publisher) + 3)].strip()

        link = (item.findtext("link") or "").strip()
        description = _strip_html(item.findtext("description"))
        published = _parse_published(item.findtext("pubDate"))

        candidates.append(
            {
                "topic": title,
                "url": link,
                "source": publisher or source_name,
                "summary": description[:500],
                "published": published,
            }
        )

    return candidates


def _is_niche_relevant(candidate: dict[str, Any]) -> bool:
    """Check the headline against the editable keyword list.

    Only the headline is checked. Google News RSS descriptions sometimes
    include links to unrelated related stories, which causes false matches.
    """

    text = str(candidate.get("topic", "")).lower()
    return any(pattern.search(text) for _, pattern in _KEYWORD_PATTERNS)


def _pick_freshest(
    candidates: list[dict[str, Any]],
    used_topics: set[str],
) -> dict[str, Any] | None:
    """Pick the newest relevant topic that is not already in history."""

    fresh = [
        candidate
        for candidate in candidates
        if _is_niche_relevant(candidate)
        and not _is_used(str(candidate.get("topic", "")), used_topics)
    ]
    if not fresh:
        return None
    return max(fresh, key=lambda candidate: candidate["published"])


def _fetch_trending_candidates() -> list[dict[str, Any]]:
    """Fetch Google Trends India plus English Google News India headlines."""

    candidates: list[dict[str, Any]] = []

    trends_content = _fetch_rss(config.TRENDS_RSS_URL)
    if not trends_content:
        trends_content = _fetch_rss(TRENDS_FALLBACK_URL)
    if trends_content:
        trends_items = _parse_rss_items(trends_content, "Google Trends India")
        logger.info("Google Trends returned %d headlines.", len(trends_items))
        candidates.extend(trends_items)

    news_content = _fetch_rss(config.NEWS_RSS_URL)
    if news_content:
        news_items = _parse_rss_items(news_content, "Google News India")
        logger.info("Google News (English) returned %d headlines.", len(news_items))
        candidates.extend(news_items)

    return candidates


def _fetch_hindi_news_candidates() -> list[dict[str, Any]]:
    """Fetch Hindi Google News India headlines as a second trending source."""

    content = _fetch_rss(config.NEWS_HINDI_RSS_URL)
    if not content:
        return []
    items = _parse_rss_items(content, "Google News India (Hindi)")
    logger.info("Google News (Hindi) returned %d headlines.", len(items))
    return items


def _search_google_news(
    query: str,
    used_topics: set[str],
) -> dict[str, Any] | None:
    """Search Google News RSS for a niche keyword and return the newest match."""

    # Google News supports a simple `when:` filter in the query string.
    params = {
        "q": f"{query} when:7d",
        "hl": "en-IN",
        "gl": "IN",
        "ceid": "IN:en",
    }
    content = _fetch_rss(config.NEWS_SEARCH_URL, params=params)
    if not content:
        return None

    items = _parse_rss_items(content, f"Google News search: {query}")
    logger.info("News search '%s' returned %d headlines.", query, len(items))
    return _pick_freshest(items, used_topics)


def _google_custom_search(used_topics: set[str]) -> dict[str, Any] | None:
    """Optional fallback using Google Custom Search, if keys are configured."""

    if not config.GOOGLE_API_KEY or not config.GOOGLE_CX:
        return None

    params = {
        "key": config.GOOGLE_API_KEY,
        "cx": config.GOOGLE_CX,
        "q": f"{config.NICHE} latest news India",
        "num": 5,
        "gl": "in",
        "dateRestrict": "d2",
    }

    try:
        response = SESSION.get(
            "https://www.googleapis.com/customsearch/v1",
            params=params,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        items = payload.get("items", []) if isinstance(payload, dict) else []
    except requests.HTTPError as exc:
        # Avoid logging the full exception because the API key is in the URL.
        status = exc.response.status_code if exc.response is not None else "unknown"
        logger.warning("Google Custom Search failed with HTTP %s.", status)
        return None
    except requests.RequestException as exc:
        logger.warning("Google Custom Search network error (%s).", type(exc).__name__)
        return None
    except ValueError as exc:
        logger.warning("Google Custom Search returned invalid JSON: %s", exc)
        return None

    for item in items:
        if not isinstance(item, dict):
            continue
        candidate = {
            "topic": _strip_html(item.get("title")),
            "url": item.get("link", ""),
            "source": "Google Custom Search",
            "summary": _strip_html(item.get("snippet")),
            "published": datetime.now(timezone.utc),
        }
        if (
            candidate["topic"]
            and _is_niche_relevant(candidate)
            and not _is_used(candidate["topic"], used_topics)
        ):
            return candidate
    return None


def _clean_ai_topic(raw_topic: str) -> str:
    """Remove common formatting from a model's topic response."""

    lines = [line.strip() for line in raw_topic.splitlines() if line.strip()]
    topic = lines[0] if lines else ""
    topic = re.sub(r"^\s*(?:\d+[\).\s-]+|[-*•]\s*)", "", topic)
    topic = re.sub(r"^(topic|title)\s*[:\-]\s*", "", topic, flags=re.IGNORECASE)
    topic = topic.strip(" \t\r\n\"'`*#-–—")
    return re.sub(r"\s+", " ", topic)


def _ai_topic(used_topics: set[str]) -> dict[str, Any]:
    """Ask Groq for one fresh topic if all news sources fail."""

    if not config.GROQ_API_KEY:
        raise TopicFinderError(
            "All topic sources failed and GROQ_API_KEY is not set, so an AI "
            "topic cannot be generated."
        )

    history = sorted(used_topics)[-30:]
    used_text = "\n".join(f"- {topic}" for topic in history) or "- (none yet)"
    prompt = f"""You suggest blog topics for an Indian audience.

Niche: {config.NICHE}

Suggest exactly ONE fresh, specific blog topic. It should be useful for
students or young professionals in India and connected to AI, technology,
free tools, jobs, internships, or career/education tips.

Do not repeat any topic from this used list:
{used_text}

Return only the topic text. No numbering, quotes, explanation, or markdown.
Use English or Hinglish in Roman script. Never use Devanagari script.
Keep it between 8 and 120 characters."""

    client = Groq(api_key=config.GROQ_API_KEY, max_retries=2, timeout=45)

    for attempt in range(1, 4):
        try:
            completion = client.chat.completions.create(
                model=config.GROQ_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You return only one short blog topic.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.9,
                max_tokens=80,
            )
            raw_topic = completion.choices[0].message.content or ""
        except Exception as exc:  # Groq raises several exception types.
            logger.warning("AI topic attempt %d failed: %s", attempt, exc)
            if attempt < 3:
                time.sleep(attempt)
            continue

        topic = _clean_ai_topic(raw_topic)
        if not 8 <= len(topic) <= 140:
            logger.warning("AI returned an invalid topic length. Retrying.")
            continue
        if re.search(r"[\u0900-\u097F]", topic):
            logger.warning("AI topic used Devanagari script. Retrying.")
            continue
        if _is_used(topic, used_topics):
            logger.warning("AI suggested an already used topic. Retrying.")
            continue

        return {
            "topic": topic,
            "url": "",
            "source": "Groq AI fallback",
            "summary": "",
            "published": datetime.now(timezone.utc),
        }

    raise TopicFinderError("Groq could not suggest a fresh topic after 3 tries.")


def _result(candidate: dict[str, Any], source: str) -> dict[str, str]:
    """Return the small public result dictionary used by main.py."""

    return {
        "topic": str(candidate["topic"]),
        "source": source,
        "url": str(candidate.get("url", "")),
        "published": candidate["published"].isoformat(),
    }


def find_topic(used_topics: set[str] | None = None) -> dict[str, str]:
    """Find today's topic using trending feeds, searches, then AI fallback."""

    used_topics = used_topics if used_topics is not None else load_used_topics()
    logger.info(
        "Looking for a fresh topic. %d topics are already used.", len(used_topics)
    )

    trending = _fetch_trending_candidates()
    chosen = _pick_freshest(trending, used_topics)
    if chosen:
        logger.info("Selected from trending news: %s", chosen["topic"])
        return _result(chosen, str(chosen["source"]))

    # The English feed did not have a match, so check the Hindi India feed too.
    hindi_news = _fetch_hindi_news_candidates()
    chosen = _pick_freshest(hindi_news, used_topics)
    if chosen:
        logger.info("Selected from Hindi trending news: %s", chosen["topic"])
        return _result(chosen, str(chosen["source"]))

    logger.info("No relevant trending topic found. Trying Google News searches.")
    searches_done = 0
    for query in config.NICHE_SEARCH_QUERIES[: config.MAX_SEARCHES_PER_RUN]:
        searches_done += 1
        chosen = _search_google_news(query, used_topics)
        if chosen:
            logger.info("Selected from news search: %s", chosen["topic"])
            return _result(chosen, str(chosen["source"]))

    logger.info(
        "Used %d of %d allowed news searches.",
        searches_done,
        config.MAX_SEARCHES_PER_RUN,
    )

    chosen = _google_custom_search(used_topics)
    if chosen:
        logger.info("Selected from Google Custom Search: %s", chosen["topic"])
        return _result(chosen, str(chosen["source"]))

    logger.info("News sources did not work. Asking Groq for a topic idea.")
    chosen = _ai_topic(used_topics)
    logger.info("Selected from AI fallback: %s", chosen["topic"])
    return _result(chosen, str(chosen["source"]))
