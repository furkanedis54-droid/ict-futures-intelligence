"""Presentation-only aliases for venue symbols.

Canonical exchange symbols must remain untouched in market-data, journal, and
execution contracts. A display alias is allowed only at human-facing adapter
boundaries.
"""

from __future__ import annotations


# Explicit mapping prevents unknown Unicode symbols from collapsing to an
# empty or non-unique ticker through generic character stripping.
_DISPLAY_ALIASES = {
    "龙虾USDT": "LOBSTERUSDT",
}


def display_symbol(symbol: str) -> str:
    """Return a stable human-facing ticker without changing venue identity."""
    canonical = str(symbol).strip()
    return _DISPLAY_ALIASES.get(canonical.upper(), canonical)
