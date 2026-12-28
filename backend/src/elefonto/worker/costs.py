"""What LiveKit's own connections to Sarvam used in a call. They don't go through `voice.client()`:
each of them says what it used, after each reply and when it closes."""

from livekit.agents import metrics

from ..core.prices import Service, Unit
from ..sarvam import voice
from ..usage import Meter, speech_model


def count(meter: Meter | None, *models: object) -> None:
    """Listen to each of these. One that a test made up, or that isn't there, says nothing."""
    if meter is None:
        return

    def used(found: metrics.AgentMetrics) -> None:
        match found:
            case metrics.STTMetrics():
                meter.add(Service.LISTENING, {Unit.SECONDS: found.audio_duration}, requests=0)
            case metrics.LLMMetrics():
                cached = found.prompt_cached_tokens
                amounts = {
                    Unit.TOKENS_IN: found.prompt_tokens - cached,
                    Unit.TOKENS_CACHED: cached,
                    Unit.TOKENS_OUT: found.completion_tokens,
                }
                meter.add(Service.CHAT, amounts)
            case metrics.TTSMetrics():
                service = speech_model(voice.COMPANION_MODEL)
                meter.add(service, {Unit.CHARACTERS: found.characters_count})

    for model in models:
        if hasattr(model, "on"):
            model.on("metrics_collected", used)
