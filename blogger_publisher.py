"""Publish a post to Blogger using the Blogger API v3 and OAuth 2.0.

The first local run opens a browser for Google consent and saves a reusable
refresh token in token.json. Later runs load and refresh that token silently.

For GitHub Actions, the token can be supplied as the BLOGGER_TOKEN_JSON
environment variable instead of a file.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/blogger"]
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_PUBLISH_ATTEMPTS = 3


class BloggerPublisherError(Exception):
    """Raised when authentication or publishing fails."""


def _json_from_environment(variable_name: str) -> dict[str, Any] | None:
    raw = os.getenv(variable_name, "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BloggerPublisherError(
            f"{variable_name} is not valid JSON. Paste the full JSON file contents."
        ) from exc
    if not isinstance(data, dict):
        raise BloggerPublisherError(f"{variable_name} must contain a JSON object.")
    return data


class BloggerPublisher:
    """Handles Blogger authentication and post creation."""

    def __init__(
        self,
        blog_id: str | None = None,
        token_file: Path | None = None,
        client_secret_file: Path | None = None,
    ) -> None:
        self.blog_id = (blog_id or config.BLOG_ID).strip()
        self.token_file = token_file or config.TOKEN_FILE
        self.client_secret_file = client_secret_file or config.CLIENT_SECRET_FILE
        self.service: Any = None

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def _save_token(self, credentials: Credentials) -> None:
        try:
            self.token_file.write_text(credentials.to_json(), encoding="utf-8")
            logger.info("Saved/updated Blogger login in %s", self.token_file.name)
        except OSError as exc:
            logger.warning("Could not save %s: %s", self.token_file.name, exc)

    def _load_saved_credentials(self) -> Credentials | None:
        token_data = _json_from_environment("BLOGGER_TOKEN_JSON")
        if token_data:
            logger.info("Loading Blogger token from BLOGGER_TOKEN_JSON.")
            try:
                return Credentials.from_authorized_user_info(token_data, SCOPES)
            except ValueError as exc:
                raise BloggerPublisherError(
                    "BLOGGER_TOKEN_JSON is not a valid OAuth token file."
                ) from exc

        if self.token_file.exists():
            logger.info("Loading Blogger token from %s.", self.token_file.name)
            try:
                return Credentials.from_authorized_user_file(
                    str(self.token_file), SCOPES
                )
            except (ValueError, OSError) as exc:
                raise BloggerPublisherError(
                    f"Could not read {self.token_file.name}. Delete it and run again "
                    "to create a fresh login."
                ) from exc

        return None

    def _run_oauth_flow(self) -> Credentials:
        """Open the browser for first-time consent. Only works locally."""

        if os.getenv("CI"):
            raise BloggerPublisherError(
                "No valid Blogger token in CI. Run once locally, then add the "
                "contents of token.json as the BLOGGER_TOKEN_JSON GitHub secret."
            )

        client_config = _json_from_environment("BLOGGER_CLIENT_SECRET_JSON")
        try:
            if client_config:
                flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            elif self.client_secret_file.exists():
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_file), SCOPES
                )
            else:
                raise BloggerPublisherError(
                    "client_secret.json was not found. Download your OAuth Desktop "
                    "app credentials from Google Cloud and save the file as "
                    "client_secret.json in the project folder."
                )
        except ValueError as exc:
            raise BloggerPublisherError(
                "The OAuth client secret JSON is invalid or not a Desktop app client."
            ) from exc

        logger.info("Opening your browser for Google Blogger permission...")
        try:
            credentials = flow.run_local_server(
                port=0,
                open_browser=True,
                access_type="offline",
                prompt="consent",
            )
        except Exception as exc:
            raise BloggerPublisherError(
                f"Google login did not complete: {exc}"
            ) from exc

        self._save_token(credentials)
        logger.info("Blogger login successful.")
        return credentials

    def _get_credentials(self) -> Credentials:
        credentials = self._load_saved_credentials()

        if credentials:
            if credentials.valid:
                return credentials

            if credentials.expired and credentials.refresh_token:
                try:
                    logger.info("Refreshing the Blogger access token...")
                    credentials.refresh(Request())
                    self._save_token(credentials)
                    return credentials
                except Exception as exc:
                    logger.warning("Could not refresh Blogger token: %s", exc)

        # No usable token: start a fresh local OAuth flow if possible.
        return self._run_oauth_flow()

    # ------------------------------------------------------------------
    # Publishing
    # ------------------------------------------------------------------
    def _build_service(self) -> Any:
        if not self.blog_id:
            raise BloggerPublisherError("BLOG_ID is missing. Add it to your .env file.")
        if self.service is not None:
            return self.service

        credentials = self._get_credentials()
        try:
            self.service = build(
                "blogger",
                "v3",
                credentials=credentials,
                cache_discovery=False,
            )
        except Exception as exc:
            raise BloggerPublisherError(
                f"Could not connect to the Blogger API: {exc}"
            ) from exc
        return self.service

    @staticmethod
    def _http_error_message(exc: HttpError) -> str:
        try:
            content = exc.content.decode("utf-8", errors="replace")
            data = json.loads(content)
            return str(data.get("error", {}).get("message", content))
        except (AttributeError, ValueError, TypeError):
            return str(exc)

    def _insert_post(
        self,
        body: dict[str, Any],
        draft: bool,
    ) -> dict[str, Any]:
        """Insert a post, retrying temporary rate limits and network errors."""

        service = self._build_service()
        last_error = ""

        for attempt in range(1, MAX_PUBLISH_ATTEMPTS + 1):
            try:
                logger.info(
                    "Sending %s to Blogger (attempt %d/%d)...",
                    "draft" if draft else "published post",
                    attempt,
                    MAX_PUBLISH_ATTEMPTS,
                )
                request = service.posts().insert(
                    blogId=self.blog_id,
                    body=body,
                    isDraft=draft,
                )
                return request.execute()

            except HttpError as exc:
                status = getattr(exc.resp, "status", None)
                try:
                    status_code = int(status) if status is not None else None
                except (TypeError, ValueError):
                    status_code = None

                message = self._http_error_message(exc)
                last_error = f"HTTP {status_code}: {message}"

                if status_code in (401, 403):
                    raise BloggerPublisherError(
                        "Blogger rejected the login. Delete token.json, run again "
                        "locally, and make sure you allowed Blogger access. "
                        f"Details: {message}"
                    ) from exc

                if status_code == 404:
                    raise BloggerPublisherError(
                        "Blogger could not find the blog. Check BLOG_ID in .env. "
                        f"Details: {message}"
                    ) from exc

                if (
                    status_code in RETRYABLE_STATUS_CODES
                    and attempt < MAX_PUBLISH_ATTEMPTS
                ):
                    wait_seconds = 2 ** (attempt - 1)
                    logger.warning(
                        "Blogger returned %s. Retrying in %ds...",
                        last_error,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                    continue

                raise BloggerPublisherError(
                    f"Blogger refused the post: {message}"
                ) from exc

            except (ConnectionError, TimeoutError, OSError) as exc:
                last_error = str(exc)
                if attempt < MAX_PUBLISH_ATTEMPTS:
                    wait_seconds = 2 ** (attempt - 1)
                    logger.warning(
                        "Network error while publishing (%s). Retrying in %ds...",
                        exc,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                    continue
            except Exception as exc:
                # google-auth/httplib2 can raise their own transport errors.
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < MAX_PUBLISH_ATTEMPTS:
                    wait_seconds = 2 ** (attempt - 1)
                    logger.warning(
                        "Publishing failed (%s). Retrying in %ds...",
                        last_error,
                        wait_seconds,
                    )
                    time.sleep(wait_seconds)
                    continue

        raise BloggerPublisherError(
            f"Could not publish after 3 attempts. Last error: {last_error}"
        )

    def publish(
        self,
        title: str,
        html_content: str,
        labels: list[str],
        draft: bool = False,
    ) -> dict[str, Any]:
        """Create a published post or a draft and return id/url details."""

        body = {
            "kind": "blogger#post",
            "title": title,
            "content": html_content,
            "labels": labels,
        }

        result = self._insert_post(body, draft=draft)
        post_id = str(result.get("id", ""))
        url = str(result.get("url") or "")
        if not url and post_id:
            # Blogger usually returns the public URL. This edit URL is only a
            # safety net for drafts or unexpected responses.
            url = f"https://www.blogger.com/blog/post/edit/{self.blog_id}/{post_id}"
            logger.warning("Blogger did not return a public URL; using edit URL.")

        logger.info(
            "Blogger %s created successfully. Post ID: %s",
            "draft" if draft else "post",
            post_id or "(unknown)",
        )
        return {
            "id": post_id,
            "url": url,
            "draft": draft,
            "title": title,
            "response": result,
        }
