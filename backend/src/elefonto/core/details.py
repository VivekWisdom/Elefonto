"""Someone who was added only to be invited, from the user's contacts. No network here.

Nobody has said who they are to the user, how old they are or where they live. The relation is then
empty and `timezone` is only the user's own, not to be relied on. The three are filled in together.
"""

from .rules import Person

TOGETHER = {"relation", "timezone", "age_group"}


def missing(person: Person) -> bool:
    return not person.relation and not person.is_practice


def relation_told(person: Person) -> str:
    """For a model. Never a guess."""
    return person.relation or "friend or relative"
