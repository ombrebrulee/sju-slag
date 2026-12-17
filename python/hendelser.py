"""Hendelsesfilen. Alt agentene gjør, skrives også som én linje per hendelse til
logg/verksted.js i roten av repoet:

  verksted({"n":1,"ms":0,"type":"start","agent":"verksmesteren",...});

A page can load the file as a <script>, even from file://, by defining function verksted(e).
The file starts afresh each time the head elf starts. VERKSTED_LOGG=0 in .env turns it off.
Writing must never stop the agent, so errors here are ignored.

Felles version: identical to the original, except that the previous log is kept in
logg/arkiv/<time>.js instead of being overwritten, so runs can be compared afterwards.
"""

import json
import os
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

_FIL = Path(__file__).resolve().parent.parent / "logg" / "verksted.js"
_ARKIV = _FIL.parent / "arkiv"

_lås = threading.Lock()
_n = 0
_start = time.monotonic()


def _av() -> bool:
    return os.environ.get("VERKSTED_LOGG", "").strip() == "0"


def ny_hendelsesfil() -> None:
    """Når verksmesteren starter: arkiver forrige logg, tom fil, løpenummer og klokke fra null."""
    global _n, _start
    with _lås:
        _n = 0
        _start = time.monotonic()
        if _av():
            return
        try:
            _FIL.parent.mkdir(parents=True, exist_ok=True)
            if _FIL.exists() and _FIL.stat().st_size > 0:
                _ARKIV.mkdir(exist_ok=True)
                stempel = datetime.fromtimestamp(_FIL.stat().st_mtime).strftime("%Y%m%d-%H%M%S")
                shutil.copy2(_FIL, _ARKIV / f"{stempel}.js")
            _FIL.write_text("", encoding="utf-8")
        except Exception:  # Ingen fil, ingen visning. Agenten kjører som før.
            pass


def hendelse(type_: str, **felt) -> None:
    """Feltene skrives i den rekkefølgen de står."""
    global _n
    if _av():
        return
    with _lås:
        _n += 1
        linje = {"n": _n, "ms": int((time.monotonic() - _start) * 1000), "type": type_, **felt}
        try:
            tekst = json.dumps(linje, ensure_ascii=False, separators=(",", ":"))
            with open(_FIL, "a", encoding="utf-8", newline="\n") as f:
                f.write(f"verksted({tekst});\n")
        except Exception:
            pass


def kutt(tekst, maks: int) -> str:
    """Kutter til høyst maks tegn (kodepunkter, så alle språkene teller likt)."""
    t = "" if tekst is None else str(tekst)
    return f"{t[: maks - 1]}…" if len(t) > maks else t
