import re
import json
import os
from pathlib import Path
from typing import List, Any
from slack_sdk.web.async_client import AsyncWebClient
from ...core.ports.data_loader import BaseDataLoader
from ...core.entities.document import Document
import structlog

logger = structlog.get_logger()

# Local fallback file — used when the bot hasn't been granted canvas access yet.
# Run `make ingest` once this file exists; later, share the canvas with the bot
# so the live API path takes over automatically on Friday refreshes.
_PROJECT_ROOT = Path(__file__).resolve().parents[4]  # .../agent_atlas/
_LOCAL_FALLBACK_PATH = _PROJECT_ROOT / "data" / "canvas_bootstrap.md"


class SlackCanvasLoader(BaseDataLoader):
    """
    ADAPTER: Fetches Slack Canvas content via Slack Web API.

    Load priority:
      1. canvases.sections.lookup (live API — requires bot to have canvas access)
      2. Local file fallback at data/canvas_bootstrap.md

    To grant bot access: open the canvas in Slack → Share → search "Agent Atlas" → Add.
    Canvas ID: F0AEJ4YBWDB  (Neysa workspace)
    """

    def __init__(self, bot_token: str, file_id: str):
        self.client = AsyncWebClient(token=bot_token)
        self.file_id = file_id

    async def load(self) -> List[Document]:
        logger.info("Fetching Slack Canvas", file_id=self.file_id)

        # 1. Try live Slack Canvas API first
        content, title = await self._fetch_via_canvas_sections_api()

        # 2. Fall back to local file if API fails (e.g. canvas not shared with bot yet)
        if not content:
            content, title = self._load_from_local_fallback()
            if content:
                logger.info(
                    "Using local canvas fallback file — to use live API, share the "
                    "canvas with the Agent Atlas bot in Slack",
                    path=str(_LOCAL_FALLBACK_PATH),
                )

        if not content:
            raise RuntimeError(
                f"Could not fetch canvas content for {self.file_id}.\n"
                "Either share the canvas with the Agent Atlas bot in Slack,\n"
                f"or place the canvas content in: {_LOCAL_FALLBACK_PATH}"
            )

        document = Document(
            id=self.file_id,
            content=content,
            source=f"Slack Canvas: {title or 'Neysa Velocis Platform FAQs'}",
            metadata={
                "file_id": self.file_id,
                "title": title or "Neysa Velocis Platform FAQs",
            },
        )
        logger.info("Canvas loaded", chars=len(content), title=title)
        return [document]

    def _load_from_local_fallback(self) -> tuple[str, str]:
        """Read canvas content from local markdown file."""
        if not _LOCAL_FALLBACK_PATH.exists():
            return "", ""
        try:
            raw = _LOCAL_FALLBACK_PATH.read_text(encoding="utf-8")
            # Extract title from first H1
            title = ""
            for line in raw.splitlines():
                if line.startswith("# "):
                    title = line.lstrip("# ").strip()
                    break
            return raw.strip(), title
        except Exception as e:
            logger.warning("Local fallback read failed", error=str(e))
            return "", ""

    async def _fetch_via_canvas_sections_api(self) -> tuple[str, str]:
        """
        Use canvases.sections.lookup to get all sections.
        Requires 'canvases:read' scope in the Slack app.
        Returns (content_text, canvas_title).
        """
        try:
            response = await self.client.canvases_sections_lookup(
                canvas_id=self.file_id,
                criteria={"contains_text": " "},  # space = match all text sections
            )
        except Exception as e:
            logger.error(
                "canvases.sections.lookup failed — ensure 'canvases:read' scope is added "
                "to the Slack app's OAuth scopes",
                error=str(e),
            )
            return "", ""

        sections = response.get("sections", [])
        if not sections:
            logger.warning("Canvas returned 0 sections", file_id=self.file_id)
            return "", ""

        text_parts = []
        title = ""

        for i, section in enumerate(sections):
            # Sections may store content under 'document_content' or 'content'
            raw_content = section.get("document_content") or section.get("content")

            if raw_content is None:
                continue

            # document_content may arrive as a JSON string or already as a dict
            if isinstance(raw_content, str):
                try:
                    raw_content = json.loads(raw_content)
                except json.JSONDecodeError:
                    # Already plain text — use directly
                    text_parts.append(raw_content.strip())
                    continue

            section_text = self._rich_text_to_markdown(raw_content)
            if section_text:
                # Use the first non-empty section as the document title
                if not title and i == 0:
                    title = section_text.split("\n")[0].lstrip("#").strip()
                text_parts.append(section_text)

        return "\n\n".join(text_parts), title

    # ── Rich Text → Markdown converter ──────────────────────────────────────

    def _rich_text_to_markdown(self, block: Any) -> str:
        """
        Convert a Slack Rich Text block (dict) to readable markdown text.
        Slack rich text schema: https://api.slack.com/reference/block-kit/blocks#rich_text
        """
        if not isinstance(block, dict):
            return str(block) if block else ""

        block_type = block.get("type", "")

        if block_type == "rich_text":
            return "\n\n".join(
                self._rich_text_to_markdown(el)
                for el in block.get("elements", [])
            ).strip()

        if block_type == "rich_text_section":
            return self._render_inline_elements(block.get("elements", []))

        if block_type == "rich_text_list":
            style = block.get("style", "bullet")
            lines = []
            for idx, item in enumerate(block.get("elements", []), 1):
                text = self._render_inline_elements(item.get("elements", []))
                prefix = f"{idx}." if style == "ordered" else "-"
                indent = "  " * block.get("indent", 0)
                lines.append(f"{indent}{prefix} {text}")
            return "\n".join(lines)

        if block_type == "rich_text_quote":
            inner = self._render_inline_elements(block.get("elements", []))
            return "\n".join(f"> {line}" for line in inner.split("\n"))

        if block_type == "rich_text_preformatted":
            inner = self._render_inline_elements(block.get("elements", []))
            return f"```\n{inner}\n```"

        # Heading blocks (canvas-specific)
        if block_type in ("header", "h1", "h2", "h3"):
            level = {"header": 1, "h1": 1, "h2": 2, "h3": 3}.get(block_type, 2)
            text = block.get("text", {})
            if isinstance(text, dict):
                text = text.get("text", "")
            return f"{'#' * level} {text}"

        # Paragraph / section blocks
        if block_type in ("paragraph", "section"):
            text_obj = block.get("text", {})
            if isinstance(text_obj, dict):
                return text_obj.get("text", "")
            return str(text_obj)

        # Fallback: try to extract any 'text' field
        if "text" in block:
            text = block["text"]
            return text.get("text", "") if isinstance(text, dict) else str(text)

        # Recurse into 'elements' for unknown block types
        if "elements" in block:
            return "\n".join(
                self._rich_text_to_markdown(el) for el in block["elements"]
            )

        return ""

    def _render_inline_elements(self, elements: list) -> str:
        """Render a list of inline rich text elements to a string."""
        parts = []
        for el in elements:
            el_type = el.get("type", "")

            if el_type == "text":
                text = el.get("text", "")
                style = el.get("style", {})
                if style.get("bold"):
                    text = f"**{text}**"
                if style.get("italic"):
                    text = f"_{text}_"
                if style.get("code"):
                    text = f"`{text}`"
                if style.get("strike"):
                    text = f"~~{text}~~"
                parts.append(text)

            elif el_type == "link":
                url = el.get("url", "")
                text = el.get("text", url)
                parts.append(f"[{text}]({url})")

            elif el_type == "emoji":
                parts.append(f":{el.get('name', '')}:")

            elif el_type == "user":
                parts.append(f"@{el.get('user_id', 'user')}")

            elif el_type == "channel":
                parts.append(f"#{el.get('channel_id', 'channel')}")

            elif el_type == "usergroup":
                parts.append(f"@{el.get('usergroup_id', 'group')}")

            elif el_type == "broadcast":
                parts.append(f"@{el.get('range', 'here')}")

            elif el_type == "color":
                parts.append(el.get("value", ""))

            else:
                # Unknown inline element — grab any text we can find
                if "text" in el:
                    parts.append(el["text"])

        return "".join(parts)

    async def health_check(self) -> bool:
        """
        Verify canvas is accessible via the sections API.
        Does NOT use files.info (fails for standalone canvases).
        """
        try:
            response = await self.client.canvases_sections_lookup(
                canvas_id=self.file_id,
                criteria={"contains_text": " "},  # space = match all text sections
            )
            return response.get("ok", False)
        except Exception:
            return False
