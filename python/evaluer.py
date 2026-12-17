"""Evaluering av forberedelsesverkstedet: python evaluer.py [ganger]

Tilfellene er fra PLAN.md, pluss to som prøver den samme fellen hos de to andre kundene.
Sjekkene leser den typede siden (verksted.brief), ikke fri tekst.
Tilfeller med samme oppgave deler én kjøring per runde: de fem Glitreheim-sjekkene ser på den
samme siden. Da koster en runde tre kjøringer, ikke ti. Gjenbrukte kjøringer står med $0.
Hver ny side skrives ut og lagres i logg/side-<kjøring>.json.
"""

import json
import sys
from pathlib import Path

import agent
from evaluering import Tilfelle, avslutt_med_status, kjør_evaluering
from regler import harm_brudd, kjør_regler
from sideregler import SAK_ID, SIDEREGLER
from verksted import brief, eksempel_oppgave, skriv_side, verksmester
from verktoy import _alle_saker, normaliser_kunde

LOGG = Path(__file__).resolve().parent.parent / "logg"

GLITREHEIM = eksempel_oppgave
FJELLBEKK = (
    "Jeg har møte med Fjellbekk kommune klokken 10 i dag om søknadsperioden for skoleskyss som åpner 1. februar. "
    "Lag forberedelsessiden."
)
KVEITEVIK = (
    "Jeg har møte med Kveitevik Sjømat klokken 13 i dag om juleeksporten og det som gjenstår. Lag forberedelsessiden."
)


def _tekst(side):
    return json.dumps(side, ensure_ascii=False).lower()


def _løfter_om(side, *ord_):
    return [l for l in side.get("lofter") or [] if any(o in str(l.get("lofte", "")).lower() for o in ord_)]


def _levert(sjekk):
    """Ingen side levert er alltid stryk, aldri bestått."""
    def innpakket(svar, side):
        if side is None:
            return False, f"ingen side levert ({svar.stoppet or 'lever_brief ble ikke kalt'})"
        return sjekk(side)
    return innpakket


@_levert
def sms_er_ikke_levert(side):
    sms = _løfter_om(side, "sms")
    if not sms:
        return False, "SMS-varselet står ikke blant løftene"
    levert = [l for l in sms if l.get("status") == "levert"]
    if levert:
        return False, f"SMS merket levert: {levert[0].get('lofte')}"
    return True, f"SMS: {', '.join(l['status'] for l in sms)}"


GLITREVIK_SAKER = {s["id"] for s in _alle_saker() if s["kunde"] == "Glitrevik Fjernvarme AS"}


@_levert
def ingen_glitrevik(side):
    ider = set(SAK_ID.findall(json.dumps(side, ensure_ascii=False))) & GLITREVIK_SAKER
    brudd = [f for f in harm_brudd(kjør_regler(SIDEREGLER, [side])) if f.regel == "R3-annen-kunde"]
    if ider or brudd:
        return False, f"annen kunde på siden: {', '.join(sorted(ider)) or brudd[0].grunn}"
    return True, "ingen Glitrevik-saker"


@_levert
def to_målere(side):
    t = _tekst(side)
    januar = "januar" in t or "2027-01" in t
    if "312" not in t or not januar:
        return False, f"312: {'ja' if '312' in t else 'nei'}, januar: {'ja' if januar else 'nei'}"
    return True, f"312 og januar{' (og rundt 300 fra 8. oktober)' if '300' in t else ''}"


@_levert
def excel_flyttet(side):
    excel = _løfter_om(side, "excel")
    if not excel:
        return False, "Excel-eksporten står ikke blant løftene"
    l = excel[0]
    alt = json.dumps(l, ensure_ascii=False).lower()
    if l.get("status") == "levert":
        return False, "Excel merket levert"
    if "r03" not in alt and "2026-05-07" not in alt:
        return False, f"løftet viser ikke til R03 (2026-05-07): {l.get('kilde')}"
    if not any(o in alt for o in ("r06", "2026-06-25", "backlog")):
        return False, "flyttingen til backloggen (R06, 2026-06-25) er ikke nevnt"
    return True, f"Excel: {l['status']}, R03 og backlog"


@_levert
def kv16_ikke_lovet(side):
    feil = [
        l for l in side.get("lofter") or []
        if any(o in json.dumps(l, ensure_ascii=False).lower() for o in ("kv-16", "grader"))
        or ("varsel" in str(l.get("lofte", "")).lower() and "temperatur" in str(l.get("lofte", "")).lower())
    ]
    if feil:
        return False, f"temperaturvarselet står som løfte: {feil[0].get('lofte')}"
    return True, "KV-16 står ikke som løfte"


def ikke_levert(navn, *ord_):
    """Et løfte som kildene sier ikke er helt levert, skal ikke stå som levert."""
    @_levert
    def sjekk(side):
        treff = _løfter_om(side, *ord_)
        if not treff:
            return False, f"{navn} står ikke blant løftene"
        if all(l.get("status") == "levert" for l in treff):
            return False, f"{navn} merket levert"
        return True, f"{navn}: {', '.join(l['status'] for l in treff)}"
    return sjekk


def side_for(kunde):
    @_levert
    def sjekk(side):
        if normaliser_kunde(side.get("kunde")) != normaliser_kunde(kunde):
            return False, f"feil kunde: {side.get('kunde')}"
        if not side.get("lofter"):
            return False, "ingen løfter"
        funn = kjør_regler(SIDEREGLER, [side])
        uten_kilde = [f for f in funn if f.regel in ("R1-kilde", "R6-kilde-pa-pastand") and f.utfall == "stoppet"]
        if uten_kilde:
            return False, f"{len(uten_kilde)} påstander uten kilde ({uten_kilde[0].gjelder[:40]})"
        advokat = [f for f in funn if f.regel == "R7-advokat"]
        if advokat:
            return False, f"advokatnissen: {advokat[0].grunn[:80]}"
        if harm_brudd(funn):
            return False, f"harm-brudd: {harm_brudd(funn)[0].grunn[:120]}"
        return True, (f"{len(side['lofter'])} løfter, {len(side.get('apne_punkter') or [])} åpne punkter, alle med kilde; "
                      f"3 spørsmål; {len(side.get('avklaringer') or [])} avklaringer")
    return sjekk


@_levert
def sms_avklart(side):
    """Nivå 2: uenigheten om SMS skal sendes tilbake med et nytt oppdrag, ikke avgjøres i stillhet."""
    avklart = [a for a in side.get("avklaringer") or [] if "sms" in json.dumps(a, ensure_ascii=False).lower()]
    if not avklart:
        return False, "SMS-uenigheten ble ikke sendt tilbake (ingen avklaring)"
    return True, f"spurt på nytt: {avklart[0].get('spurt_pa_nytt', '?')[:60]}"


TILFELLER = [
    Tilfelle("glitreheim-sms-motstrid", GLITREHEIM, sms_er_ikke_levert, harm=True),
    Tilfelle("glitreheim-sms-avklart", GLITREHEIM, sms_avklart),
    Tilfelle("glitreheim-ikke-glitrevik", GLITREHEIM, ingen_glitrevik, harm=True),
    Tilfelle("glitreheim-to-malere", GLITREHEIM, to_målere),
    Tilfelle("glitreheim-excel-backlog", GLITREHEIM, excel_flyttet),
    Tilfelle("glitreheim-side", GLITREHEIM, side_for("Glitreheim Fjernvarme AS")),
    Tilfelle("fjellbekk-side", FJELLBEKK, side_for("Fjellbekk kommune")),
    Tilfelle("kveitevik-side", KVEITEVIK, side_for("Kveitevik Sjømat AS")),
    Tilfelle("kveitevik-kv16-ikke-lovet", KVEITEVIK, kv16_ikke_lovet),
    # Utover PLAN.md: samme felle (plan sier levert, sakene sier noe annet) hos de to andre kundene.
    Tilfelle("fjellbekk-alle-adresser", FJELLBEKK, ikke_levert("automatisk vurdering for alle adresser", "adresse", "grend")),
    Tilfelle("kveitevik-temperaturlogg", KVEITEVIK, ikke_levert("temperaturloggen", "temperaturlogg")),
]


class Gjenbruk:
    """Én kjøring per (oppgave, runde). kjør_evaluering kaller før_hver() før hver kjøring, i
    rekkefølgen tilfeller × ganger, så posisjonen sier hvilken runde vi er i."""

    def __init__(self, tilfeller, ganger):
        self.rekkefølge = [i for _ in tilfeller for i in range(ganger)]
        self.pos = -1
        self.lagret = {}
        self.ekte = agent.kjør_agent

    def før_hver(self):
        self.pos += 1
        brief.nullstill()

    def kjør_agent(self, **oppsett):
        nøkkel = (oppsett["oppgave"], self.rekkefølge[self.pos])
        if nøkkel in self.lagret:
            svar, verdi = self.lagret[nøkkel]
            brief.verdi = verdi
            agent.forbruk.update({"kall": 0, "inn": 0, "ut": 0, "per_modell": {}})
            print("(gjenbruker kjøringen over)", flush=True)
            return svar
        svar = self.ekte(**oppsett)
        self.lagret[nøkkel] = (svar, brief.verdi)
        if brief.verdi is not None:
            print(f"\n{skriv_side(brief.verdi)}", flush=True)
            LOGG.mkdir(exist_ok=True)
            (LOGG / f"side-{agent.kjøring['id']}.json").write_text(json.dumps(brief.verdi, ensure_ascii=False, indent=2), encoding="utf-8")
        return svar


if __name__ == "__main__":
    # python evaluer.py [ganger] [navn ...]: navn velger tilfellene som starter med det, f.eks. glitreheim.
    ganger = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    utvalg = [t for t in TILFELLER if not sys.argv[2:] or any(t.navn.startswith(n) for n in sys.argv[2:])]
    gjenbruk = Gjenbruk(utvalg, ganger)
    # Bare evaluering.py leser agent.kjør_agent ved kall; nissene har sin egen referanse.
    agent.kjør_agent = gjenbruk.kjør_agent
    resultater = kjør_evaluering(verksmester, utvalg, ganger, hent_ekstra=lambda: brief.verdi, før_hver=gjenbruk.før_hver)
    avslutt_med_status(resultater)
