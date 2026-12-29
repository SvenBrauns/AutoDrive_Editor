"""Patterns for the names and groups of generated markers, such as "KS-{letter}-{n}"."""

import string

from autodrive_editor.i18n import tr


def pattern_problem(pattern: str, fields: dict[str, str], group: bool) -> str | None:
    """What is wrong with a marker name pattern (or a group pattern, which has no {n}), or None.
    fields: an example value for each placeholder other than {n}."""

    values = fields if group else fields | {"n": 1}

    try:
        names = {name for _, name, _, _ in string.Formatter().parse(pattern) if name is not None}

        if unknown := names - set(values):
            return tr("Unknown placeholder {{{name}}}", name=sorted(unknown)[0])

        if not pattern.format(**values).strip():
            return tr("A marker name pattern must not be empty.")
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        return tr("The pattern “{pattern}” is not valid.", pattern=pattern)

    return None
