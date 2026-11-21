"""Shared handling of Ordnungszahlen (OZ, item numbers like "01.0010").

One split for every module (importers, evaluation) and one comparison key that ignores
leading zeros, because the same title appears as "1", "01" or "001" in different exports.
The displayed OZ is never changed; keys are only used for comparison.
"""

from collections.abc import Iterable


def oz_parts(oz: str) -> tuple[str, ...]:
    """Split an OZ on '.', strip every piece and drop empty pieces ('' gives ())."""
    return tuple(piece for piece in (part.strip() for part in oz.split(".")) if piece)


def segment_key(part: str) -> str:
    """Comparison key of one segment: numeric segments without leading zeros, others casefolded."""
    if part.isascii() and part.isdigit():
        return str(int(part))
    return part.casefold()


def oz_key(parts: Iterable[str]) -> tuple[str, ...]:
    """Comparison key of an OZ: '01.0010' and '1.10' give the same key."""
    return tuple(segment_key(part) for part in parts)
