"""Blogger Agent entry point.

Typical commands:
    python main.py --dry-run   # generate and save HTML only
    python main.py --draft     # publish as a Blogger draft
    python main.py             # publish publicly
"""

from __future__ import annotations

import argparse
import html
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import config
from blog_writer import BlogWriterError, write_blog_post
from blogger_publisher import BloggerPublisher, BloggerPublisherError
from image_fetcher import fetch_image
from topic_finder import (
    TopicFinderError,
    find_topic,
    load_used_topics,
    save_used_topic,
)

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:70] or "blog-post"


def save_output_file(
    post: dict[str, Any],
    content: str,
    topic_info: dict[str, str],
    output_dir: Path | None = None,
) -> Path:
    """Save a standalone HTML preview in output/ and return its path."""

    output_dir = output_dir or config.OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    date_prefix = datetime.now().strftime("%Y-%m-%d")
    base_name = f"{date_prefix}_{_slugify(post['title'])}"
    output_path = output_dir / f"{base_name}.html"
    counter = 2
    while output_path.exists():
        output_path = output_dir / f"{base_name}-{counter}.html"
        counter += 1

    safe_title = html.escape(post["title"])
    safe_description = html.escape(post["meta_description"], quote=True)
    safe_topic = html.escape(topic_info["topic"])
    safe_source = html.escape(topic_info["source"])
    labels = ", ".join(html.escape(label) for label in post["labels"])

    document = f"""<!DOCTYPE html>
<html lang="en-IN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{safe_description}">
  <title>{safe_title}</title>
  <style>
    body {{ font-family: Arial, sans-serif; line-height: 1.7; max-width: 800px;
            margin: 40px auto; padding: 0 20px; color: #222; }}
    h1 {{ line-height: 1.25; }}
    h2 {{ margin-top: 32px; }}
    img {{ max-width: 100%; height: auto; border-radius: 8px; }}
    .labels {{ color: #555; font-size: 14px; }}
  </style>
</head>
<body>
  <h1>{safe_title}</h1>
  <p class="labels">Labels: {labels}</p>
  <!-- Topic source: {safe_source} | Topic: {safe_topic} -->
  {content}
</body>
</html>
"""

    output_path.write_text(document, encoding="utf-8")
    return output_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find a trending topic, write a Hinglish blog, and publish it."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate the post and save HTML in output/, but do not publish.",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Publish to Blogger as a draft instead of a public post.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging()

    logger.info("Starting Blogger Agent.")
    if args.dry_run:
        logger.info("Dry-run mode: nothing will be sent to Blogger.")
    elif args.draft:
        logger.info("Draft mode: the post will be saved as a Blogger draft.")

    try:
        config.validate_config(publishing=not args.dry_run)
    except config.ConfigError as exc:
        logger.error("%s", exc)
        return 2

    used_topics = load_used_topics()
    post_number = len(used_topics) + 1
    include_portfolio = post_number % 2 == 1

    logger.info("Preparing blog post #%d.", post_number)
    logger.info(
        "Portfolio link will be %s.",
        "included" if include_portfolio else "left out",
    )

    try:
        topic_info = find_topic(used_topics)
        logger.info("Today's topic: %s", topic_info["topic"])
        logger.info("Topic source: %s", topic_info["source"])

        post = write_blog_post(
            topic_info["topic"],
            topic_info["source"],
            include_portfolio=include_portfolio,
        )
    except (TopicFinderError, BlogWriterError) as exc:
        logger.error("Could not create the blog post: %s", exc)
        return 1

    image = fetch_image(post["image_keyword"], alt_text=post["title"])
    content = f"{image['html']}\n{post['html_body']}" if image else post["html_body"]

    try:
        output_path = save_output_file(post, content, topic_info)
    except OSError as exc:
        logger.error("Could not save the HTML output: %s", exc)
        return 1

    logger.info("HTML preview saved to: %s", output_path)
    logger.info("Title: %s", post["title"])
    logger.info("Labels: %s", ", ".join(post["labels"]))
    logger.info("Word count: %d", post["word_count"])

    if args.dry_run:
        logger.info("Dry run complete. Nothing was posted.")
        print(f"\nSaved HTML: {output_path}")
        return 0

    try:
        publisher = BloggerPublisher()
        result = publisher.publish(
            title=post["title"],
            html_content=content,
            labels=post["labels"],
            draft=args.draft,
        )
    except BloggerPublisherError as exc:
        logger.error("Publishing failed: %s", exc)
        logger.error("Your generated HTML is still available at: %s", output_path)
        return 1

    try:
        save_used_topic(topic_info["topic"], result.get("url"))
    except OSError as exc:
        logger.error(
            "The post was published, but used_topics.json could not be updated: %s",
            exc,
        )

    logger.info("Success! The %s is ready.", "draft" if args.draft else "blog post")
    print(f"\nPost URL: {result['url']}")
    print(f"Saved HTML: {output_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        logger.warning("Stopped by user.")
        raise SystemExit(130)
    except Exception:
        logger.exception("Unexpected error.")
        raise SystemExit(1)
