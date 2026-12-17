"""Checks tool input against the tool's input_schema before the tool runs.

The model usually sends valid input, but not always. Without a check, {"id": "to"} fails with an
unclear error deep inside a function. With it, the model gets "id: expected number, got string
'to'" and can correct itself in the next round.

Covers the JSON Schema parts the hackathon tools use: type, required, properties, items, enum,
and nested objects and arrays. Unknown fields are not an error, as before (agent._kall ignores
them). VALIDERING=av turns the check off.
"""

import os

_TYPER = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
    "null": lambda v: v is None,
}


def _typenavn(v) -> str:
    return {bool: "boolean", int: "integer", float: "number", str: "string", list: "array", dict: "object"}.get(type(v), "null" if v is None else type(v).__name__)


def _sjekk(skjema: dict, verdi, sti: str, feil: list[str]) -> None:
    typ = skjema.get("type")
    if typ:
        typer = typ if isinstance(typ, list) else [typ]
        if not any(_TYPER.get(t, lambda _: True)(verdi) for t in typer):
            vis = repr(verdi) if len(repr(verdi)) <= 40 else repr(verdi)[:37] + "..."
            feil.append(f"{sti or 'input'}: forventet {' eller '.join(typer)}, fikk {_typenavn(verdi)} {vis}")
            return
    if "enum" in skjema and verdi not in skjema["enum"]:
        feil.append(f"{sti or 'input'}: må være en av {', '.join(map(repr, skjema['enum']))}, fikk {verdi!r}")
    if isinstance(verdi, dict):
        for navn in skjema.get("required", []):
            if navn not in verdi:
                feil.append(f"{sti + '.' if sti else ''}{navn}: mangler (påkrevd)")
        for navn, under in skjema.get("properties", {}).items():
            if navn in verdi:
                _sjekk(under, verdi[navn], f"{sti + '.' if sti else ''}{navn}", feil)
    if isinstance(verdi, list) and "items" in skjema:
        for i, element in enumerate(verdi):
            _sjekk(skjema["items"], element, f"{sti}[{i}]", feil)


def valider_inndata(skjema: dict, inndata) -> list[str]:
    """Returns one readable message per error. An empty list means OK."""
    if os.environ.get("VALIDERING", "").strip().lower() == "av" or not skjema:
        return []
    feil: list[str] = []
    _sjekk(skjema, inndata, "", feil)
    return feil
