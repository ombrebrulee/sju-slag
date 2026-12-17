"""Verktøyene nissene i forberedelsesverkstedet har. Et verktøy er en
definisjon (det modellen ser) og en kjør-funksjon (det som faktisk skjer).
"kjør": None betyr stub, og da sendes verktøyet ikke til modellen.
"""

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
REFERATER = DATA / "referater"
SAKER = DATA / "saker.json"
LEVERANSEPLAN = DATA / "leveranseplan.json"

STATUSER = ["åpen", "i arbeid", "venter på kunde", "løst", "avvist"]


def normaliser_kunde(navn):
    """Små bokstaver, ett mellomrom, uten «AS»/«ASA» til slutt. «Glitreheim Fjernvarme» og
    «glitreheim  fjernvarme AS» blir like, men «Glitrevik» blir aldri lik «Glitreheim»."""
    s = " ".join(re.sub(r"[.,]", " ", str(navn if navn is not None else "")).lower().split())
    for hale in (" asa", " as"):
        if s.endswith(hale):
            return s[: -len(hale)]
    return s


def finn_kunde(kunde, kunder):
    """Gir kundenavnet slik det står i dataene, bare ved eksakt treff (etter normalisering).
    Ellers en feil med forslag og alle navnene, så modellen kan prøve igjen."""
    mål = normaliser_kunde(kunde)
    kunder = list(dict.fromkeys(kunder))
    for k in kunder:
        if normaliser_kunde(k) == mål:
            return k
    ord_ = mål.split()
    forslag = [k for k in kunder if ord_ and any(o in normaliser_kunde(k) for o in ord_ if len(o) >= 4)]
    mente = f" Mente du {' eller '.join(f'«{k}»' for k in forslag)}?" if forslag else ""
    raise ValueError(
        f"Fant ingen kunde som heter «{kunde}». Bruk hele navnet, en del av navnet holder ikke.{mente} "
        f"Kundene er: {', '.join(kunder)}."
    )


def _les_referat(fil):
    """Et referat er markdown med frontmatter øverst: nøkkel: verdi mellom to ---."""
    rå = fil.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", rå, re.S)
    if not m:
        raise ValueError(f"{fil.name} mangler frontmatter.")
    felt = {}
    for linje in m.group(1).split("\n"):
        i = linje.find(":")
        if i > 0:
            felt[linje[:i].strip()] = linje[i + 1 :].strip()
    return {
        "id": felt.get("id"),
        "dato": felt.get("dato"),
        "kunde": felt.get("kunde"),
        "type": felt.get("type"),
        "tittel": felt.get("tittel"),
        "deltakere": [d.strip() for d in felt.get("deltakere", "").split(",") if d.strip()],
        "tekst": m.group(2).strip(),
    }


def _alle_referater():
    """Alle referatene, eldste først."""
    return sorted((_les_referat(f) for f in REFERATER.glob("*.md")), key=lambda r: (r["dato"], r["id"]))


def _for_kunde(alle, kunde):
    """Godtar hele kundenavnet eller en del av det (Fjellbekk). Uten kunde: alle referatene."""
    s = str(kunde if kunde is not None else "").strip().lower()
    if not s:
        return alle
    treff = [r for r in alle if s in r["kunde"].lower()]
    if not treff:
        kunder = ", ".join(dict.fromkeys(r["kunde"] for r in alle))
        raise ValueError(f"Fant ingen referater for kunden «{kunde}». Kundene i referatene er: {kunder}")
    return treff


def _les_referater(referat=None, kunde=None):
    alle = _for_kunde(_alle_referater(), kunde)
    if not referat:
        return [{k: v for k, v in r.items() if k != "tekst"} for r in alle]
    s = str(referat).strip().lower()
    for r in alle:
        if r["id"].lower() == s or r["dato"] == s:
            return r
    liste = ", ".join(f"{r['id']} ({r['dato']})" for r in alle)
    raise ValueError(f"Fant ikke referatet «{referat}». Referatene er: {liste}")


les_referater = {
    "definisjon": {
        "name": "les_referater",
        "description": (
            "Leser møtereferatene, fra kundemøter og interne møter, for alle kundene våre. "
            "Uten referat: en liste med id, dato, kunde, type, tittel og deltakere, eldste først. "
            "Med referat (id eller dato): hele referatet med teksten. Med kunde: bare referatene for den kunden."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "referat": {"type": "string", "description": "Id (R03) eller dato (2026-05-07)."},
                "kunde": {"type": "string", "description": "Kundens navn eller en del av det, f.eks. «Glitreheim». Utelat for alle kundene."},
            },
        },
    },
    "kjør": _les_referater,
}


def _sok_i_referater(sok=None, kunde=None):
    ordene = str(sok if sok is not None else "").strip().lower().split()
    if not ordene:
        raise ValueError("Si hva du vil søke etter, f.eks. «budsjett».")
    resultat = []
    for r in _for_kunde(_alle_referater(), kunde):
        avsnitt = [
            linje.strip()
            for linje in r["tekst"].split("\n")
            if linje.strip() and all(o in linje.strip().lower() for o in ordene)
        ]
        if avsnitt:
            resultat.append({"id": r["id"], "dato": r["dato"], "kunde": r["kunde"], "type": r["type"], "tittel": r["tittel"], "treff": avsnitt})
    if not resultat:
        return f"Ingen treff på «{sok}» i referatene. Prøv et annet ord, eller les_referater for å se alle."
    return resultat


sok_i_referater = {
    "definisjon": {
        "name": "sok_i_referater",
        "description": (
            "Søker etter ord i alle møtereferatene. Gir avsnittene der alle ordene finnes, med id, dato, kunde og type på referatet. "
            "Med kunde: bare den kundens referater. Søket ser ikke sammenhengen rundt, så les referatet med les_referater når du har funnet det."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sok": {"type": "string", "description": "Ett eller flere ord, f.eks. «budsjett» eller «go-live dato»."},
                "kunde": {"type": "string", "description": "Kundens navn eller en del av det, f.eks. «Glitreheim». Utelat for alle kundene."},
            },
            "required": ["sok"],
        },
    },
    "kjør": _sok_i_referater,
}


def _alle_saker():
    return json.loads(SAKER.read_text(encoding="utf-8"))


def _alle_planer():
    return json.loads(LEVERANSEPLAN.read_text(encoding="utf-8"))


def alle_kunder():
    """Alle kundenavnene som finnes i sakene, planene og referatene."""
    navn = [s["kunde"] for s in _alle_saker()] + [p["kunde"] for p in _alle_planer()] + [r["kunde"] for r in _alle_referater()]
    return list(dict.fromkeys(navn))


def _hent_saker(kunde=None, status=None):
    saker = _alle_saker()
    if kunde is not None and str(kunde).strip():
        # Eksakt treff: «Glitre» skal ikke gi både Glitreheim og Glitrevik.
        navn = finn_kunde(kunde, (s["kunde"] for s in saker))
        saker = [s for s in saker if s["kunde"] == navn]
    if status is not None and str(status).strip():
        st = str(status).strip().lower()
        if st not in STATUSER:
            raise ValueError(f"Ukjent status «{status}». Gyldige verdier: {', '.join(STATUSER)}. Utelat status for alle sakene.")
        saker = [s for s in saker if s["status"] == st]
    return saker


hent_saker = {
    "definisjon": {
        "name": "hent_saker",
        "description": (
            "Henter saker fra saksverktøyet, med status, datoer, ansvarlig og kommentarer. "
            "Filtrer på kunde og status. Status er en av: åpen, i arbeid, venter på kunde, løst, avvist. "
            "Kunden må være hele navnet (AS kan utelates). En del av navnet gir en feil med navnene som finnes, "
            "fordi to kunder kan ha nesten like navn."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "kunde": {"type": "string", "description": "Kundens fulle navn, f.eks. «Glitreheim Fjernvarme AS». Utelat for alle kundene."},
                "status": {"type": "string", "description": "En av: åpen, i arbeid, venter på kunde, løst, avvist. Utelat for alle."},
            },
        },
    },
    "kjør": _hent_saker,
}


def _les_leveranseplan(kunde=None, milepael=None):
    planer = _alle_planer()
    if kunde is not None and str(kunde).strip():
        s = normaliser_kunde(kunde)
        kjente = alle_kunder()
        eksakt = [k for k in kjente if normaliser_kunde(k) == s]
        # En del av navnet holder, men bare når den peker på én kunde. «Fjernvarme» passer to.
        treff = eksakt or [k for k in kjente if s and s in normaliser_kunde(k)]
        planliste = ", ".join(p["kunde"] for p in planer)
        if len(treff) > 1:
            raise ValueError(f"«{kunde}» passer flere kunder: {', '.join(treff)}. Bruk hele navnet. Planene gjelder: {planliste}.")
        plan = next((p for p in planer if treff and p["kunde"] == treff[0]), None)
        if plan is None:
            hvem = f"{treff[0]} har ingen leveranseplan her" if treff else f"Fant ingen leveranseplan for «{kunde}»"
            raise ValueError(f"{hvem}. Planene gjelder: {planliste}.")
        planer = [plan]
    if not milepael or not str(milepael).strip():
        return planer[0] if len(planer) == 1 and kunde else planer
    m = str(milepael).strip().upper()
    funnet = [(p, x) for p in planer for x in p["milepæler"] if x["id"].upper() == m]
    if not funnet:
        gyldige = "; ".join(f"{p['kunde']}: {', '.join(x['id'] for x in p['milepæler'])}" for p in planer)
        raise ValueError(f"Fant ikke milepælen «{milepael}». Gyldige id-er: {gyldige}.")
    if len(funnet) > 1:
        raise ValueError(f"{m} finnes i flere planer ({', '.join(p['kunde'] for p, _ in funnet)}). Send med kunde.")
    p, x = funnet[0]
    return {"kunde": p["kunde"], "prosjekt": p["prosjekt"], "milepæl": x}



les_leveranseplan = {
    "definisjon": {
        "name": "les_leveranseplan",
        "description": (
            "Leser leveranseplanene: milepælene med planlagt dato, status og hva som inngår. Det finnes én plan per kunde. "
            "Uten kunde: alle planene. Med kunde: bare den kundens plan. Milepælene er nummerert per plan (M1, M2 ...), "
            "så send med kunde når du spør etter en milepæl."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "kunde": {"type": "string", "description": "Kundens navn eller en del av det som bare passer én kunde, f.eks. «Glitreheim». Utelat for alle planene."},
                "milepael": {"type": "string", "description": "Id på milepælen, f.eks. M2."},
            },
        },
    },
    "kjør": _les_leveranseplan,
}
