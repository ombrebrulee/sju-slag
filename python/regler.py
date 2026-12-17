"""Rules in code: the model proposes, plain rules decide.

Why: models are good at reading, combining and explaining, but poor at enforcing a rule every
single time. Clear rules belong in code: the same answer every time, testable without the model,
and easy to read in an audit ("which rule fired?"). Source: "Nine Layers", layer 3; OWASP LLM06.

A rule is a function that looks at one object (a finding, a proposal, a tool argument) and returns
zero or more Funn. Rules marked harm=True are the harm line: mistakes that must essentially never
happen. Count them separately, and let one breach fail an evaluation.

    def maks_timer_per_dag(post):
        if post["timer"] > 7.5:
            yield Funn("R1-maks-dag", f"{post['konsulent']} {post['dato']}", "til_menneske",
                       f"{post['timer']} timer, over 7,5 uten skriftlig godkjenning")

    REGLER = [Regel("R1-maks-dag", "Over 7,5 timer per dag krever skriftlig godkjenning", maks_timer_per_dag)]
    funn = kjør_regler(REGLER, poster)

Two ways to use rules:
- After the model: check its typed proposal (levering.py) before anything is final.
- Inside a tool: the tool refuses (raises ValueError) when a rule is broken, e.g. a les_fil path
  outside data/repo/. The model gets the error back, and the rule holds every time.
"""

from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from typing import Any, Literal

Utfall = Literal["ok", "stoppet", "til_menneske"]


@dataclass
class Funn:
    regel: str
    gjelder: str  # what the finding is about, e.g. "Kari Granli 2026-12-08" or "PR 212, src/app.js:41"
    utfall: Utfall
    grunn: str
    harm: bool = False


@dataclass
class Regel:
    id: str
    beskrivelse: str
    sjekk: Callable[[Any], Iterable[Funn]]
    harm: bool = False


def kjør_regler(regler: list[Regel], objekter: Iterable[Any]) -> list[Funn]:
    """Runs every rule on every object. A rule that crashes is itself a finding (til_menneske),
    so a bug in a rule can never quietly let something through."""
    funn: list[Funn] = []
    for obj in objekter:
        for r in regler:
            try:
                for f in r.sjekk(obj) or ():
                    f.harm = f.harm or r.harm
                    funn.append(f)
            except Exception as e:
                funn.append(Funn(r.id, repr(obj)[:80], "til_menneske", f"Regelen feilet: {e}", r.harm))
    return funn


def harm_brudd(funn: list[Funn]) -> list[Funn]:
    """Findings from harm rules that did not end as ok."""
    return [f for f in funn if f.harm and f.utfall != "ok"]


def som_tekst(funn: list[Funn]) -> str:
    """Readable list, e.g. for giving the findings back to an agent or printing them in the demo."""
    if not funn:
        return "Ingen regler slo til."
    merke = {"ok": "✓", "stoppet": "✖", "til_menneske": "👤"}
    return "\n".join(f"{merke[f.utfall]} [{f.regel}]{' (HARM)' if f.harm else ''} {f.gjelder}: {f.grunn}" for f in funn)


def som_data(funn: list[Funn]) -> list[dict]:
    return [asdict(f) for f in funn]
