"""Fetch one relevant landscape photo from Pixabay.

If anything goes wrong (missing key, no results, network error), the caller
continues without an image so the blog post can still be published.
"""

from __future__ import annotations

import html
import logging
import re

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

logger = logging.getLogger(__name__)

PIXABAY_URL = "https://pixabay.com/api/"
REQUEST_TIMEOUT = 25


def _make_session() -> requests.Session:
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
    return session


SESSION = _make_session()


def fetch_image(keyword: str, alt_text: str | None = None) -> dict[str, str] | None:
    """Return an image URL and ready-to-insert HTML, or None."""

    keyword = re.sub(r"\s+", " ", keyword or "").strip()
    if not keyword:
        logger.warning("No image keyword provided; skipping the image.")
        return None

    if not config.PIXABAY_API_KEY:
        logger.warning("PIXABAY_API_KEY is missing; continuing without an image.")
        return None

    params = {
        "key": config.PIXABAY_API_KEY,
        "q": keyword[:100],
        "image_type": "photo",
        "orientation": "horizontal",
        "safesearch": "true",
        "order": "popular",
        "per_page": 3,
        "lang": "en",
    }

    try:
        response = SESSION.get(PIXABAY_URL, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        data = response.json()
    except requests.HTTPError as exc:
        # Do not log the full exception/URL because the Pixabay key is in the
        # query string.
        status = exc.response.status_code if exc.response is not None else "unknown"
        logger.warning("Pixabay request failed with HTTP %s.", status)
        return None
    except requests.RequestException as exc:
        logger.warning("Pixabay network error (%s).", type(exc).__name__)
        return None
    except ValueError as exc:
        logger.warning("Pixabay returned invalid JSON: %s", exc)
        return None

    hits = data.get("hits") if isinstance(data, dict) else None
    if not isinstance(hits, list) or not hits or not isinstance(hits[0], dict):
        logger.info("No Pixabay image found for '%s'.", keyword)
        return None

    image = hits[0]
    image_url = (
        image.get("largeImageURL")
        or image.get("webformatURL")
        or image.get("previewURL")
        or ""
    )
    if not image_url:
        logger.warning("Pixabay returned an image without a usable URL.")
        return None

    alt = re.sub(r"\s+", " ", alt_text or keyword).strip()[:125]
    safe_url = html.escape(image_url, quote=True)
    safe_alt = html.escape(alt, quote=True)

    image_html = (
        f'<p><img src="{safe_url}" alt="{safe_alt}" '
        'style="max-width:100%; height:auto;" /></p>\n'
        "<p>Image from Pixabay</p>"
    )

    logger.info("Found a Pixabay image for '%s'.", keyword)
    return {
        "image_url": image_url,
        "alt_text": alt,
        "credit": "Image from Pixabay",
        "html": image_html,
    }
