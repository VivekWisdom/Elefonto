"""An account that the owner of the app deactivated: what it can still do.

It can read everything, and delete it. Anything else that changes something is refused, unless it is on
this list, so a new route is refused by itself. Nothing here may bring a call, a text or an invitation
to anybody.
"""

from . import limits

READS = {"GET", "HEAD", "OPTIONS"}
GOES_ON = frozenset(
    {
        # Their own screens and hours, signing out, and writing to us.
        ("PATCH", "/api/me"),
        ("PUT", "/api/me/setup"),
        ("PUT", "/api/me/hours"),
        ("PUT", "/api/me/hours/help"),
        ("PUT", "/api/me/phone"),
        ("PUT", "/api/words"),
        ("POST", "/api/sign-out"),
        ("PUT", "/api/notify"),
        ("POST", "/api/notify/check"),
        ("POST", "/api/notify/stop"),
        ("POST", "/api/feedback"),
        ("POST", "/api/feedback/replies/read"),
        ("POST", "/api/people/{person_id}/chat/texts/{text_id}/report"),
        ("POST", "/api/unused"),
        # A stop and a no.
        ("POST", "/api/people/{person_id}/stopped"),
        ("POST", "/api/direct/{call_id}/words/refuse"),
        ("POST", "/api/timed-calls/{timed_id}/skip"),
        # Someone needs help, or a talk goes on: it isn't cut.
        ("POST", "/api/help/{call_id}/join"),
        ("POST", "/api/direct/{call_id}/answer"),
        ("POST", "/api/direct/{call_id}/decline"),
        ("POST", "/api/direct/{call_id}/join"),
        ("POST", "/api/direct/{call_id}/end"),
        ("POST", "/api/long-calls/word"),
        ("POST", "/api/long-calls/{call_id}/fine"),
        ("POST", "/api/together/{call_id}/talked"),
        ("POST", "/api/together/{call_id}/did-you-talk"),
        ("POST", "/api/brought/{ring_id}/talked"),
        # Only reads, with a code or a search that has to stay out of the address.
        ("POST", "/api/connect/look"),
        ("POST", "/api/people/{person_id}/words/search"),
        ("POST", "/api/people/{person_id}/chat/texts/seen"),
    }
)
STILL_USES = frozenset({limits.Kind.FEEDBACK, limits.Kind.REPORT})


def may(method: str, path: str | None) -> bool:
    """`path` as the route has it, with the names of what changes in it."""
    return method in READS or method == "DELETE" or (method, path) in GOES_ON


def may_use(kind: limits.Kind) -> bool:
    """Whether they may begin something that is counted, and mostly costs money."""
    return kind in STILL_USES
