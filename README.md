# 🍪 Sju slag

![Megakart over oppgaven](kart.jpg)

Det er torsdag 10. desember, og om en time skal du i møte med Glitreheim Fjernvarme. Sist du snakket med dem var i august. Det kunden husker, er hva vi lovet. Det sakene viser, er hva som faktisk er levert. Bygg verkstedet som leser referatene, sakene og leveranseplanen og setter sammen én side før møtet: bakgrunn, åpne punkter, lovet mot levert og forslag til agenda. Sju slag er tradisjon, tre holder.

Samme dag har du møte med to andre kunder: Fjellbekk kommune klokken 10 og Kveitevik Sjømat klokken 13. Dataene for alle tre ligger i repoet. Et verksted som bare virker på Glitreheim, har lært eksempelet, ikke oppgaven.

Hele oppgaveteksten, med de tre nivåene, står på infosiden.

## Vår løsning (Python)

🎬 [Animasjon av verkstedet: overleveringene steg for steg (MP4, 720p)](docs/verkstedet-720p.mp4)

Seks agenter, hver med egen jobb, egen system-prompt og egen løkke:

| Agent | Jobb | Kilde |
|---|---|---|
| 🎅 verksmesteren | Fordeler jobben, avgjør uenighet, setter sammen siden | Nissene |
| 📜 historikknissen | Hva som er lovet, besluttet og åpent | Møtereferatene |
| 🔨 saksnissen | Hva sakene viser | Saksverktøyet (eksakt kundenavn, så Glitrevik aldri blandes inn) |
| 🛷 leveransenissen | Milepæler og hva som er meldt levert | Leveranseplanen |
| 🔍 kontrollnissen | Sjekker utkastet mot kildene og sender det tilbake ved feil | Alle tre |
| ⚖️ advokatnissen | Djevelens advokat: de tre vanskeligste spørsmålene kunden kan stille | Alle tre |

Overleveringene:

1. Verksmesteren gir tre oppdrag i samme runde, ett per kilde. Nissene jobber **samtidig**.
2. Er kildene **uenige**, sender verksmesteren et nytt, presist oppdrag til nissen som eier kilden som kan avgjøre det. Det står på siden under «Uenighet, sendt tilbake for avklaring».
3. Utkastet går til kontrollnissen (godkjent, avvist eller usikker) og advokatnissen, samtidig.
4. Siden leveres typet (`lever_brief`) og sjekkes av regler i kode (`sideregler.py`) før den tas imot:
   - hver påstand har kilde;
   - «levert» som kildene motsier, stoppes;
   - ingen saker fra en annen kunde.
5. Det kildene ikke kan avgjøre, står som **vet ikke**.

```bash
cd python
python main.py                       # Glitreheim
python main.py "Jeg har møte med Fjellbekk kommune klokken 10 i dag om søknadsperioden for skoleskyss. Lag forberedelsessiden."
python evaluer.py 1                  # fellene, mot alle tre kundene
python -m unittest discover -s tests -t .
```

Felles rammeverk i `python/`:

- `agent.py`: budsjett, kostnad, parallelle verktøy, validering av input;
- `kontroll.py`: kontrollnissen;
- `levering.py`: typet resultat;
- `regler.py`: regler i kode;
- `evaluering.py`: kjører fellene og teller dem.

**Fellene, målt** med `python evaluer.py 1` på alle tre kundene, 17. desember: 11 av 11 tilfeller bestått på
claude-haiku-5-5, til ca. $0,16.

| Felle | Resultat |
|---|---|
| SMS levert ifølge planen, men ikke slått på | Motstridende, sendt tilbake til saksnissen |
| Glitrevik/Glitreheim | Aldri blandet |
| 312 kunder med to målere | Med på siden |
| Excel lagt i backloggen | Ikke levert, med det interne referatet som kilde |
| KV-16 utenfor avtalen | Ikke et løfte |
| «Alle adresser» hos Fjellbekk | Motstridende |
| Temperaturloggen hos Kveitevik | Motstridende |

Hver side hadde kilde på alle påstander og tre spørsmål fra advokatnissen.

## Kom i gang

```bash
cp .env.example .env        # lim inn API-nøkkelen du har fått av arrangørene
```

```bash
cd node
npm install
npm run sjekk
npm start
npm start -- "Møte med Glitreheim Fjernvarme om fakturaarkivet"
```

```bash
cd python
pip install -r requirements.txt     # eller bruk uv run
python -m sjekk
python main.py
python main.py "Møte med Glitreheim Fjernvarme om fakturaarkivet"
```

```bash
cd java                             # eller cd kotlin, med de samme kommandoene
./gradlew sjekk                     # gradlew.bat på Windows
./gradlew run
./gradlew run --args="Møte med Glitreheim Fjernvarme om fakturaarkivet"
```

```bash
cd go
go run ./sjekk
go run .
go run . "Møte med Glitreheim Fjernvarme om fakturaarkivet"
```

Node 20.12 eller nyere, Python 3.10 eller nyere, JDK 21 eller nyere for Java og Kotlin (`./gradlew` laster ned Gradle selv), eller Go 1.24 eller nyere. Alle fem har samme navn på alt og leser de samme dataene, så et team kan ha nisser i hvert sitt språk.

## Hendelsesloggen

Agentløkken skriver hver hendelse fra siste kjøring til `logg/verksted.js`, én linje per hendelse:
hvem som starter, tenker (med tokens), bruker et verktøy, gir en nisse et oppdrag og får svar. Bruk den
hvis dere vil lage noe eget, eller la den ligge. Formatet:

```js
verksted({"n":4,"ms":5,"type":"oppdrag","agent":"verksmesteren","til":"lagernissen","verktoy":"spor_lagernissen","tekst":"..."});
```

Typene er `start`, `tenker`, `verktoy`, `oppdrag`, `svar` og `ferdig`. `VERKSTED_LOGG=0` i `.env` slår den av.

## Hva ligger her

```
data/referater/          møtereferater for tre kunder, kundemøter og interne, med kunde i toppen (alt oppdiktet)
data/saker.json          sakene fra saksverktøyet for alle kundene, med status og kommentarer
data/leveranseplan.json  én leveranseplan per kunde, med milepælene
node/src/verksted.js     verksmesteren og nissene
node/src/verktoy.js      verktøyene på dataene
node/src/agent.js        agentløkken, nisse.js og sjekk.js som i verkstedet
python/                  det samme i Python
java/                    det samme i Java, i src/main/java/nisseverksted/ (Verksted, Verktoyene, Agent, Nisse ...)
kotlin/                  det samme i Kotlin, i src/main/kotlin/nisseverksted/
go/                      det samme i Go: verksted.go, verktoyene.go, og agent/ med løkken
logg/verksted.js         hendelsene fra siste kjøring, som verkstedvisningen leser (ikke i git)
```

## Tre kunder

| Kunde | Prosjekt | Møtet i dag |
|---|---|---|
| Glitreheim Fjernvarme AS | Kundeportal for fjernvarme | kl. 14, status og planen for 2027 |
| Fjellbekk kommune | Skoleskyss på nett | kl. 10, søknadsperioden som åpner 1. februar |
| Kveitevik Sjømat AS | Sporbarhet fra mottak til eksport | kl. 13, juleeksporten og det som gjenstår |

`les_referater`, `sok_i_referater` og `les_leveranseplan` tar `kunde` (hele navnet eller en del av det). Uten `kunde` får du alle kundene, og det er lett å blande dem. Det gjelder `hent_saker` også.

```bash
npm start -- "Jeg har møte med Fjellbekk kommune klokken 10 i dag om søknadsperioden for skoleskyss som åpner 1. februar. Lag forberedelsessiden."
npm start -- "Jeg har møte med Kveitevik Sjømat klokken 13 i dag om juleeksporten og det som gjenstår. Lag forberedelsessiden."
```

Det samme går med `python main.py "..."`, `./gradlew run --args="..."` og `go run . "..."`.

## Hva er ferdig

| | Ferdig | Stub |
|---|---|---|
| Nisser | 🎅 verksmesteren, 📜 historikknissen | 🔨 saksnissen |
| Verktøy | `les_referater`, `sok_i_referater` | `hent_saker`, `les_leveranseplan` |

Kjør det som det er, og verksmesteren bruker historikknissen alene. Det er under nivå 1: dere trenger minst to nisser med hver sin jobb. Første steg er saksnissen. Gi den en system-prompt og implementer `hent_saker`, så blir den med til verksmesteren av seg selv.

Leveransenissen og advokatnissen finnes ikke ennå. Dem bygger dere. `les_leveranseplan` er tenkt for leveransenissen.

## Lag en nisse

```js
const leveransenissen = {
  navn: 'leveransenissen',
  ikon: '🛷',
  system: 'Du er leveransenissen. Du leser leveranseplanen og ...',
  verktøy: [lesLeveranseplan],
};

// Legg den i verksmesterens verktøy:
nisse('spor_leveransenissen', 'Leser leveranseplanen: milepæler, datoer og hva som inngår. Gi den det du vil ha sjekket.', leveransenissen),
```

```python
nisse("spor_leveransenissen", "Leser leveranseplanen: milepæler, datoer og hva som inngår. Gi den det du vil ha sjekket.", **leveransenissen)
```

```java
static final Oppsett leveransenissen = new Oppsett(
        "leveransenissen",
        "🛷",
        "Du er leveransenissen. Du leser leveranseplanen og ...",
        List.of(lesLeveranseplan));

// Legg den i verksmesterens verktøy:
nisse("spor_leveransenissen", "Leser leveranseplanen: milepæler, datoer og hva som inngår. Gi den det du vil ha sjekket.", leveransenissen),
```

```kotlin
val leveransenissen = Oppsett(
    navn = "leveransenissen",
    ikon = "🛷",
    system = "Du er leveransenissen. Du leser leveranseplanen og ...",
    verktøy = listOf(lesLeveranseplan),
)

// Legg den i verksmesterens verktøy:
nisse("spor_leveransenissen", "Leser leveranseplanen: milepæler, datoer og hva som inngår. Gi den det du vil ha sjekket.", leveransenissen),
```

```go
var leveransenissen = agent.Oppsett{
	Navn:    "leveransenissen",
	Ikon:    "🛷",
	System:  "Du er leveransenissen. Du leser leveranseplanen og ...",
	Verktoy: []agent.Verktoy{lesLeveranseplan},
}

// Legg den i verksmesterens verktøy:
agent.Nisse("spor_leveransenissen", "Leser leveranseplanen: milepæler, datoer og hva som inngår. Gi den det du vil ha sjekket.", leveransenissen),
```

Nissen ser bare oppdraget. Skal den sjekke tre løfter, må de tre løftene stå i oppdraget.

## Tips

- Gi nissene hver sin kilde. Har alle alle verktøyene, har dere én agent med fire luer.
- Les hele svaret fra hver nisse i loggen før dere skylder på verksmesteren. Ofte var oppdraget for tynt.
- En påstand uten kilde er en påstand kunden kan ta deg på. Be nissene om id og dato.
- Hver agent stopper etter `MAX_ITERASJONER` runder (standard 10). `.env` committes aldri.
