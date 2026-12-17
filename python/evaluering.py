"""An evaluation harness: run fixed cases with known answers, several times, and report.

Why: one good run proves little. Models vary, and a prompt change can quietly break something.
Fixed cases, checked against the data (the system of record) and not against how convincing the
answer sounds, show whether a change helped. Every task README says: run on all the data before
you trust it. Source: Anthropic, "Demystifying evals for AI agents".

    from evaluering import Tilfelle, kjør_evaluering
    from verksted import verksmester

    def nevner_pr_212_som_slem(svar, ekstra):
        return ("slem" in svar.tekst.lower(), "verdict for 212")

    TILFELLER = [Tilfelle("pr-212", "PR #212 har kommet inn. Er den snill eller slem?", nevner_pr_212_som_slem, harm=True)]
    kjør_evaluering(verksmester, TILFELLER, ganger=3)

- sjekk(svar, ekstra) returns (passed: bool, message: str). svar is agent.Svar. ekstra is
  whatever hent_ekstra() returns after the run, e.g. a Leveranse.verdi with the typed result.
  Prefer checking typed results; checks on free text are fragile.
- ganger=k gives pass^k: a case counts as passed only if all k runs pass.
- harm=True: one failure fails the whole evaluation, whatever the other scores.
- Prints cost per case and in total (kostnad.py). The budget (budsjett.py) applies per run.
- Each run sets its own run ID, and its log is archived in logg/arkiv/.

Run it cheaply while developing: MODELL=claude-haiku-5-5. Run with the final model before the demo.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import agent
from kostnad import kostnad_usd


@dataclass
class Tilfelle:
    navn: str
    oppgave: str
    sjekk: Callable[[Any, Any], tuple[bool, str]]
    harm: bool = False


@dataclass
class Resultat:
    navn: str
    bestått: int
    ganger: int
    harm: bool
    meldinger: list[str]
    usd: float | None


def kjør_evaluering(oppsett: dict, tilfeller: list[Tilfelle], ganger: int = 1,
                    hent_ekstra: Callable[[], Any] | None = None,
                    før_hver: Callable[[], None] | None = None) -> list[Resultat]:
    """oppsett: the head elf's setup (passed as kjør_agent(**oppsett, oppgave=...)).
    hent_ekstra: called after each run, e.g. lambda: leveranse.verdi.
    før_hver: called before each run, e.g. leveranse.nullstill."""
    resultater = []
    for t in tilfeller:
        bestått, meldinger, usd = 0, [], 0.0
        for i in range(ganger):
            if før_hver:
                før_hver()
            print(f"\n══ {t.navn} ({i + 1}/{ganger}) ══", flush=True)
            try:
                svar = agent.kjør_agent(**oppsett, oppgave=t.oppgave)
                ok, melding = t.sjekk(svar, hent_ekstra() if hent_ekstra else None)
            except Exception as e:
                ok, melding = False, f"krasjet: {e}"
            kost = kostnad_usd(agent.forbruk)
            usd = None if (usd is None or kost is None) else usd + kost
            bestått += bool(ok)
            meldinger.append(f"{'✓' if ok else '✖'} {melding}")
        resultater.append(Resultat(t.navn, bestått, ganger, t.harm, meldinger, usd))
    _skriv_rapport(resultater)
    return resultater


def _skriv_rapport(resultater: list[Resultat]) -> None:
    print("\n══ Evaluering ══")
    total = 0.0
    for r in resultater:
        merke = "✓" if r.bestått == r.ganger else ("✖ HARM" if r.harm else "✖")
        kost = f"${r.usd:.3f}" if r.usd is not None else "?"
        print(f"{merke:7} {r.navn:30} {r.bestått}/{r.ganger}  {kost}")
        for m in r.meldinger:
            print(f"          {m}")
        total = None if (total is None or r.usd is None) else total + r.usd
    alle = sum(r.bestått == r.ganger for r in resultater)
    harm = [r.navn for r in resultater if r.harm and r.bestått < r.ganger]
    print(f"\n{alle}/{len(resultater)} tilfeller bestått (pass^k)." + (f"  Totalt ca. ${total:.3f}." if total is not None else ""))
    if harm:
        print(f"✖ HARM-LINJEN BRUTT: {', '.join(harm)}. Evalueringen feiler uansett resten.")


def avslutt_med_status(resultater: list[Resultat]) -> None:
    """Exit code 1 if any case failed. Useful in scripts."""
    sys.exit(0 if all(r.bestått == r.ganger for r in resultater) else 1)
