"""A checking elf: an agent that evaluates what another agent has done.

This is the competition's second kind of handover: "én agent ... vurderer det den har gjort"
(one agent evaluates what another has done). Every task suggests one (kontrollnissen, dommeren,
advokatnissen).

For the head elf it looks like any other elf: it sends a task (the work to check, plus what was
asked) and gets back a **typed verdict** as JSON:

    {"vurdering": "godkjent" | "avvist" | "usikker",
     "oppsummering": "...",
     "funn": [{"kriterium": "...", "ok": true/false, "begrunnelse": "...", "kilde": "..."}]}

The design follows what the READMEs and the evaluation guides warn about:
- It must be able to say no. A checker that always approves is worthless (nissens-regnskap
  README). The template says so. Test it on work with a known error.
- It checks against the sources with its own tools, not against how convincing the text is
  ("verified in the system of record, never in the agent's own story").
- It gets fixed criteria, the same every time, instead of a vague "is this good?".
- No verdict delivered counts as "usikker" (unsure), never as approved.

Use (in verksted.py):
    from kontroll import kontrollnisse
    kontrollnisse(
        "spor_kontrollnissen",
        "Kontrollerer en ferdig påminnelse før den sendes. Gi den påminnelsen og avvikene den bygger på.",
        navn="kontrollnissen", ikon="🔍",
        kriterier=["Hvert avvik i påminnelsen finnes i kildene, med riktig dato og antall timer.", ...],
        verktøy=[les_timer, les_kalender],
    )
Without criteria it is a stub (not sent to the model), like an elf with system None.
"""

import json

from agent import kjør_agent
from levering import Leveranse

VURDERINGER = ["godkjent", "avvist", "usikker"]

SKJEMA = {
    "type": "object",
    "properties": {
        "vurdering": {"type": "string", "enum": VURDERINGER},
        "oppsummering": {"type": "string", "description": "Én eller to setninger: hva holder, hva må rettes."},
        "funn": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kriterium": {"type": "string"},
                    "ok": {"type": "boolean"},
                    "begrunnelse": {"type": "string"},
                    "kilde": {"type": "string", "description": "Hvor du sjekket: fil, id, dato eller linje."},
                },
                "required": ["kriterium", "ok", "begrunnelse"],
            },
        },
    },
    "required": ["vurdering", "oppsummering", "funn"],
}

MAL = """Du er {navn}. Du kontrollerer arbeidet til en annen agent. Du gjorde ikke jobben selv, og du skal ikke gjøre den på nytt.{rolle}

- Sjekk arbeidet mot hvert kriterium under, ett for ett.
- Bruk verktøyene til å sjekke påstandene mot kildene. Ikke stol på teksten du får, uansett hvor sikker den høres ut.
- Avvis når et kriterium ikke er oppfylt. Det er jobben din å si nei. En kontroll som alltid godkjenner, er verdiløs.
- Mangler du det du trenger for å sjekke noe, velg usikker og si hva som mangler.
- Avslutt med gi_vurdering: én vurdering, ett funn per kriterium, og kilde for hvert funn.

Kriterier:
{kriterier}"""


def kontrollnisse(verktøynavn, beskrivelse, *, navn, kriterier, verktøy=(), ikon="🔍", modell=None, rolle=""):
    """verktøynavn and beskrivelse: what the head elf sees, as for nisse().
    kriterier: list of sentences, each one checkable. rolle: an optional extra sentence about the domain."""
    system = MAL.format(
        navn=navn,
        rolle=f" {rolle}" if rolle else "",
        kriterier="\n".join(f"{i}. {k}" for i, k in enumerate(kriterier, 1)),
    )

    def kjør(oppdrag):
        lev = Leveranse("gi_vurdering", "Leverer vurderingen. Kall den én gang til slutt.", SKJEMA)
        svar = kjør_agent(navn=navn, ikon=ikon, system=system, verktøy=[*verktøy, lev.verktøy], oppgave=oppdrag, modell=modell)
        if lev.verdi is None:
            vurdering = {
                "vurdering": "usikker",
                "oppsummering": f"{navn} leverte ingen vurdering ({svar.stoppet or 'kalte ikke gi_vurdering'}). Behandle det som usikker, ikke som godkjent.",
                "funn": [],
                "tekst": svar.tekst,
            }
        else:
            vurdering = dict(lev.verdi)
            if svar.stoppet:
                vurdering["merknad"] = f"{navn} ble ikke ferdig: {svar.stoppet}"
        return json.dumps(vurdering, ensure_ascii=False, indent=2)

    return {
        "definisjon": {
            "name": verktøynavn,
            "description": beskrivelse,
            "input_schema": {
                "type": "object",
                "properties": {
                    "oppdrag": {
                        "type": "string",
                        "description": (
                            "Arbeidet som skal kontrolleres, ordrett, og hva som var bestilt. "
                            "Kontrollnissen har ikke sett noe annet, så ta med alt den trenger for å sjekke mot kildene."
                        ),
                    },
                },
                "required": ["oppdrag"],
            },
        },
        "kjør": kjør if kriterier else None,
        "nisse": navn,
    }
