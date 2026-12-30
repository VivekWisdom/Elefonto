"""Buying minutes. Razorpay is made up here: `HTTPX` stands for its server, and the signed messages look
as in its docs (docs/phone-money.md says what we couldn't confirm)."""

import hashlib
import hmac
import json
from base64 import b64decode
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest

from elefonto import razorpay, sign_in, store, switches
from elefonto.api import phone_money as api
from elefonto.core import phone_money as rules
from elefonto.core.phone_money import Trouble
from elefonto.stores.admin import Kept
from elefonto.switches import Feature

PLAN = rules.PLANS[1]
SECRET = "webhook-secret"


@pytest.fixture
def shop(world, monkeypatch):
    for name, value in {
        "PHONE_MONEY": "1",
        "RAZORPAY_KEY_ID": "id",
        "RAZORPAY_KEY_SECRET": "key-secret",
        "RAZORPAY_WEBHOOK_SECRET": SECRET,
    }.items():
        monkeypatch.setenv(name, value)
    return Shop(world, monkeypatch)


class Shop:
    def __init__(self, world, monkeypatch) -> None:
        self.world, self.db = world, world.db
        self.client = world.account("Meera", phone_access=True, email="meera@example.test")
        self.row = world.user(self.client)
        self.asked: list[httpx.Request] = []
        self.answer = lambda n: httpx.Response(
            200,
            json={"id": f"plink_{n}", "short_url": f"https://rzp.example/{n}", "status": "created"},
        )

        def handler(request: httpx.Request) -> httpx.Response:
            self.asked.append(request)
            return self.answer(len(self.asked))

        real = httpx.AsyncClient
        monkeypatch.setattr(
            razorpay.httpx,
            "AsyncClient",
            lambda **more: real(transport=httpx.MockTransport(handler), **more),
        )

    def buy(self, plan: str = PLAN.key):
        return self.client.post("/api/phone-money/buy", json={"plan": plan})

    def bought(self) -> dict:
        assert self.buy().status_code == 200
        return self.db.rows("phone_payments")[-1]

    def says(self, news: dict | bytes, *, secret: str = SECRET, signature: str | None = None):
        body = news if isinstance(news, bytes) else json.dumps(news).encode()
        signed = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        headers = {"X-Razorpay-Signature": signed if signature is None else signature}
        return self.world.browser().post("/api/razorpay", content=body, headers=headers)

    def paid(self, row: dict, **changes):
        return self.says(paid(row, **changes))

    def see(self) -> dict:
        return self.client.get("/api/phone-money").json()

    def faults(self) -> list[str]:
        return [row["kind"] for row in self.db.rows("faults")]


def paid(row: dict, *, pay: str = "pay_1", link: str | None = None, **changes) -> dict:
    payment = {"id": pay, "entity": "payment", "amount": row["paise"], "currency": "INR"}
    payment |= {"status": "captured", "order_id": "order_1", "notes": []} | changes
    made = {
        "id": link or row["link_id"],
        "amount": row["paise"],
        "amount_paid": row["paise"],
        "reference_id": row["id"],
        "status": "paid",
        "notes": None,
    }
    entities = {"payment_link": made, "order": {"id": "order_1"}, "payment": payment}
    return {
        "entity": "event",
        "account_id": "acc_1",
        "event": "payment_link.paid",
        "contains": list(entities),
        "payload": {name: {"entity": entity} for name, entity in entities.items()},
        "created_at": 1,
    }


def refund(
    paise: int, *, pay: str = "pay_1", which: str = "rfnd_1", event="refund.processed"
) -> dict:
    entity = {"id": which, "entity": "refund", "amount": paise, "payment_id": pay, "notes": []}
    return {"event": event, "payload": {"refund": {"entity": entity}, "payment": {"entity": {}}}}


# --- what the screens read


def test_off_nothing_is_read_and_the_screens_show_nothing(world):
    client = world.account("Meera", phone_access=True)
    world.db.log.clear()
    view = client.get("/api/phone-money").json()
    assert view == {
        "on": False, "minutes_left": 0, "plan": None, "plans": [], "can_pay": False, "lines": [],
    }  # fmt: skip
    assert not [table for _, table in world.db.log if "phone" in table]
    assert client.post("/api/phone-money/buy", json={"plan": PLAN.key}).status_code == 404
    assert world.browser().post("/api/razorpay", content=b"{}").status_code == 403


def test_only_accounts_that_may_ring_phones_have_it(shop):
    stranger = shop.world.account("Tara")
    assert stranger.get("/api/phone-money").json()["on"] is False
    assert stranger.post("/api/phone-money/buy", json={"plan": PLAN.key}).status_code == 404
    assert shop.world.browser().get("/api/phone-money").status_code == 401


def test_before_the_migration_it_looks_switched_off(shop):
    shop.db.missing.add("rpc/read_phone_money")
    assert shop.see()["on"] is False


def test_the_whole_view(shop):
    person = shop.world.person(shop.client, "Amma")
    gone = shop.world.person(shop.client, "Nani")
    row = shop.bought()
    shop.paid(row)
    for who, agent, talk in ((person, 60, 90), (gone, 30, 0)):
        call = str(uuid4())
        shop.db.hold_phone_money(shop.row["id"], who["id"], call, "agent", 3600, 300, 600, 600)
        parts = rules.with_agent(agent), rules.the_two(talk)
        numbers = [getattr(part, name) for name in ("seconds", "counts", "paise") for part in parts]
        shop.db.settle_phone_money(call, *numbers)
    shop.db._remove("people", [gone])
    shop.says(refund(100_00))
    view = shop.see()
    lines = view.pop("lines")
    assert [line["at"] for line in lines] == sorted((x["at"] for x in lines), reverse=True)
    found = sorted(
        ((x["kind"], x["minutes"], x["paise"], x["name"]) for x in lines), key=lambda x: str(x)
    )
    assert found == [
        ("bought", 100, PLAN.paise, None),
        ("free", 10, None, None),
        ("given_back", 17, 100_00, None),
        ("used", 1, None, None),
        ("used", 2.5, None, "Amma"),
    ]
    until = datetime.fromisoformat(view.pop("plan")["until"])
    assert timedelta(days=59) < until - datetime.now(UTC) <= timedelta(days=60)
    assert view == {
        "on": True,
        "minutes_left": 110 - 17 - 4,  # 3.5 were used, and only whole ones show
        "plans": [
            {"key": p.key, "minutes": p.minutes, "price_paise": p.paise, "days": p.days}
            for p in rules.PLANS
        ],
        "can_pay": True,
    }


def test_nobody_sees_the_account_of_another(shop):
    shop.paid(shop.bought())
    other = shop.world.account("Tara", phone_access=True).get("/api/phone-money").json()
    assert other["plan"] is None and [line["kind"] for line in other["lines"]] == ["free"]


def test_at_most_fifty_lines(shop):
    for _ in range(60):
        shop.db._new_minutes(shop.row["id"], None, str(uuid4()), 60, datetime.now(UTC))
    assert len(shop.see()["lines"]) == 50


# --- the link


def test_a_link_says_nothing_about_who_pays(shop):
    answer = shop.buy()
    assert answer.json() == {"url": "https://rzp.example/1"}
    [request] = shop.asked
    assert (request.method, str(request.url)) == (
        "POST",
        "https://api.razorpay.com/v1/payment_links",
    )
    assert b64decode(request.headers["authorization"].removeprefix("Basic ")) == b"id:key-secret"
    sent = json.loads(request.content)
    [row] = shop.db.rows("phone_payments")
    assert sent["reference_id"] == row["id"] and len(row["id"]) <= 40
    assert (sent["amount"], sent["currency"], sent["accept_partial"]) == (PLAN.paise, "INR", False)
    assert sent["notify"] == {"sms": False, "email": False} and "customer" not in sent
    assert sent["callback_url"].endswith("/settings?bought=1")
    text = request.content.decode()
    assert "Meera" not in text and "@" not in text
    assert row["link_id"] == "plink_1" and row["paid_at"] is None


def test_nothing_is_added_before_razorpay_says_so(shop):
    shop.bought()
    assert shop.see()["minutes_left"] == rules.FREE_MINUTES
    assert [line["kind"] for line in shop.see()["lines"]] == ["free"]


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(401, json={"error": {"description": "secret text"}}),
        httpx.Response(200, text="no json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"id": "plink_1"}),
        httpx.Response(200, json={"id": "plink_1", "short_url": "javascript:alert(1)"}),
        httpx.ConnectTimeout("late"),
    ],
    ids=["refused", "text", "list", "no address", "strange address", "late"],
)
def test_without_a_link_the_user_is_told(shop, answer, caplog):
    def says(_n):
        if isinstance(answer, Exception):
            raise answer
        return answer

    shop.answer = says
    refused = shop.buy()
    assert (refused.status_code, refused.json()) == (502, {"detail": "not_made"})
    assert "secret text" not in caplog.text and "key-secret" not in caplog.text


def test_an_unknown_plan_and_too_many_links(shop):
    assert shop.buy("huge").status_code == 422
    for _ in range(api.LINKS_A_DAY):
        assert shop.buy().status_code == 200
    refused = shop.buy()
    assert (refused.status_code, refused.json()["detail"]) == (429, "visitor_limit")
    assert len(shop.asked) == api.LINKS_A_DAY


def test_the_switch_stops_buying_and_nothing_else(shop):
    row = shop.bought()
    switches._heard(Kept(off=frozenset({Feature.PHONE_MONEY})))
    assert shop.buy().status_code == 404
    assert shop.see()["can_pay"] is False and shop.see()["on"] is True
    shop.paid(row)
    assert shop.see()["minutes_left"] == 110


def test_without_razorpays_settings_nobody_can_pay(shop, monkeypatch):
    monkeypatch.delenv("RAZORPAY_WEBHOOK_SECRET")
    assert shop.see()["can_pay"] is False and shop.buy().status_code == 404
    assert shop.says(b"{}", secret="").status_code == 403  # an empty secret signs nothing


# --- the signed message


def test_a_payment_counts_once_however_often_it_comes(shop):
    row = shop.bought()
    for _ in range(3):
        assert shop.paid(row).json() == {"ok": True}
    assert shop.see()["minutes_left"] == 110 and shop.faults() == []


@pytest.mark.parametrize("signature", ["", "0" * 64, "é", None])
def test_what_isnt_signed_by_them_changes_nothing(shop, signature):
    row = shop.bought()
    answer = shop.says(
        paid(row), secret="another", signature=signature and signature.encode("latin-1")
    )
    assert answer.status_code == 403 and shop.see()["minutes_left"] == 10


def test_the_signature_is_of_the_very_bytes(shop):
    """Read and written again, the same message has other bytes."""
    news = json.dumps(paid(shop.bought()), indent=3).encode() + b"\n"
    assert shop.says(news).status_code == 200
    assert shop.see()["minutes_left"] == 110


@pytest.mark.parametrize(
    "changes",
    [{"amount": 1}, {"amount": PLAN.paise + 1}, {"currency": "USD"}, {"link": "plink_other"}],
    ids=str,
)
def test_only_the_right_amount_currency_and_link_count(shop, changes):
    row = shop.bought()
    for _ in range(2):
        assert shop.paid(row, **changes).status_code == 200  # again would change nothing
    assert shop.see()["minutes_left"] == 10 and row["problem"] == "wrong"
    assert shop.faults() == [Trouble.PAYMENT]


@pytest.mark.parametrize(
    "news",
    [
        lambda row: paid(row, status="authorized"),
        lambda row: paid(row, amount="much"),
        lambda row: {"event": "payment_link.paid", "payload": {}},
        lambda row: b"no json",
    ],
)
def test_what_we_cant_read_is_for_the_owner_to_look_into(shop, news):
    assert shop.says(news(shop.bought())).status_code == 200
    assert shop.see()["minutes_left"] == 10 and shop.faults() == [Trouble.PAYMENT]


def test_what_isnt_about_our_account_is_left_alone(shop):
    """The owner may use the same account at Razorpay for something else."""
    row = shop.bought()
    others = paid(row)
    others["payload"]["payment_link"]["entity"]["reference_id"] = "a bill of mine"
    for news in (
        others,
        {"event": "payment.failed", "payload": {}},
        refund(100, event="refund.created"),
    ):
        assert shop.says(news).status_code == 200
    assert shop.see()["minutes_left"] == 10 and shop.faults() == []


def test_it_counts_also_long_after_and_from_then_on(shop):
    row = shop.bought()
    row["made_at"] = (datetime.now(UTC) - timedelta(days=80)).isoformat()
    shop.db.forget_old_phone_money()
    shop.paid(row)
    assert shop.see()["minutes_left"] == 110


def test_it_counts_although_the_link_was_never_saved(shop, monkeypatch):
    """Razorpay made it, and then our database didn't answer."""
    send = shop.db.send

    async def fails(method, table, **request):
        if (method, table) == ("PATCH", "phone_payments"):
            raise store.StoreError("down")
        return await send(method, table, **request)

    monkeypatch.setattr(store, "_send", fails)
    assert shop.buy().status_code == 503
    [row] = shop.db.rows("phone_payments")
    shop.paid(row, link="plink_1")
    assert shop.see()["minutes_left"] == 110


def test_while_the_database_is_down_razorpay_has_to_come_again(shop):
    row = shop.bought()
    shop.db.missing.add("rpc/pay_phone_money")
    assert shop.paid(row).status_code == 503
    shop.db.missing.clear()
    assert shop.paid(row).status_code == 200 and shop.see()["minutes_left"] == 110


def test_a_payment_for_an_account_that_is_gone_is_kept_and_told(shop, monkeypatch):
    async def gone(_account):
        pass

    monkeypatch.setattr(sign_in, "forget_account", gone)
    row = shop.bought()
    assert shop.client.delete("/api/me").status_code == 204
    for _ in range(2):
        assert shop.paid(row).status_code == 200
    assert row["user_id"] is None and row["payment_id"] == "pay_1" and row["problem"] == "nobody"
    assert shop.db.rows("phone_minutes") == [] and shop.faults() == [Trouble.PAYMENT]


def test_a_second_payment_for_the_same_link_is_told_once(shop):
    row = shop.bought()
    for pay in ("pay_1", "pay_2", "pay_2"):
        shop.paid(row, pay=pay)
    assert shop.see()["minutes_left"] == 110 and shop.faults() == [Trouble.PAYMENT]


# --- refunds


def use(shop, seconds: int) -> None:
    call = str(uuid4())
    assert (
        shop.db.hold_phone_money(shop.row["id"], None, call, "agent", 3600, 300, 600, 0) == "held"
    )
    shop.db.settle_phone_money(call, 0, seconds, 0, seconds, 0, 0)


@pytest.mark.parametrize("first", [False, True], ids=["after", "before the payment is known"])
def test_a_refund_takes_back_what_wasnt_used_once(shop, first):
    row = shop.bought()
    shop.db.give_free_minutes(shop.row["id"], 600)
    if first:
        shop.says(refund(PLAN.paise))
    shop.paid(row)
    for _ in range(2):
        shop.says(refund(PLAN.paise))
    view = shop.see()
    assert view["minutes_left"] == 10 and view["plan"] is None
    [line] = [line for line in view["lines"] if line["kind"] == "given_back"]
    assert (line["minutes"], line["paise"]) == (PLAN.minutes, PLAN.paise)


def test_used_minutes_stay_used_and_parts_add_up(shop):
    shop.paid(shop.bought())
    shop.see()
    use(shop, 600 + 50 * 60)  # the free ones, and half of the plan
    shop.says(refund(PLAN.paise // 4, which="rfnd_1"))
    assert shop.see()["minutes_left"] == 25
    shop.says(refund(PLAN.paise - PLAN.paise // 4, which="rfnd_2"))
    assert shop.see()["minutes_left"] == 0
    [bought] = [row for row in shop.db.rows("phone_minutes") if row["payment"]]
    assert (bought["used"], bought["taken"]) == (50 * 60, 50 * 60)


def test_our_reference_is_read_as_one():
    ours = uuid4()
    row = {"id": str(ours), "paise": 5, "link_id": "plink_1"}
    found = razorpay.read(json.dumps(paid(row)).encode())
    assert found == razorpay.Paid(UUID(str(ours)), "plink_1", "pay_1", 5, "INR")
