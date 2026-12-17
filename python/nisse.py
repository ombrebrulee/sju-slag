"""En nisse er en agent med egen jobb, egen system-prompt og egne verktøy.
For verksmesteren ser den ut som et helt vanlig verktøy: den sender et
oppdrag og får tekst tilbake. At nissen kjører sin egen løkke imens, merker
verksmesteren ikke noe til.

Felles version: identical to the original, plus an optional "modell" per elf.
"""

from agent import kjør_agent


def nisse(verktøynavn, beskrivelse, *, navn, system, verktøy, ikon="🧝", modell=None):
    """
    verktøynavn: det verksmesteren kaller, ASCII (spor_kalendernissen).
    beskrivelse: det verksmesteren leser når den velger nisse. Skriv hva nissen
      kan og hva den trenger å få vite.
    navn, ikon, system, verktøy: oppsettet til nissen, brukes som nisse(..., **kalendernissen).
      Uten system er nissen en stub, og da sendes den ikke til modellen,
      akkurat som verktøy med "kjør": None.
    modell: optional, e.g. "claude-haiku-5-5" for an elf with simple lookups. Default: MODELL.
    """

    def kjør(oppdrag):
        svar = kjør_agent(navn=navn, ikon=ikon, system=system, verktøy=verktøy, oppgave=oppdrag, modell=modell)
        # Verksmesteren må få vite at nissen ikke ble ferdig, ellers tror den
        # at et halvt svar er hele svaret.
        if svar.stoppet:
            return f"{svar.tekst or '(ingen tekst)'}\n\n[{navn} ble ikke ferdig: {svar.stoppet}. Svaret over kan være ufullstendig.]"
        return svar.tekst or f"[{navn} svarte ikke med tekst]"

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
                            "Hele oppdraget, med alt nissen trenger å vite. Nissen har ikke sett noe av det du har sett, "
                            "så ta med navn, perioder, hva du vil ha tilbake og i hvilken form."
                        ),
                    },
                },
                "required": ["oppdrag"],
            },
        },
        "kjør": kjør if system else None,
        # Navnet på nissen. Da viser verkstedvisningen et oppdrag, ikke et verktøykall.
        "nisse": navn,
    }
