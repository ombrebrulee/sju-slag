"""Agentløkken, felles versjon. Spør modellen, kjør verktøyene den ber om,
send resultatene tilbake, gjenta til den er ferdig.

A drop-in replacement for agent.py in the hackathon repos. The original file is identical in all
of them. Everything that worked before works the same way; the additions are:

- Budget for the whole run: MAX_KALL and MAX_KOSTNAD_USD (budsjett.py). The run stops cleanly
  with stoppet="budsjett", even if the limit is reached deep inside an elf.
- Estimated cost in USD, per model (kostnad.py), printed after each run.
- Tool input is checked against the tool's input_schema before the tool runs (validering.py). The
  model gets a clear error back and can correct itself.
- A model per agent: put "modell": "claude-haiku-5-5" in an agent's setup.
- Approval: tools marked "krever_godkjenning": True ask a person first (godkjenning.py).
- Retries and a timeout on API calls (MAX_FORSOK, TIMEOUT_SEK).
- A run ID, and old event logs are kept in logg/arkiv/ (hendelser.py).
- forbruk (token use) is reset per run, so it holds the numbers for the last run.
- Parallel tools: when the model asks for several tools in one round (e.g. three elves), they
  run at the same time, and the agent waits for the slowest. PARALLELL=0 runs them one at a
  time. Tools that need approval always run one at a time.
"""

import inspect
import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from pathlib import Path

import anthropic

from budsjett import BudsjettOverskredet, sjekk_budsjett
from godkjenning import godkjenn
from hendelser import hendelse, kutt, ny_hendelsesfil
from kostnad import kostnad_usd
from validering import valider_inndata


def _les_env(fil: Path) -> None:
    """Leser .env uten ekstra pakker. Det som alt står i miljøet, vinner."""
    if not fil.exists():
        return
    for linje in fil.read_text(encoding="utf-8").splitlines():
        linje = linje.strip()
        if not linje or linje.startswith("#") or "=" not in linje:
            continue
        nøkkel, verdi = linje.split("=", 1)
        os.environ.setdefault(nøkkel.strip(), verdi.strip().strip("\"'"))


# .env ligger i roten av repoet, felles for alle språkene.
_les_env(Path(__file__).resolve().parent.parent / ".env")

MODELL = os.environ.get("MODELL", "claude-sonnet-5-5")

# Stopper en agent som går i ring. Gjelder per agent. Budsjettet (budsjett.py) gjelder hele kjøringen.
MAX_ITERASJONER = int(os.environ.get("MAX_ITERASJONER", "10"))

# Verksmesteren er nivå 0, nissene nivå 1, nissenes nisser nivå 2.
MAX_DYBDE = 2

_dybde: ContextVar[int] = ContextVar("dybde", default=-1)
_forelder: ContextVar[str | None] = ContextVar("forelder", default=None)

# Token use for the last run, all agents together. Reset when the head elf starts, so an
# evaluation can read it after each run. "per_modell" is used for the cost estimate.
forbruk = {"kall": 0, "inn": 0, "ut": 0, "per_modell": {}}
kjøring = {"id": None}

_klient = None
_lås = threading.Lock()  # forbruk and printing, now that elves can run at the same time


def hent_klient() -> anthropic.Anthropic:
    global _klient
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("Mangler ANTHROPIC_API_KEY. Kopier .env.example til .env i roten av repoet og lim inn nøkkelen.")
    if _klient is None:
        _klient = anthropic.Anthropic(
            max_retries=int(os.environ.get("MAX_FORSOK", "3")),
            timeout=float(os.environ.get("TIMEOUT_SEK", "120")),
        )
    return _klient


@dataclass
class Svar:
    tekst: str
    stoppet: str | None  # None, "refusal", "max_tokens", "max_iterasjoner" eller "budsjett"
    runder: int


def _ny_kjøring() -> None:
    forbruk.update({"kall": 0, "inn": 0, "ut": 0, "per_modell": {}})
    kjøring["id"] = uuid.uuid4().hex[:8]
    ny_hendelsesfil()


def _forbruk_tekst() -> str:
    kost = kostnad_usd(forbruk)
    kost_tekst = f", ca. ${kost:.3f}" if kost is not None else ""
    return f"{forbruk['kall']} kall til modellen, {_tall(forbruk['inn'])} tokens inn, {_tall(forbruk['ut'])} ut{kost_tekst} (kjøring {kjøring['id']})"


def _forbruk_hendelse() -> dict:
    return {"kall": forbruk["kall"], "inn": forbruk["inn"], "ut": forbruk["ut"], "usd": kostnad_usd(forbruk), "kjoring": kjøring["id"]}


def kjør_agent(*, system, oppgave, verktøy=(), navn="agent", ikon="🤖", modell=None) -> Svar:
    nivå = _dybde.get() + 1
    forelder = _forelder.get()
    modell = modell or MODELL
    if nivå == 0:
        _ny_kjøring()
    try:
        if nivå > MAX_DYBDE:
            raise RuntimeError(f"{navn} er for dypt nede (nivå {nivå}, maks {MAX_DYBDE}). La verksmesteren fordele jobben i stedet.")
        hendelse("start", agent=navn, ikon=ikon, niva=nivå, forelder=forelder, tekst=kutt(oppgave, 300), modell=modell)
        svar = _løkke(system, oppgave, verktøy, navn, ikon, nivå, modell)
        if nivå == 0:
            print(_grå(f"\n🎄 {_forbruk_tekst()}"), flush=True)
            hendelse("ferdig", agent=navn, tekst=kutt(svar.tekst, 600), stoppet=svar.stoppet, **_forbruk_hendelse())
        else:
            hendelse("svar", agent=navn, til=forelder, tekst=kutt(svar.tekst, 300), stoppet=svar.stoppet)
        return svar
    except BudsjettOverskredet as e:
        # Stops the whole run. Only the head elf turns it into an answer; elves pass it upward.
        if nivå == 0:
            print(_oransje(f"\n✖ Stoppet: {e}"), flush=True)
            print(_grå(f"🎄 {_forbruk_tekst()}"), flush=True)
            hendelse("ferdig", agent=navn, tekst=kutt(e, 600), stoppet="budsjett", **_forbruk_hendelse())
            return Svar(f"Kjøringen ble stoppet: {e}", "budsjett", 0)
        hendelse("svar", agent=navn, til=forelder, tekst=kutt(e, 300), stoppet="budsjett")
        raise
    except Exception as e:
        if nivå == 0:
            hendelse("ferdig", agent=navn, tekst=kutt(e, 600), stoppet="feil", **_forbruk_hendelse())
        else:
            hendelse("svar", agent=navn, til=forelder, tekst=kutt(e, 300), stoppet="feil")
        raise


def _tell(modell, bruk) -> int:
    cache_skriv = getattr(bruk, "cache_creation_input_tokens", None) or 0
    cache_les = getattr(bruk, "cache_read_input_tokens", None) or 0
    inn = bruk.input_tokens + cache_skriv + cache_les
    with _lås:
        forbruk["kall"] += 1
        forbruk["inn"] += inn
        forbruk["ut"] += bruk.output_tokens
        m = forbruk["per_modell"].setdefault(modell, {"inn": 0, "cache_skriv": 0, "cache_les": 0, "ut": 0})
        m["inn"] += bruk.input_tokens
        m["cache_skriv"] += cache_skriv
        m["cache_les"] += cache_les
        m["ut"] += bruk.output_tokens
    return inn


def _løkke(system, oppgave, verktøy, navn, ikon, nivå, modell) -> Svar:
    logg = _lag_logg(navn, ikon, nivå)

    # Bare verktøy med en kjør-funksjon sendes til modellen.
    aktive = [v for v in verktøy if v["kjør"]]
    etter_navn = {v["definisjon"]["name"]: v for v in aktive}

    if nivå > 0:
        logg(f"📨 {_kort(oppgave, 500)}", _grå)
    messages = [{"role": "user", "content": oppgave}]
    siste_tekst = ""

    for runde in range(1, MAX_ITERASJONER + 1):
        sjekk_budsjett(forbruk)
        svar = hent_klient().messages.create(
            model=modell,
            max_tokens=16000,
            output_config={"effort": "medium"},
            system=system,
            tools=[v["definisjon"] for v in aktive],
            messages=messages,
        )

        messages.append({"role": "assistant", "content": svar.content})
        inn = _tell(modell, svar.usage)
        hendelse("tenker", agent=navn, runde=runde, inn=inn, ut=svar.usage.output_tokens)

        tekst = "\n".join(b.text for b in svar.content if b.type == "text").strip()
        if tekst:
            siste_tekst = tekst
            ferdig = svar.stop_reason != "tool_use"
            if ferdig and nivå == 0:
                logg(tekst)
            else:
                logg(_kort(tekst, 600) if ferdig else tekst, _grå)

        if svar.stop_reason == "end_turn":
            return Svar(siste_tekst, None, runde)
        if svar.stop_reason == "refusal":
            detaljer = getattr(svar, "stop_details", None)
            logg(f"✖ Modellen avslo ({getattr(detaljer, 'category', None) or 'ukjent grunn'}).", _oransje)
            return Svar(siste_tekst, "refusal", runde)
        if svar.stop_reason == "max_tokens":
            logg("✖ Svaret ble kuttet (max_tokens).", _oransje)
            return Svar(siste_tekst, "max_tokens", runde)

        # Modellen kan be om flere verktøy samtidig. De kjøres samtidig (eller ett og ett med
        # PARALLELL=0), og alle resultatene må tilbake i én og samme melding, i samme rekkefølge.
        kall_liste = [b for b in svar.content if b.type == "tool_use"]
        for kall in kall_liste:
            logg(_oransje(f"→ {kall.name}") + _grå(f" {_kort(json.dumps(kall.input, ensure_ascii=False), 200)}"))

        def kjør_ett(kall):
            token = _dybde.set(nivå)
            forelder_token = _forelder.set(navn)
            try:
                return _kjør_verktøy(etter_navn, kall, logg, navn)
            finally:
                _forelder.reset(forelder_token)
                _dybde.reset(token)

        samtidig = (
            len(kall_liste) > 1
            and os.environ.get("PARALLELL", "1").strip() != "0"
            and not any(etter_navn.get(k.name, {}).get("krever_godkjenning") for k in kall_liste)
        )
        if samtidig:
            with ThreadPoolExecutor(max_workers=len(kall_liste)) as pool:
                # Each thread gets its own copy of the context (level, parent).
                framtid = [pool.submit(copy_context().run, kjør_ett, k) for k in kall_liste]
                resultater = [f.result() for f in framtid]  # waits for the slowest; re-raises budget stops
        else:
            resultater = [kjør_ett(k) for k in kall_liste]
        messages.append({"role": "user", "content": resultater})

    logg(f"✖ Stoppet etter {MAX_ITERASJONER} runder (MAX_ITERASJONER).", _oransje)
    return Svar(siste_tekst, "max_iterasjoner", MAX_ITERASJONER)


def _kjør_verktøy(etter_navn, kall, logg, agent):
    """agent er den som kaller verktøyet. Er verktøyet en nisse, blir det et oppdrag
    i hendelsesfilen. Nissen skriver selv når den starter og svarer."""
    v = etter_navn.get(kall.name)

    def verktøy_hendelse(feil):
        inndata = json.dumps(kall.input, ensure_ascii=False, separators=(",", ":"))
        hendelse("verktoy", agent=agent, verktoy=kall.name, input=kutt(inndata, 200), feil=feil)

    if v is None:
        verktøy_hendelse(True)
        return _feil(kall, f"Ukjent verktøy «{kall.name}». Gyldige: {', '.join(etter_navn)}", logg)
    nisse = v.get("nisse")
    feil = valider_inndata(v["definisjon"].get("input_schema", {}), kall.input)
    if feil:
        verktøy_hendelse(True)
        return _feil(kall, "Ugyldig input: " + "; ".join(feil), logg)
    if v.get("krever_godkjenning") and not godkjenn(kall.name, kall.input):
        verktøy_hendelse(True)
        return _feil(kall, f"Et menneske avslo {kall.name}. Ikke prøv det samme igjen; velg noe annet eller si hva som trengs.", logg)
    if nisse:
        oppdrag = kall.input.get("oppdrag") if isinstance(kall.input, dict) else None
        hendelse("oppdrag", agent=agent, til=nisse, verktoy=kall.name, tekst=kutt(oppdrag if isinstance(oppdrag, str) else "", 300))
    try:
        resultat = _kall(v["kjør"], kall.input)
        tekst = resultat if isinstance(resultat, str) else json.dumps(resultat, ensure_ascii=False, indent=2)
        if not nisse:
            verktøy_hendelse(False)
        logg(f"  ✓ {kall.name}: {len(tekst)} tegn tilbake", _grønn)
        return {"type": "tool_result", "tool_use_id": kall.id, "content": tekst}
    except BudsjettOverskredet:
        raise  # Must stop the whole run, not become a tool error the caller works around.
    except Exception as e:  # Modellen får feilen tilbake og kan prøve på nytt.
        if not nisse:
            verktøy_hendelse(True)
        return _feil(kall, str(e), logg)


def _kall(funksjon, inndata):
    """Kaller verktøyet med input fra modellen. Argumenter funksjonen ikke kjenner, ignoreres."""
    parametre = inspect.signature(funksjon).parameters
    if not any(p.kind is p.VAR_KEYWORD for p in parametre.values()):
        inndata = {k: v for k, v in inndata.items() if k in parametre}
    return funksjon(**inndata)


def _feil(kall, melding, logg):
    logg(f"  ✖ {kall.name}: {melding}", _oransje)
    return {"type": "tool_result", "tool_use_id": kall.id, "content": melding, "is_error": True}


# ── Logg ──
# Hver agent får sin farge og sitt innrykk, så overleveringene synes.

# Eight clearly different colours: no two greens or two oranges, so the agents can be told apart in a video.
_FARGER = [208, 39, 141, 70, 226, 45, 170, 203]
_farge_for: dict[str, int] = {}


def _farge(navn):
    """Same colour every time for the same name, and no two agents share a colour while there
    are free ones left: start at the name's own colour and take the next free one."""
    with _lås:
        if navn not in _farge_for:
            start = sum(ord(t) for t in navn) % len(_FARGER)
            brukt = set(_farge_for.values())
            ledige = [_FARGER[(start + i) % len(_FARGER)] for i in range(len(_FARGER))]
            _farge_for[navn] = next((f for f in ledige if f not in brukt), _FARGER[start])
        return _farge_for[navn]


def _grå(t):
    return f"\x1b[90m{t}\x1b[0m"


def _oransje(t):
    return f"\x1b[38;5;208m{t}\x1b[0m"


def _grønn(t):
    return f"\x1b[32m{t}\x1b[0m"


def _lag_logg(navn, ikon, nivå):
    farge = _farge(navn)
    merke = f"{'  ' * nivå}\x1b[38;5;{farge}m{ikon} {navn}\x1b[0m"

    def logg(tekst, stil=lambda t: t):
        with _lås:
            for linje in tekst.split("\n"):
                print(f"{merke} {stil(linje)}", flush=True)

    return logg


def _tall(n):
    return f"{n:,}".replace(",", " ")


def _kort(tekst, maks):
    t = str(tekst or "")
    return f"{t[:maks]} … ({len(t)} tegn)" if len(t) > maks else t
