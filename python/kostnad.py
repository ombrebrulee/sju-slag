"""Estimated cost in USD, from the token counts in agent.forbruk["per_modell"].

Prices from https://platform.claude.com/docs/en/about-claude/pricing, checked 17 Dec 2026.
Prices change, so check them again before relying on this.
USD per million tokens: (input, 5-minute cache write, cache read, output).
Haiku 5.5 costs more for prompts over 100 000 tokens. That isn't modelled here, since the
prompts in these tasks are far smaller.
"""

PRISER: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 5.00, 0.20, 20.00),
    "claude-sonnet-5-5": (2.00, 2.50, 0.10, 10.00),
    "claude-sonnet-5": (2.00, 2.50, 0.20, 10.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),
}


def kostnad_usd(forbruk: dict) -> float | None:
    """The estimated cost of the run so far. None if a model without a known price was used."""
    total = 0.0
    for modell, t in forbruk.get("per_modell", {}).items():
        pris = PRISER.get(modell)
        if pris is None:
            return None
        inn, skriv, les, ut = pris
        total += (t["inn"] * inn + t["cache_skriv"] * skriv + t["cache_les"] * les + t["ut"] * ut) / 1_000_000
    return total
