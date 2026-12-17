"""Human approval before tools with side effects.

Mark a tool with "krever_godkjenning": True in its dictionary, and agent.py calls godkjenn()
before the tool runs. A "no" goes back to the model as a tool error, so it can choose something
else. Background: EU AI Act Art. 14 (human oversight), OWASP LLM06 (Excessive Agency).

- Interactive: shows the tool and its input, and asks y/n in the terminal.
- Unattended (no terminal, e.g. an evaluation run): **refuses**. Approving by default would make
  the protection meaningless.
- GODKJENNING=ja in the environment approves everything. Only for tests, never in a demo.
- Every answer is logged as an event, so the audit trail shows who approved what.
"""

import json
import os
import sys

from hendelser import hendelse, kutt


def godkjenn(verktøynavn: str, inndata) -> bool:
    vis = json.dumps(inndata, ensure_ascii=False, indent=2)
    if os.environ.get("GODKJENNING", "").strip().lower() == "ja":
        svar, hvem = True, "miljø (GODKJENNING=ja)"
    elif not sys.stdin.isatty():
        svar, hvem = False, "ingen terminal: avslått"
    else:
        print(f"\n\x1b[38;5;208m⚠ {verktøynavn} krever godkjenning.\x1b[0m\n{vis}")
        try:
            svar = input("Godkjenn? [j/N] ").strip().lower() in ("j", "ja", "y", "yes")
        except EOFError:
            svar = False
        hvem = "menneske"
    hendelse("godkjenning", verktoy=verktøynavn, godkjent=svar, hvem=hvem, input=kutt(vis, 200))
    return svar
