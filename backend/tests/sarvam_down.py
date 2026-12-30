"""A made-up Sarvam that refuses, is slow or breaks, and a clock that doesn't wait."""

import asyncio
import json
import selectors
from collections.abc import Callable
from functools import partial
from types import SimpleNamespace

from sarvamai.core.api_error import ApiError
from sarvamai.errors import TooManyRequestsError

from .fake_sarvam import as_105b_takes_it

LONGEST = 600  # seconds of that clock
STOP, EMERGENCY = "फिर कभी फ़ोन मत करना", "सीने में बहुत दर्द है, साँस नहीं आ रही"


class _Skips(selectors.DefaultSelector):
    skipped = 0.0

    def select(self, timeout=None):
        if timeout and timeout > 0:
            self.skipped += timeout
        return super().select(0)


class FastLoop(asyncio.SelectorEventLoop):
    """Every wait is over at once, and `time` says how long it would have been."""

    def __init__(self) -> None:
        self._skips = _Skips()
        super().__init__(self._skips)

    def time(self) -> float:
        return super().time() + self._skips.skipped


def run(scenario):
    with asyncio.Runner(loop_factory=FastLoop) as runner:
        return runner.run(asyncio.wait_for(scenario, LONGEST))


def refusal() -> TooManyRequestsError:
    return TooManyRequestsError(body={})


def outage(kind: str, seconds: float) -> Callable:
    """What Prism does until so many seconds have gone by."""

    async def trouble(elapsed: float) -> None:
        if elapsed >= seconds:
            return
        if kind == "429":
            raise refusal()
        if kind == "500":
            raise ApiError(status_code=500, body="")
        if kind == "hangs":
            await asyncio.sleep(3600)
        if kind == "nonsense":
            raise KeyError("answers")

    return trouble


class Sarvam:
    """Reads what was said by looking it up in `means`: "stop", "emergency" or both."""

    def __init__(self, means: dict[str, set[str]], prism=None, second=None, doubts=()) -> None:
        self.means, self._prism, self._second = means, prism, second
        self.decisions = SimpleNamespace(create=self._decide)
        self.chat = SimpleNamespace(completions=self._chat)
        self.asked_prism: list[float] = []
        self.asked_second: list[float] = []
        self._began: float | None = None
        self.doubts = doubts  # what Prism isn't sure of

    def _elapsed(self) -> float:
        now = asyncio.get_running_loop().time()
        self._began = now if self._began is None else self._began
        return now - self._began

    async def _decide(self, *, model, state, questions):
        self.asked_prism.append(self._elapsed())
        if self._prism:
            await self._prism(self._elapsed())
        means = self.means.get(state.get("person_replied"), set())

        def answer(name, question):
            if question["type"] == "noul":
                unsure = name == "stop" and state.get("person_replied") in self.doubts
                return {"type": "noul", "noul": 0.95 if name in means else 0.2 if unsure else 0.01}
            names = list(question["criteria"])
            sure = {each: 0.9 if each == "unclear" else 0.01 for each in names}
            return {"type": "choice", "choice": "unclear", "probabilities": sure}

        found = {
            name: SimpleNamespace(model_dump=partial(answer, name, q))
            for name, q in questions.items()
        }
        return SimpleNamespace(answers=found)

    async def _chat(self, **request):
        as_105b_takes_it(request)
        self.asked_second.append(self._elapsed())
        if self._second:
            await self._second(self._elapsed())
        said = json.loads(request["messages"][-1]["content"])["person_replied"]
        means = self.means.get(said, set())
        text = json.dumps({"stop": "stop" in means, "emergency": "emergency" in means})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])
