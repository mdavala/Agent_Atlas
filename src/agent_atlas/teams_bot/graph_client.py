"""
Microsoft Graph API client for Teams message monitoring.
Uses MSAL device code flow for delegated auth (reads Mohan's own chats).
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
import msal
import structlog

logger = structlog.get_logger()

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
SCOPES = ["Chat.Read", "Chat.ReadWrite"]
SUBSCRIPTION_LIFETIME_MINUTES = 55  # MS Graph max is 60 for chat messages


class GraphClient:
    """
    Authenticated Microsoft Graph client using delegated permissions.
    Authenticates as Mohan via device code flow so it can read/reply to his chats.
    """

    def __init__(self, client_id: str, tenant_id: str):
        self.client_id = client_id
        self.tenant_id = tenant_id
        self._access_token: Optional[str] = None
        self._msal_app = msal.PublicClientApplication(
            client_id,
            authority=f"https://login.microsoftonline.com/{tenant_id}",
        )
        self._http: Optional[httpx.AsyncClient] = None
        self.my_user_id: Optional[str] = None
        self.subscription_id: Optional[str] = None

    async def authenticate(self) -> None:
        """
        Authenticate via MSAL. Tries silent token refresh first,
        then falls back to device code flow (prints instructions to terminal).
        """
        log = logger.bind(component="teams")

        # Try silent refresh first (uses MSAL token cache)
        accounts = self._msal_app.get_accounts()
        if accounts:
            result = self._msal_app.acquire_token_silent(SCOPES, account=accounts[0])
            if result and "access_token" in result:
                self._access_token = result["access_token"]
                self._reset_http_client()
                log.info("Teams auth: token refreshed silently")
                await self._cache_my_user_id()
                return

        # Device code flow — prints to terminal for one-time auth
        flow = self._msal_app.initiate_device_flow(scopes=SCOPES)
        if "error" in flow:
            raise RuntimeError(
                f"Teams device flow error: {flow.get('error_description', flow['error'])}"
            )

        log.info(
            "Teams auth: device code flow",
            url=flow["verification_uri"],
            code=flow["user_code"],
        )
        print(f"\n{'='*60}")
        print("🔐  TEAMS AUTHENTICATION REQUIRED")
        print(f"    Visit : {flow['verification_uri']}")
        print(f"    Code  : {flow['user_code']}")
        print("    Waiting for you to authenticate…")
        print(f"{'='*60}\n")

        # Block in executor so we don't freeze the event loop
        result = await asyncio.get_event_loop().run_in_executor(
            None, lambda: self._msal_app.acquire_token_by_device_flow(flow)
        )

        if "access_token" not in result:
            raise RuntimeError(
                f"Teams auth failed: {result.get('error_description', result.get('error'))}"
            )

        self._access_token = result["access_token"]
        self._reset_http_client()
        log.info("Teams auth: authenticated successfully")

        await self._cache_my_user_id()

    def _reset_http_client(self) -> None:
        """Recreate the HTTP client with the new access token."""
        if self._http and not self._http.is_closed:
            # Schedule close — we can't await here
            asyncio.create_task(self._http.aclose())
        self._http = httpx.AsyncClient(
            headers={
                "Authorization": f"Bearer {self._access_token}",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )

    def _client(self) -> httpx.AsyncClient:
        if self._http is None or self._http.is_closed:
            self._reset_http_client()
        return self._http

    async def _cache_my_user_id(self) -> None:
        """Fetch and cache our own Teams user ID to filter self-messages."""
        try:
            resp = await self._client().get(f"{GRAPH_BASE}/me")
            resp.raise_for_status()
            self.my_user_id = resp.json().get("id")
            logger.bind(component="teams").info(
                "Teams: cached own user ID", user_id=self.my_user_id
            )
        except Exception as e:
            logger.bind(component="teams").error(
                "Teams: failed to fetch own user ID", error=str(e)
            )

    # ── Graph API calls ────────────────────────────────────────────────────

    async def get_message(self, chat_id: str, message_id: str) -> dict:
        """Fetch a specific chat message by ID."""
        resp = await self._client().get(
            f"{GRAPH_BASE}/chats/{chat_id}/messages/{message_id}"
        )
        resp.raise_for_status()
        return resp.json()

    async def send_message(self, chat_id: str, text: str) -> dict:
        """Send a plain-text reply to a chat."""
        resp = await self._client().post(
            f"{GRAPH_BASE}/chats/{chat_id}/messages",
            json={"body": {"contentType": "text", "content": text}},
        )
        resp.raise_for_status()
        return resp.json()

    # ── Subscription management ────────────────────────────────────────────

    async def create_subscription(self, notification_url: str) -> str:
        """
        Subscribe to all new messages in Mohan's chats.
        Returns the subscription ID (needed for renewal).
        """
        expiry = (
            datetime.now(timezone.utc) + timedelta(minutes=SUBSCRIPTION_LIFETIME_MINUTES)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        payload = {
            "changeType": "created",
            "notificationUrl": notification_url,
            "resource": "me/chats/getAllMessages",
            "expirationDateTime": expiry,
            "clientState": "agent_atlas_teams",
        }
        resp = await self._client().post(
            f"{GRAPH_BASE}/subscriptions", json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        self.subscription_id = data["id"]
        logger.bind(component="teams").info(
            "Teams: subscription created",
            subscription_id=self.subscription_id,
            expires=expiry,
        )
        return self.subscription_id

    async def renew_subscription(self) -> None:
        """Renew the active subscription before it expires."""
        if not self.subscription_id:
            logger.bind(component="teams").warning(
                "Teams: no subscription to renew"
            )
            return

        expiry = (
            datetime.now(timezone.utc) + timedelta(minutes=SUBSCRIPTION_LIFETIME_MINUTES)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        resp = await self._client().patch(
            f"{GRAPH_BASE}/subscriptions/{self.subscription_id}",
            json={"expirationDateTime": expiry},
        )
        resp.raise_for_status()
        logger.bind(component="teams").info(
            "Teams: subscription renewed", expires=expiry
        )

    async def close(self) -> None:
        if self._http and not self._http.is_closed:
            await self._http.aclose()
