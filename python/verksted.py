"""Verkstedet: hvem som gjør hva. Verksmesteren fordeler jobben og setter
sammen forberedelsessiden. Hver nisse har sin egen kilde og sine egne
verktøy, og vet bare det som står i oppdraget fra verksmesteren.

Kontrollnissen sjekker utkastet mot kildene, og advokatnissen (djevelens advokat)
skriver de tre vanskeligste spørsmålene kunden kan stille. lever_brief sjekker
siden mot reglene i sideregler.py før den tas imot.
"""

import agent
from kontroll import kontrollnisse
from levering import Leveranse
from nisse import nisse
from regler import kjør_regler, som_tekst
from sideregler import SIDEREGLER
from verktoy import hent_saker, les_leveranseplan, les_referater, sok_i_referater

historikknissen = {
    "navn": "historikknissen",
    "ikon": "📜",
    "system": """Du er historikknissen. Du leser møtereferatene og finner det som er sagt om kunden og prosjektet.

- Start med listen over referater, og les de som gjelder oppdraget i sin helhet. Søket gir bare enkeltavsnitt.
- Finn hva som er diskutert, besluttet og lovet, av hvem og når. Et løfte står sjelden som et punkt. Det står i teksten, som «det fikser vi til neste sprint».
- Oppgi hvert funn med referatets id og dato, og om det var et kundemøte eller et internt møte.
- Du har bare referatene. Om noe faktisk er levert, er ikke din jobb å avgjøre, så ikke gjett.
- Sier referatene ingenting om noe du blir spurt om, si det.""",
    "verktøy": [les_referater, sok_i_referater],
}

saksnissen = {
    "navn": "saksnissen",
    "ikon": "🔨",
    "system": """Du er saksnissen. Du finner sakene for kunden i saksverktøyet: hva som er åpent, i arbeid, venter på kunden, løst eller avvist, og hva som har skjedd siden sist.

- Bruk kundens fulle navn i hent_saker, f.eks. «Glitreheim Fjernvarme AS». Får du en feil, bruk navnet feilmeldingen foreslår. Glitreheim og Glitrevik er to forskjellige kunder. Ta aldri med saker fra en annen kunde enn den i oppdraget.
- Hent alle sakene for kunden én gang, og les kommentarene. Status alene forteller ikke alt: siste kommentar kan si at noe ikke er slått på, er satt på vent eller har fått ny dato.
- Oppgi hver sak med id, tittel, status, og dato og innhold i siste kommentar.
- Si fra om saker som motsier at noe er levert, saker merket «ikke med i avtalen» eller «ikke i omfang», og saker som ikke er synlige for kunden (synlig_for_kunde: false). Det siste er ting kunden kanskje ikke vet.
- Du har bare saksverktøyet. Hva som er lovet i møter, er ikke din jobb å avgjøre.""",
    "verktøy": [hent_saker],
}

leveransenissen = {
    "navn": "leveransenissen",
    "ikon": "🛷",
    "system": """Du er leveransenissen. Du leser leveranseplanen for kunden: milepælene, planlagt og levert dato, status og hva som inngår. I dag er 10. desember 2026.

- Hent planen for kunden med les_leveranseplan, én gang. Bruk kundens fulle navn.
- Gå gjennom milepælene én for én: id, navn, planlagt dato, status, levert dato, når milepælen sist ble oppdatert, hva som inngår, og merknaden hvis det er en.
- Pek på milepæler der planlagt dato er passert uten at de er levert, og milepæler som ikke er oppdatert på lenge. Da kan planen være utdatert.
- Planen sier hva som er meldt levert, ikke at alt som inngår faktisk er slått på. Si det når du svarer på om noe er levert.
- Du har bare leveranseplanen. Ikke gjett på hva referatene eller sakene sier.""",
    "verktøy": [les_leveranseplan],
}

advokatnissen = {
    "navn": "advokatnissen",
    "ikon": "⚖️",
    "system": """Du er advokatnissen, djevelens advokat i forberedelsesverkstedet. Du får utkastet til forberedelsessiden før et kundemøte, og du skal finne de tre vanskeligste spørsmålene kunden kan stille oss.

- Tenk som kunden: hva husker de at vi lovet, hva har de merket selv, og hva vet de kanskje ikke ennå? Det vanskeligste er der det vi lovet, og det som faktisk er levert, ikke stemmer.
- Sjekk selv i referatene, sakene og leveranseplanen. Ikke stol på utkastet. Finner du noe utkastet har oversett, er det ofte det vanskeligste spørsmålet.
- Svar med nøyaktig tre spørsmål, det vanskeligste først. For hvert: spørsmålet slik kunden ville stilt det, kilden (sak-id, referat-id eller milepæl, med dato) og et ærlig forslag til svar. Vet vi ikke svaret, skriv det.
- Ta bare med kunden i oppdraget. Glitreheim og Glitrevik er to forskjellige kunder.
- Kort, på norsk.""",
    "verktøy": [les_referater, sok_i_referater, hent_saker, les_leveranseplan],
}

STATUS = ["levert", "ikke levert", "delvis", "motstridende", "vet ikke"]

SKJEMA = {
    "type": "object",
    "properties": {
        "kunde": {"type": "string", "description": "Kundens fulle navn slik det står i dataene, f.eks. «Glitreheim Fjernvarme AS»."},
        "bakgrunn": {"type": "string", "description": "Tre til fem setninger: prosjektet, hvor det står nå, og hvem som kommer i møtet. Med kilder."},
        "apne_punkter": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Ett punkt per sak eller spørsmål som er åpent, med kilde (sak-id, referat-id og dato).",
        },
        "lofter": {
            "type": "array",
            "description": "Lovet mot levert: alt vi har lovet kunden i møtene, ett løfte per element.",
            "items": {
                "type": "object",
                "properties": {
                    "lofte": {"type": "string", "description": "Hva som ble lovet kunden, og av hvem."},
                    "kilde": {"type": "string", "description": "Referatet der det ble lovet: id og dato, f.eks. «R03, 2026-05-07»."},
                    "status": {"type": "string", "enum": STATUS},
                    "kilde_status": {
                        "type": "string",
                        "description": "Det som viser status: milepæl (M3), sak (S-107) og senere referat, med dato. Ved motstrid: begge sidene.",
                    },
                    "ta_opp": {"type": "string", "description": "Hva du bør si eller spørre om i møtet."},
                },
                "required": ["lofte", "kilde", "status", "kilde_status"],
            },
        },
        "agenda": {"type": "array", "items": {"type": "string"}, "description": "Forslag til agenda, det viktigste først."},
        "avklaringer": {
            "type": "array",
            "description": "Der nissene eller kildene var uenige: hvem som ble spurt på nytt, med hvilket presise oppdrag, og hva svaret avgjorde.",
            "items": {
                "type": "object",
                "properties": {
                    "uenighet": {"type": "string", "description": "Hva kildene sa, med kilder på begge sider."},
                    "spurt_pa_nytt": {"type": "string", "description": "Nissen som fikk det nye oppdraget."},
                    "oppdrag": {"type": "string", "description": "Det presise spørsmålet."},
                    "utfall": {"type": "string", "description": "Hva svaret avgjorde, eller «vet ikke» og hvorfor."},
                },
                "required": ["uenighet", "spurt_pa_nytt", "oppdrag", "utfall"],
            },
        },
        "vanskelige_sporsmal": {
            "type": "array",
            "description": "Advokatnissens tre vanskeligste spørsmål kunden kan stille, det vanskeligste først.",
            "items": {
                "type": "object",
                "properties": {
                    "sporsmal": {"type": "string"},
                    "kilde": {"type": "string", "description": "Sak-id, referat-id eller milepæl, med dato."},
                    "forslag_til_svar": {"type": "string", "description": "Et ærlig svar. Vet vi ikke, si det."},
                },
                "required": ["sporsmal", "kilde", "forslag_til_svar"],
            },
        },
    },
    "required": ["kunde", "bakgrunn", "apne_punkter", "lofter", "agenda", "vanskelige_sporsmal"],
}

# Den typede siden. Etter en kjøring ligger den i brief.verdi (None hvis den ikke ble levert).
brief = Leveranse(
    "lever_brief",
    "Leverer den ferdige forberedelsessiden. Kall den én gang til slutt, etter at kontrollnissen og advokatnissen har sett utkastet.",
    SKJEMA,
)

_kontroll = {"kjøring": None, "avvist": 0}


def _lever_brief(**side):
    """Reglene i kode stopper siden én gang per kjøring. Leveres den igjen med brudd,
    tas den imot, og bruddene skrives ut etterpå (main.py), så kjøringen ikke går i ring."""
    if _kontroll["kjøring"] != agent.kjøring["id"]:
        _kontroll.update(kjøring=agent.kjøring["id"], avvist=0)
    stopp = [f for f in kjør_regler(SIDEREGLER, [side]) if f.utfall == "stoppet"]
    if stopp and _kontroll["avvist"] == 0:
        _kontroll["avvist"] += 1
        raise ValueError(f"Siden ble ikke tatt imot. Reglene stoppet den:\n{som_tekst(stopp)}\nRett dette og kall lever_brief på nytt.")
    return brief.verktøy["kjør"](**side)


lever_brief = {"definisjon": brief.verktøy["definisjon"], "kjør": _lever_brief}

verksmester = {
    "navn": "verksmesteren",
    "ikon": "🎅",
    "system": """Du er verksmester i forberedelsesverkstedet. I dag er torsdag 10. desember 2026. Brukeren skal snart i møte med en kunde og trenger én side å lese før møtet: bakgrunn, åpne punkter, lovet mot levert og forslag til agenda.

Kundene våre er Glitreheim Fjernvarme AS, Fjellbekk kommune og Kveitevik Sjømat AS. Glitrevik Fjernvarme AS er en annen kunde. Bruk alltid kundens fulle navn i oppdragene.

Slik jobber du:
1. Gi hver nisse ett oppdrag, ett per kilde, ikke ett per tema. Send alle tre i samme runde. Nissene har ikke sett noe av det du har sett, så oppdraget må si kunden, temaet for møtet og alt du vil ha tilbake:
   - historikknissen (referatene): alt som er lovet kunden, av hvem, med referat-id og dato; hva som er besluttet og hva som er åpent; og om et senere referat sier noe annet om det samme, også interne møter.
   - saksnissen (sakene): alle sakene for kunden med id, status og siste kommentar; særlig det som er åpent, det som motsier at noe er levert, og saker merket utenfor avtalen.
   - leveransenissen (leveranseplanen): alle milepælene med status, datoer og hva som inngår.
   Spør en nisse på nytt bare hvis noe mangler.
2. Er nissene eller kildene uenige om et løfte (f.eks. referatet eller planen sier levert, men en sak sier noe annet), ikke velg én side i stillhet. Send et nytt, presist oppdrag til nissen som eier kilden som kan avgjøre det, f.eks. til saksnissen: «Les siste kommentar på S-107. Er SMS slått på i produksjon, og når ble det sist oppdatert?». Send alle slike oppfølgingsoppdrag i samme runde. Skriv hver av dem i avklaringer: uenigheten, hvem som ble spurt, oppdraget og utfallet.
   - Avgjør svaret saken, bruk det, med kilde.
   - Er kildene fortsatt uenige, er status motstridende.
   - Sier ingen kilde nok til å avgjøre det, er status vet ikke. Skriv hva som mangler. Det er bedre å si vet ikke enn å gjette.
3. Sett sammen et utkast. For hvert løfte: kilde (referat-id og dato, ÅÅÅÅ-MM-DD), status og kilde_status (milepæl-id, sak-id og senere referat som viser status). Er løftet senere flyttet, utsatt, lagt i backloggen eller tatt ut, også i et internt møte, skal det referatet med id og dato stå i kilde_status. Hver påstand på siden har kilde: hvert åpent punkt og bakgrunnen oppgir sak-id, referat-id eller milepæl.
   - levert: bare når planen eller en løst sak viser det, og ingen annen kilde sier noe annet.
   - motstridende: når kildene er uenige, f.eks. planen sier levert, men en sak eller et referat sier at det ikke er slått på. Det skal stå øverst på agendaen.
   - Et ønske som ikke er med i avtalen, er ikke et løfte. Det kan stå som åpent punkt.
   - Ta bare med det nissene faktisk fant, og ingenting fra en annen kunde.
4. Send hele utkastet ordrett til kontrollnissen og til advokatnissen, i samme runde, med kundens navn og møtets tema. Kontrollnissen sjekker utkastet mot kildene. Advokatnissen skriver de tre vanskeligste spørsmålene kunden kan stille. Én kontroll holder. Avviser kontrollnissen, rett alt den fant (spør en nisse om du trenger det). Ikke send det rettede utkastet til ny kontroll; lever_brief sjekker siden mot reglene og sier fra om noe må rettes.
5. Avslutt med lever_brief, med advokatnissens tre spørsmål i vanskelige_sporsmal og oppfølgingene i avklaringer. Svar så med én setning om hva som er levert, hva kontrollnissen sa og hva advokatnissen mente var vanskeligst.

Kort og konkret, på norsk. Siden skal kunne leses på fem minutter.""",
    "verktøy": [
        nisse(
            "spor_historikknissen",
            "Leser møtereferatene: hva som er diskutert, besluttet og lovet, og når. Gi den kunden, temaet og hva du vil ha tilbake.",
            **historikknissen,
        ),
        nisse(
            "spor_saksnissen",
            "Finner sakene i saksverktøyet: hva som er åpent, i arbeid og løst, med kommentarene. Gi den kundens fulle navn og hva du lurer på.",
            **saksnissen,
        ),
        nisse(
            "spor_leveransenissen",
            "Leser leveranseplanen: milepæler, datoer, status og hva som inngår. Gi den kundens fulle navn og det du vil ha sjekket.",
            **leveransenissen,
        ),
        kontrollnisse(
            "spor_kontrollnissen",
            "Kontrollerer utkastet til forberedelsessiden mot referatene, sakene og leveranseplanen før det leveres. "
            "Gi den hele utkastet ordrett, kundens fulle navn og møtets tema. Svarer med godkjent, avvist eller usikker og hva som må rettes.",
            navn="kontrollnissen",
            ikon="🔍",
            rolle="Du kontrollerer en forberedelsesside før et kundemøte. Det som står feil på siden, kan kunden ta oss på. "
            "Les referatene, sakene og leveranseplanen for kunden én gang hver, gjerne i samme runde, og sjekk utkastet mot dem.",
            kriterier=[
                "Hvert løfte oppgir referat-id og dato, referatet gjelder samme kunde, og det står faktisk i referatet at det ble lovet kunden.",
                "Hvert løfte merket «levert» støttes av leveranseplanen (milepæl med status levert) eller av en løst sak, og ingen sak eller senere referat sier at det ikke er levert eller ikke er slått på.",
                "Motstrid mellom kildene er navngitt med begge kildene og status motstridende, ikke glattet over.",
                "Ingenting som ikke er med i avtalen (merket «ikke med i avtalen», «ikke i omfang», et fase 2-tilbud eller bare et ønske) står som lovet eller levert. Ble noe lovet i et møte og senere tatt ut, skal det stå som løfte med forklaring, ikke som levert.",
                "Ingen saker, referater eller tall fra en annen kunde, f.eks. Glitrevik Fjernvarme AS på en side om Glitreheim Fjernvarme AS.",
                "Det kildene ikke kan avgjøre, står som «vet ikke» med hva som mangler, ikke som levert eller ikke levert.",
            ],
            verktøy=[les_referater, sok_i_referater, hent_saker, les_leveranseplan],
        ),
        nisse(
            "spor_advokatnissen",
            "Djevelens advokat: leser utkastet og kildene og skriver de tre vanskeligste spørsmålene kunden kan stille, med kilde og forslag til svar. "
            "Gi den hele utkastet ordrett, kundens fulle navn og møtets tema.",
            **advokatnissen,
        ),
        lever_brief,
    ],
}


_STATUSFARGE = {"levert": 70, "ikke levert": 226, "delvis": 214, "motstridende": 196, "vet ikke": 141}


def skriv_side(side, farge=True):
    """Den leverte siden som tekst, til å lese før møtet. Med farge i terminalen:
    rødt for motstridende, gult for ikke levert, lilla for vet ikke, grønt for levert."""
    def f(kode, t):
        return f"\x1b[{kode}m{t}\x1b[0m" if farge else t

    def overskrift(t):
        return f("1;38;5;39", t)

    def status(s):
        s = str(s or "?")
        return f(f"1;38;5;{_STATUSFARGE.get(s, 250)}", f"[{s.upper()}]")

    linjer = [f("1;38;5;226", f"═══ Forberedelse: {side.get('kunde', '?')} ═══"), "", overskrift("Bakgrunn"), str(side.get("bakgrunn", "")), "", overskrift("Åpne punkter")]
    linjer += [f"- {p}" for p in side.get("apne_punkter") or []] or ["- (ingen)"]
    linjer += ["", overskrift("Lovet mot levert")]
    for l in side.get("lofter") or []:
        linjer.append(f"- {status(l.get('status'))} {l.get('lofte', '')} {f('90', '(' + str(l.get('kilde', 'uten kilde')) + ')')}")
        linjer.append(f"    {f('90', 'Status:')} {l.get('kilde_status', '')}")
        if l.get("ta_opp"):
            linjer.append(f"    {f('90', 'Ta opp:')} {l['ta_opp']}")
    if side.get("avklaringer"):
        linjer += ["", overskrift("Uenighet, sendt tilbake for avklaring")]
        for a in side["avklaringer"]:
            linjer.append(f"- {a.get('uenighet', '')}")
            linjer.append(f"    {f('90', 'Spurt på nytt:')} {a.get('spurt_pa_nytt', '')}: «{a.get('oppdrag', '')}»")
            linjer.append(f"    {f('90', 'Utfall:')} {a.get('utfall', '')}")
    linjer += ["", overskrift("Forslag til agenda")]
    linjer += [f"{i}. {a}" for i, a in enumerate(side.get("agenda") or [], 1)]
    linjer += ["", overskrift("Tre vanskelige spørsmål (advokatnissen)")]
    for i, s in enumerate(side.get("vanskelige_sporsmal") or [], 1):
        linjer.append(f"{i}. {f('1', s.get('sporsmal', ''))} {f('90', '(' + str(s.get('kilde', 'uten kilde')) + ')')}")
        linjer.append(f"    {f('90', 'Svar:')} {s.get('forslag_til_svar', '')}")
    return "\n".join(linjer)


eksempel_oppgave = (
    "Jeg har møte med Glitreheim Fjernvarme klokken 14 i dag. Temaet er status på kundeportalen og planen for 2027. "
    "Lag forberedelsessiden."
)
