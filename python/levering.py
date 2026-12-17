"""A typed result: a tool the model calls to hand over its answer as data instead of free text.

Why: free-text markdown can't be read reliably by a program. Was the drone packed? Did the
checker approve? A delivery tool with a schema makes the model fill in fields, the schema is
checked by validering.py, and the code can read .verdi afterwards.

Use:
    lev = Leveranse("lever_avviksliste", "Leverer den ferdige listen. Kall den én gang til slutt.", SKJEMA)
    oppsett["verktøy"].append(lev.verktøy)
    kjør_agent(**oppsett, oppgave=...)
    lev.verdi   # the dict the model delivered, or None if it never called the tool

Write in the system prompt that the agent must finish with the tool. Check lev.verdi is not None,
and treat a missing delivery as a failure, not as success.
"""


class Leveranse:
    def __init__(self, navn: str, beskrivelse: str, skjema: dict):
        self.navn = navn
        self.verdi: dict | None = None
        self.verktøy = {
            "definisjon": {"name": navn, "description": beskrivelse, "input_schema": skjema},
            "kjør": self._motta,
        }

    def _motta(self, **inndata) -> str:
        self.verdi = inndata
        return "Mottatt. Avslutt nå med en kort oppsummering på én eller to setninger."

    def nullstill(self) -> None:
        self.verdi = None
