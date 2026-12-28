"""What a family call and a talk with the live Mammi cost is counted like any other call."""

import asyncio
from types import SimpleNamespace

from elefonto import usage
from elefonto.core.prices import Feature, Service, Unit
from elefonto.worker import family


def test_a_family_call_is_counted_for_its_host_also_if_its_end_breaks(monkeypatch):
    saved = []

    async def save(meter):
        saved.append(meter.rows())

    host = SimpleNamespace(id=7, auth_user_id="account", is_owner=False)
    monkeypatch.setattr(usage, "save", save)

    async def run():
        call = family.FamilyCall(SimpleNamespace(), SimpleNamespace(host=host))
        usage.note(Service.CHAT, {Unit.TOKENS_IN: 100})
        call.began -= 120

        async def breaks():
            raise RuntimeError

        monkeypatch.setattr(call, "_finish", breaks)
        try:
            await call.finish()
        except RuntimeError:
            pass

    asyncio.run(run())
    (rows,) = saved
    found = {(row["service"], row["unit"]): row for row in rows}
    assert found[Service.CHAT, Unit.TOKENS_IN]["amount"] == 100
    assert 2 <= found[Service.LIVEKIT, Unit.MINUTES]["amount"] < 2.1
    assert {(row["user_id"], row["feature"]) for row in rows} == {(7, Feature.FAMILY_CALL)}
