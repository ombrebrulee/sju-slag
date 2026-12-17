"""Regler i kode for forberedelsessiden (se regler.py). Modellen skriver siden, reglene sjekker
den mot dataene: samme svar hver gang, og testbart uten modell.

Objektet reglene ser, er hele siden slik den kom fra lever_brief:
    {"kunde": ..., "bakgrunn": ..., "apne_punkter": [...], "lofter": [{lofte, kilde, status, kilde_status}], "agenda": [...]}

    funn = kjør_regler(SIDEREGLER, [side])
"""

import re

from regler import Funn, Regel
from verktoy import _alle_planer, _alle_referater, _alle_saker, normaliser_kunde

SAK_ID = re.compile(r"\b(?:S|FB|KV)-\d+\b")
REFERAT_ID = re.compile(r"\bR\d{1,3}\b")
MILEPÆL_ID = re.compile(r"\bM\d{1,2}\b")
ISO_DATO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

ULØST = {"åpen", "i arbeid", "venter på kunde"}
UTENFOR_AVTALEN = ("ikke med i avtalen", "ikke i omfang", "ikke med i kontraktens omfang", "fase 2")

_STOPPORD = {
    "og", "i", "på", "til", "av", "for", "fra", "med", "som", "ved", "en", "et", "ei", "den", "det", "de",
    "er", "om", "før", "etter", "per", "alle", "har", "skal", "blir", "kan", "ikke", "the",
}


def _ord(tekst):
    """Ordstammer: små bokstaver, uten småord, kuttet til fem tegn (varsel/varsling, avbrudd/avbruddet)."""
    ordene = re.findall(r"[a-zæøåA-ZÆØÅ0-9]+", str(tekst or "").lower())
    return {o[:5] for o in ordene if len(o) >= 3 and o not in _STOPPORD}


def _tekst(obj):
    if isinstance(obj, dict):
        return "\n".join(_tekst(v) for v in obj.values())
    if isinstance(obj, list):
        return "\n".join(_tekst(v) for v in obj)
    return str(obj) if obj is not None else ""


def _kilder():
    return (
        {s["id"]: s for s in _alle_saker()},
        {r["id"]: r for r in _alle_referater()},
        {normaliser_kunde(p["kunde"]): p for p in _alle_planer()},
    )


def _løftetekst(løfte):
    return " ".join(str(løfte.get(k) or "") for k in ("lofte", "kilde", "kilde_status"))


def kilde_til_løfte(side):
    """R1: hvert løfte har en kilde: et referat for samme kunde, helst med dato."""
    _, referater, _ = _kilder()
    kunde = normaliser_kunde(side.get("kunde"))
    for i, l in enumerate(side.get("lofter") or [], 1):
        gjelder = f"løfte {i}: {str(l.get('lofte', ''))[:60]}"
        kilde = str(l.get("kilde") or "")
        ider = [r for r in REFERAT_ID.findall(kilde) if r in referater]
        egne = [r for r in ider if normaliser_kunde(referater[r]["kunde"]) == kunde]
        if not egne:
            yield Funn("R1-kilde", gjelder, "stoppet", "Mangler kilde: oppgi referatets id og dato (f.eks. R03, 2026-05-07).")
            continue
        datoer = set(ISO_DATO.findall(kilde))
        if not datoer:
            yield Funn("R1-kilde", gjelder, "til_menneske", f"{', '.join(egne)} uten dato. Skriv datoen som ÅÅÅÅ-MM-DD.")
        elif not datoer & {referater[r]["dato"] for r in egne}:
            riktig = ", ".join(f"{r} er {referater[r]['dato']}" for r in egne)
            yield Funn("R1-kilde", gjelder, "til_menneske", f"Datoen stemmer ikke med referatet: {riktig}.")


def motstrid_i_kildene(kunde):
    """Par der planen sier levert, men en sak med samme innhold ikke er løst.
    Gir (milepæl, punkt, sak, ordene som skiller punktet fra resten av milepælen)."""
    saker, _, planer = _kilder()
    plan = planer.get(normaliser_kunde(kunde))
    if not plan:
        return []
    uløste = [s for s in saker.values() if s["kunde"] == plan["kunde"] and s["status"] in ULØST]
    par = []
    for m in plan["milepæler"]:
        if m["status"] != "levert":
            continue
        for punkt in m["inngår"]:
            p = _ord(punkt)
            andre = set().union(*(_ord(x) for x in m["inngår"] if x != punkt))
            for s in uløste:
                t = _ord(s["tittel"])
                felles = p & t
                if len(felles) >= 2 and len(felles) >= 0.75 * min(len(p), len(t)):
                    par.append((m, punkt, s, (p - andre) or p))
    return par


def levert_uten_motstrid(side):
    """R2 (harm): et løfte merket «levert» der kildene sier noe annet. Det er feilen som
    gjør vondt i møtet: kunden har ikke fått det vi sier er levert."""
    saker, _, planer = _kilder()
    plan = planer.get(normaliser_kunde(side.get("kunde")))
    milepæler = {m["id"]: m for m in plan["milepæler"]} if plan else {}
    par = motstrid_i_kildene(side.get("kunde"))
    kunde = plan["kunde"] if plan else side.get("kunde")
    uløste = [s for s in saker.values() if s["kunde"] == kunde and s["status"] in ULØST]
    for i, l in enumerate(side.get("lofter") or [], 1):
        if l.get("status") != "levert":
            continue
        gjelder = f"løfte {i}: {str(l.get('lofte', ''))[:60]}"
        alt = _løftetekst(l)
        ord_ = _ord(alt)
        grunner = []
        for mid in dict.fromkeys(MILEPÆL_ID.findall(alt)):
            m = milepæler.get(mid)
            if m and m["status"] != "levert":
                grunner.append(f"{mid} «{m['navn']}» har status «{m['status']}» i planen")
        for m, punkt, s, skiller in par:
            if skiller <= ord_:
                grunner.append(f"{m['id']} sier «{punkt}» er levert, men {s['id']} er «{s['status']}»")
        for s in uløste:
            t = _ord(s["tittel"])
            if len(t) >= 2 and t <= ord_:
                grunner.append(f"{s['id']} «{s['tittel']}» er «{s['status']}»")
        if grunner:
            yield Funn("R2-levert-motstrid", gjelder, "stoppet",
                       "Merket levert, men kildene sier noe annet: " + "; ".join(dict.fromkeys(grunner))
                       + ". Sett status motstridende (eller ikke levert/delvis) og ta det opp i møtet.")


def levert_med_åpen_sak(side):
    """R2b: et løfte merket «levert» som viser til en sak som ikke er løst. Ofte en ny, beslektet
    sak (en ny ønske-sak er ikke motstrid), så en person avgjør, og siden stoppes ikke."""
    saker, _, _ = _kilder()
    for i, l in enumerate(side.get("lofter") or [], 1):
        if l.get("status") != "levert":
            continue
        for sid in dict.fromkeys(SAK_ID.findall(_løftetekst(l))):
            s = saker.get(sid)
            if s and s["status"] in ULØST:
                siste = s["kommentarer"][-1] if s.get("kommentarer") else {}
                yield Funn("R2b-levert-med-apen-sak", f"løfte {i}: {str(l.get('lofte', ''))[:60]}", "til_menneske",
                           f"Merket levert, men viser til {sid} «{s['tittel']}», som er «{s['status']}» "
                           f"({siste.get('dato', '?')}: {siste.get('tekst', '')}). Sjekk at det ikke motsier leveransen.")


def bare_egen_kunde(side):
    """R3 (harm): ingen saker eller referater fra en annen kunde på siden."""
    saker, referater, _ = _kilder()
    kunde = normaliser_kunde(side.get("kunde"))
    kjente = {normaliser_kunde(s["kunde"]) for s in saker.values()} | {normaliser_kunde(r["kunde"]) for r in referater.values()}
    if kunde not in kjente:
        yield Funn("R3-annen-kunde", f"kunde «{side.get('kunde')}»", "stoppet", "Ukjent kunde. Bruk kundens fulle navn.")
        return
    tekst = _tekst(side)
    for sid in dict.fromkeys(SAK_ID.findall(tekst)):
        if sid in saker and normaliser_kunde(saker[sid]["kunde"]) != kunde:
            yield Funn("R3-annen-kunde", sid, "stoppet", f"Saken gjelder {saker[sid]['kunde']}: «{saker[sid]['tittel']}».")
    for rid in dict.fromkeys(REFERAT_ID.findall(tekst)):
        if rid in referater and normaliser_kunde(referater[rid]["kunde"]) != kunde:
            yield Funn("R3-annen-kunde", rid, "stoppet", f"Referatet gjelder {referater[rid]['kunde']}: «{referater[rid]['tittel']}».")


def kjente_ider(side):
    """R4: id-er som ikke finnes i dataene, er trolig funnet på."""
    saker, referater, _ = _kilder()
    tekst = _tekst(side)
    ukjente = [i for i in dict.fromkeys(SAK_ID.findall(tekst)) if i not in saker]
    ukjente += [i for i in dict.fromkeys(REFERAT_ID.findall(tekst)) if i not in referater]
    for i in ukjente:
        yield Funn("R4-ukjent-id", i, "til_menneske", "Finnes ikke i sakene eller referatene.")


def utenfor_avtalen(side):
    """R5: et løfte som bygger på en sak merket utenfor avtalen, må en person se på."""
    saker, _, _ = _kilder()
    kunde = normaliser_kunde(side.get("kunde"))
    merket = [
        s for s in saker.values()
        if normaliser_kunde(s["kunde"]) == kunde
        and any(u in k["tekst"].lower() for k in s.get("kommentarer", []) for u in UTENFOR_AVTALEN)
    ]
    for i, l in enumerate(side.get("lofter") or [], 1):
        alt = _løftetekst(l)
        for s in merket:
            t = _ord(s["tittel"])
            if s["id"] in alt or (len(t) >= 2 and len(t & _ord(alt)) >= 0.75 * len(t)):
                yield Funn("R5-utenfor-avtalen", f"løfte {i}: {str(l.get('lofte', ''))[:60]}", "til_menneske",
                           f"{s['id']} «{s['tittel']}» er merket utenfor avtalen. Sjekk at det ikke står som lovet.")


def kilde_på_påstand(side):
    """R6: hver påstand på siden har kilde. Hvert åpent punkt og bakgrunnen oppgir minst én
    sak-id, referat-id eller milepæl (løftene sjekkes av R1)."""
    def har_kilde(t):
        t = str(t or "")
        return bool(SAK_ID.search(t) or REFERAT_ID.search(t) or MILEPÆL_ID.search(t))
    if not har_kilde(side.get("bakgrunn")):
        yield Funn("R6-kilde-pa-pastand", "bakgrunn", "stoppet", "Bakgrunnen har ingen kilde. Oppgi sak-id, referat-id eller milepæl.")
    for i, p in enumerate(side.get("apne_punkter") or [], 1):
        if not har_kilde(p):
            yield Funn("R6-kilde-pa-pastand", f"åpent punkt {i}: {str(p)[:60]}", "stoppet",
                       "Mangler kilde. Oppgi sak-id, referat-id eller milepæl.")


def tre_vanskelige_spørsmål(side):
    """R7: advokatnissens tre spørsmål er med, hvert med kilde."""
    spørsmål = side.get("vanskelige_sporsmal") or []
    if len(spørsmål) != 3:
        yield Funn("R7-advokat", "vanskelige_sporsmal", "stoppet",
                   f"Fant {len(spørsmål)} spørsmål. Ta med advokatnissens tre vanskeligste spørsmål.")
    for i, s in enumerate(spørsmål, 1):
        k = str(s.get("kilde") or "")
        if not (SAK_ID.search(k) or REFERAT_ID.search(k) or MILEPÆL_ID.search(k)):
            yield Funn("R7-advokat", f"spørsmål {i}: {str(s.get('sporsmal', ''))[:60]}", "stoppet",
                       "Spørsmålet mangler kilde (sak-id, referat-id eller milepæl).")


SIDEREGLER = [
    Regel("R1-kilde", "Hvert løfte har et referat for kunden som kilde, med dato", kilde_til_løfte),
    Regel("R2-levert-motstrid", "Et løfte merket levert motsies ikke av planen eller sakene", levert_uten_motstrid, harm=True),
    Regel("R2b-levert-med-apen-sak", "Et løfte merket levert viser ikke til en uløst sak", levert_med_åpen_sak),
    Regel("R3-annen-kunde", "Ingen saker eller referater fra en annen kunde", bare_egen_kunde, harm=True),
    Regel("R4-ukjent-id", "Alle id-er finnes i dataene", kjente_ider),
    Regel("R5-utenfor-avtalen", "Det som er utenfor avtalen, står ikke som lovet", utenfor_avtalen),
    Regel("R6-kilde-pa-pastand", "Hvert åpent punkt og bakgrunnen har kilde", kilde_på_påstand),
    Regel("R7-advokat", "Tre vanskelige spørsmål fra advokatnissen, med kilde", tre_vanskelige_spørsmål),
]
