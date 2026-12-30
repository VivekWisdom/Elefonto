"""The way into a call room for somebody who comes by phone: LiveKit's phone bridge lets Sarvam's agent
put them through (voice-agents/together.md).

Usage: uv run --project backend scripts/phone_bridge.py look
       uv run --project backend scripts/phone_bridge.py make --from 203.0.113.7 [--from …]
       uv run --project backend scripts/phone_bridge.py remove
`look` only reads. `make` makes one entrance and one rule at LiveKit, and `remove` takes both away: ask
before either. `--from` names the addresses that calls may come from, as the provider lists them. Without
any, everybody on the internet could dial the bridge. Nobody could get into a call, because its code is
unknown to them, but each try would make an empty room, so this script refuses to do it.
"""

import argparse
import asyncio
import os
import sys

from google.protobuf.duration_pb2 import Duration
from livekit import api

from elefonto.core.together import LONGEST
from elefonto.rooms import WITH

NAME = "elefonto-together"


async def look(livekit: api.LiveKitAPI) -> tuple[list, list]:
    ways = (await livekit.sip.list_inbound_trunk(api.ListSIPInboundTrunkRequest())).items
    rules = (await livekit.sip.list_dispatch_rule(api.ListSIPDispatchRuleRequest())).items
    ours = [[one for one in every if one.name == NAME] for every in (ways, rules)]
    return ours[0], ours[1]


async def make(livekit: api.LiveKitAPI, addresses: list[str]) -> str:
    entrance = api.SIPInboundTrunkInfo(
        name=NAME,
        allowed_addresses=addresses,
        max_call_duration=Duration(seconds=int(LONGEST.total_seconds())),
    )
    made = await livekit.sip.create_inbound_trunk(api.CreateSIPInboundTrunkRequest(trunk=entrance))
    # Whoever dials a code comes into the room with that code, and into no other. No AI is sent there.
    to = api.SIPDispatchRuleCallee(room_prefix=WITH, randomize=False)
    rule = api.SIPDispatchRuleInfo(
        name=NAME,
        rule=api.SIPDispatchRule(dispatch_rule_callee=to),
        trunk_ids=[made.sip_trunk_id],
        hide_phone_number=True,  # or the user's page could read it
    )
    await livekit.sip.create_dispatch_rule(api.CreateSIPDispatchRuleRequest(dispatch_rule=rule))
    return made.sip_trunk_id


async def remove(livekit: api.LiveKitAPI) -> None:
    ways, rules = await look(livekit)
    for one in rules:
        wanted = api.DeleteSIPDispatchRuleRequest(sip_dispatch_rule_id=one.sip_dispatch_rule_id)
        await livekit.sip.delete_dispatch_rule(wanted)
    for one in ways:
        await livekit.sip.delete_trunk(api.DeleteSIPTrunkRequest(sip_trunk_id=one.sip_trunk_id))


async def main(given: argparse.Namespace) -> None:
    async with api.LiveKitAPI() as livekit:
        ways, rules = await look(livekit)
        if given.what == "make":
            if ways or rules:
                sys.exit("It is there already. `look` shows it, `remove` takes it away.")
            if not given.addresses:
                sys.exit("Name the addresses that calls may come from: --from <address>")
            await make(livekit, given.addresses)
        elif given.what == "remove":
            await remove(livekit)
        ways, rules = await look(livekit)
    for one in ways:
        print("entrance:", one.sip_trunk_id, "from", ", ".join(one.allowed_addresses) or "anywhere")
    for one in rules:
        print("rule:", one.sip_dispatch_rule_id, f"to rooms {WITH}_<code>")
    if not ways and not rules:
        print("There is none.")
    print("LiveKit:", os.environ.get("LIVEKIT_URL"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=["look", "make", "remove"])
    parser.add_argument("--from", dest="addresses", action="append", default=[])
    asyncio.run(main(parser.parse_args()))
