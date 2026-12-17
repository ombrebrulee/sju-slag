"""A total budget for one run, across all agents.

MAX_ITERASJONER and MAX_DYBDE limit each agent. This limits the run as a whole: the head elf's
rounds, times every elf's rounds, times every elf the elves start. sjekk_budsjett() runs before
every model call. When a limit is reached, BudsjettOverskredet stops the whole run, and agent.py
makes sure no elf swallows it as an ordinary tool error.

Limits, set in .env or the environment:
  MAX_KALL          model calls per run, default 80
  MAX_KOSTNAD_USD   estimated cost per run in USD, default 2.00 (needs a known price, see kostnad.py)
Set a limit to 0 to turn it off.
"""

import os

from kostnad import kostnad_usd


class BudsjettOverskredet(RuntimeError):
    """The run has used up its budget. Stops the whole run, not just one elf."""


def _grense(navn: str, standard: str) -> float:
    try:
        return float(os.environ.get(navn, standard))
    except ValueError:
        return float(standard)


def sjekk_budsjett(forbruk: dict) -> None:
    max_kall = _grense("MAX_KALL", "80")
    if max_kall and forbruk["kall"] >= max_kall:
        raise BudsjettOverskredet(f"budsjettet er brukt opp: {forbruk['kall']} kall (MAX_KALL={max_kall:g})")
    max_usd = _grense("MAX_KOSTNAD_USD", "2.00")
    kost = kostnad_usd(forbruk)
    if max_usd and kost is not None and kost >= max_usd:
        raise BudsjettOverskredet(f"budsjettet er brukt opp: ca. ${kost:.2f} (MAX_KOSTNAD_USD={max_usd:g})")
