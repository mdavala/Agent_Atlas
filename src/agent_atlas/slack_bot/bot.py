import re
from slack_bolt.async_app import AsyncApp
from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
from .handlers import handle_message
from ..config.settings import get_settings


def create_slack_app() -> AsyncApp:
    settings = get_settings()
    app = AsyncApp(
        token=settings.slack_bot_token,
        signing_secret=settings.slack_signing_secret,
    )

    # Handle direct messages to the bot
    app.message()(handle_message)

    # Handle app_mention (when someone @mentions the bot in a channel)
    @app.event("app_mention")
    async def handle_mention(event, say, client):
        text = event.get("text", "")
        # Remove <@BOTID> prefix
        clean_text = re.sub(r"<@\w+>", "", text).strip()
        if clean_text:
            await handle_message(
                {**event, "text": clean_text},
                say=say,
                client=client,
            )

    return app


async def start_slack_bot():
    settings = get_settings()
    app = create_slack_app()
    handler = AsyncSocketModeHandler(app, settings.slack_app_token)
    await handler.start_async()
