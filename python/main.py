"""Startpunktet: python main.py "oppgaven din" """

import os
import sys

from agent import kjør_agent
from regler import harm_brudd, kjør_regler, som_tekst
from sideregler import SIDEREGLER
from verksted import brief, eksempel_oppgave, skriv_side, verksmester

if not os.environ.get("ANTHROPIC_API_KEY"):
    sys.exit("Mangler ANTHROPIC_API_KEY. Kopier .env.example til .env i roten av repoet og lim inn nøkkelen.")

oppgave = " ".join(sys.argv[1:]) or eksempel_oppgave
print(f"\n🎄 {oppgave}\n", flush=True)

brief.nullstill()
kjør_agent(**verksmester, oppgave=oppgave)

if brief.verdi is None:
    sys.exit("\n✖ Verksmesteren leverte ingen side (lever_brief ble ikke kalt).")

print(f"\n{skriv_side(brief.verdi)}")
funn = kjør_regler(SIDEREGLER, [brief.verdi])
print(f"\n── Reglene ──\n{som_tekst(funn)}")
if harm_brudd(funn):
    print("✖ Harm-linjen er brutt. Ikke bruk siden før det er rettet.")
