"""First-time setup: which step someone is on. The screens are in the web app."""

from enum import StrEnum


class SetupStep(StrEnum):
    HOW = "how"  # the recorded practice call, which shows what the app does
    KEPT = "kept"  # what is saved, before anything is typed
    NAME = "name"
    SOUND = "sound"  # microphone and speaker
    HOURS = "hours"  # when their own phone may ring
    VOICE = "voice"
    PEOPLE = "people"
    PRACTICE = "practice"  # only in older spaces, which had the call here: shown as `READY`
    READY = "ready"
    DONE = "done"
