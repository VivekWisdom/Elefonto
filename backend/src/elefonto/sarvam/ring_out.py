"""Asks Sarvam Voice Agents to ring one phone, once. Off unless RING_OUT=1 and all the rest is set.

`place` is called from two places only: `ring_once` in `api/ring_out.py`, when the user has pressed for
this one call or at a time that they set for it, and `ring` in `api/together.py`, when they pressed to
talk. It never tries again: a call that timed out may still be ringing.
"""

import logging
import os
from dataclasses import dataclass

import httpx

from ..core.language import Language
from ..logs import quiet_http

quiet_http()
logger = logging.getLogger("elefonto.ring_out")

URL = "https://apps.sarvam.ai/api/outbounds/v1/orgs/{org}/workspaces/{workspace}/outbounds"
SECONDS = 15
# As Sarvam's page names them. A press rings only in the two of `core/ring_out.py`.
LANGUAGES = {
    Language.HINDI: "Hindi",
    Language.ENGLISH: "English",
    Language.BENGALI: "Bengali",
    Language.TAMIL: "Tamil",
    Language.TELUGU: "Telugu",
    Language.KANNADA: "Kannada",
    Language.MALAYALAM: "Malayalam",
    Language.MARATHI: "Marathi",
    Language.GUJARATI: "Gujarati",
    Language.PUNJABI: "Punjabi",
    Language.ODIA: "Odia",
}


class NotPlaced(Exception):
    """Sarvam refused, so nobody's phone rings. The message holds no number."""


@dataclass(frozen=True)
class Settings:
    key: str
    org: str
    workspace: str
    agent: str
    version: int
    connection: str
    number: str  # that it rings from


def settings() -> Settings | None:
    names = ("KEY", "ORG", "WORKSPACE", "AGENT", "AGENT_VERSION", "CONNECTION", "NUMBER")
    found = [(os.environ.get(f"RING_OUT_{name}") or "").strip() for name in names]
    if os.environ.get("RING_OUT") != "1" or not all(found) or not found[4].isdecimal():
        return None
    return Settings(*found[:4], int(found[4]), *found[5:])


async def place(
    using: Settings,
    phone: str,
    language: Language,
    opening: str,
    user_name: str,
    ticket: str,
    webhook: str,
    *,
    version: int | None = None,
    goes_to: str | None = None,
) -> str | None:
    """Sarvam's name for the attempt. None: no answer, so the phone may be ringing. `ticket` comes back
    with the outcome and proves it is ours. `version`: of the agent, if not the usual one. `goes_to`:
    the address or number that this version may put them through to."""
    variables = {"user_name": user_name, "ring": ticket}
    if goes_to:
        variables["goes_to"] = goes_to
    body = {
        "app_config": {
            "app_id": using.agent,
            "app_version": version or using.version,
            "connection_config": {
                "connection_id": using.connection,
                "agent_phone_number": using.number,
            },
            "agent_variables": variables,
            "app_overrides": {
                "initial_bot_message": opening,
                "initial_language_name": LANGUAGES[language],
            },
        },
        "user_config": {"user_phone_number": phone},
        "webhook_config": {"url": webhook, "metadata": {"ring": ticket}},
    }
    url = URL.format(org=using.org, workspace=using.workspace)
    try:
        async with httpx.AsyncClient(timeout=SECONDS, follow_redirects=False) as http:
            response = await http.post(url, json=body, headers={"X-API-Key": using.key})
    except httpx.ConnectError:
        raise NotPlaced("no connection") from None
    except httpx.HTTPError as error:
        logger.warning("nobody knows whether a phone rings (%s)", type(error).__name__)
        return None
    if response.is_server_error:
        return None
    if not response.is_success:
        raise NotPlaced(f"HTTP {response.status_code}")  # the body may repeat the number
    try:
        return str(response.json()["attempt_id"])
    except (ValueError, KeyError, TypeError):
        return None
