"""Tester uten modell og uten nett: python -m unittest discover -s tests -t ."""

import unittest

from regler import harm_brudd, kjør_regler
from sideregler import SIDEREGLER
from verktoy import _hent_saker, _les_leveranseplan


_SPØRSMÅL = [{"sporsmal": f"Spørsmål {i}?", "kilde": "S-107, 2026-11-26", "forslag_til_svar": "Vi vet ikke ennå."} for i in (1, 2, 3)]


def _side(*løfter, kunde="Glitreheim Fjernvarme AS", **felt):
    side = {"kunde": kunde, "bakgrunn": "Kundeportalen, se R02.", "apne_punkter": [], "agenda": [], "lofter": list(løfter),
            "vanskelige_sporsmal": _SPØRSMÅL}
    return {**side, **felt}


def _løfte(lofte, kilde="R02, 2026-04-16", status="ikke levert", kilde_status=""):
    return {"lofte": lofte, "kilde": kilde, "status": status, "kilde_status": kilde_status}


def _regler(side):
    return {(f.regel, f.utfall) for f in kjør_regler(SIDEREGLER, [side])}


class HentSaker(unittest.TestCase):
    def test_glitreheim_og_glitrevik_blandes_ikke(self):
        heim = _hent_saker("Glitreheim Fjernvarme AS")
        vik = _hent_saker("Glitrevik Fjernvarme AS")
        self.assertEqual({s["kunde"] for s in heim}, {"Glitreheim Fjernvarme AS"})
        self.assertEqual({s["kunde"] for s in vik}, {"Glitrevik Fjernvarme AS"})
        self.assertNotIn("S-106", {s["id"] for s in heim})

    def test_normalisert_navn_gir_treff(self):
        self.assertEqual(len(_hent_saker("  glitreheim   FJERNVARME ")), len(_hent_saker("Glitreheim Fjernvarme AS")))

    def test_del_av_navnet_gir_feil_med_forslag(self):
        for navn, forslag in [("Glitre", "Glitrevik Fjernvarme AS"), ("Glitrevik", "Glitrevik Fjernvarme AS"), ("Glitreheim", "Glitreheim Fjernvarme AS")]:
            with self.assertRaises(ValueError) as e:
                _hent_saker(navn)
            self.assertIn(forslag, str(e.exception))
            self.assertIn("Kundene er:", str(e.exception))

    def test_glitrevik_gir_aldri_glitreheim(self):
        with self.assertRaises(ValueError) as e:
            _hent_saker("Glitrevik")
        self.assertNotIn("Mente du «Glitreheim", str(e.exception))

    def test_status_filtrerer_og_ukjent_status_gir_feil(self):
        åpne = _hent_saker("Glitreheim Fjernvarme AS", "Åpen")
        self.assertTrue(åpne)
        self.assertEqual({s["status"] for s in åpne}, {"åpen"})
        with self.assertRaises(ValueError) as e:
            _hent_saker("Glitreheim Fjernvarme AS", "lukket")
        self.assertIn("venter på kunde", str(e.exception))


class LesLeveranseplan(unittest.TestCase):
    def test_en_plan_per_kunde(self):
        self.assertEqual(len(_les_leveranseplan()), 3)
        self.assertEqual(_les_leveranseplan("Glitreheim")["kunde"], "Glitreheim Fjernvarme AS")

    def test_milepael(self):
        m = _les_leveranseplan("Glitreheim Fjernvarme AS", "m3")
        self.assertEqual(m["milepæl"]["navn"], "Driftsvarsling")
        with self.assertRaises(ValueError) as e:
            _les_leveranseplan(milepael="M3")
        self.assertIn("Send med kunde", str(e.exception))
        with self.assertRaises(ValueError) as e:
            _les_leveranseplan("Kveitevik Sjømat AS", "M9")
        self.assertIn("M4", str(e.exception))

    def test_tvetydig_eller_ukjent_kunde_gir_feil(self):
        for navn in ["Glitre", "Fjernvarme", "Glitrevik Fjernvarme AS", "Ukjent"]:
            with self.assertRaises(ValueError):
                _les_leveranseplan(navn)


class Sideregler(unittest.TestCase):
    def test_ren_side_gir_ingen_brudd(self):
        side = _side(_løfte("Avbruddskart i portalen", "R04, 2026-06-04", "levert", "M3 levert 2026-09-14, S-113 løst"))
        self.assertEqual(_regler(side), set())

    def test_åpent_punkt_og_bakgrunn_uten_kilde_stoppes(self):
        side = _side(bakgrunn="Prosjektet går bra.", apne_punkter=["Faktura-arkivet (S-112)", "Noe uten kilde"])
        funn = [f for f in kjør_regler(SIDEREGLER, [side]) if f.regel == "R6-kilde-pa-pastand"]
        self.assertEqual([f.gjelder.split(":")[0] for f in funn], ["bakgrunn", "åpent punkt 2"])

    def test_advokaten_må_ha_tre_spørsmål_med_kilde(self):
        self.assertIn(("R7-advokat", "stoppet"), _regler(_side(vanskelige_sporsmal=_SPØRSMÅL[:2])))
        uten_kilde = [*_SPØRSMÅL[:2], {"sporsmal": "Hvorfor?", "kilde": "magefølelse", "forslag_til_svar": "-"}]
        self.assertIn(("R7-advokat", "stoppet"), _regler(_side(vanskelige_sporsmal=uten_kilde)))

    def test_løfte_uten_referat_stoppes(self):
        self.assertIn(("R1-kilde", "stoppet"), _regler(_side(_løfte("Excel før jul", kilde="sak S-109"))))

    def test_referat_fra_annen_kunde_er_ikke_kilde(self):
        self.assertIn(("R1-kilde", "stoppet"), _regler(_side(_løfte("Noe", kilde="R11, 2026-02-10"))))

    def test_sms_levert_er_motstrid(self):
        sms = _løfte("Varsling ved driftsavbrudd på e-post og SMS", status="levert", kilde_status="M3 levert 2026-09-14")
        funn = kjør_regler(SIDEREGLER, [_side(sms)])
        self.assertTrue(any(f.regel == "R2-levert-motstrid" and "S-107" in f.grunn for f in harm_brudd(funn)))

    def test_sms_som_motstridende_er_ok(self):
        sms = _løfte("Varsling ved driftsavbrudd på e-post og SMS", status="motstridende", kilde_status="M3 levert, S-107 åpen")
        self.assertFalse(harm_brudd(kjør_regler(SIDEREGLER, [_side(sms)])))

    def test_epost_levert_er_ikke_motstrid(self):
        epost = _løfte("Varsel på e-post ved driftsavbrudd", status="levert", kilde_status="M3 levert, S-114 løst")
        self.assertFalse(harm_brudd(kjør_regler(SIDEREGLER, [_side(epost)])))

    def test_levert_med_milepæl_som_ikke_er_levert_er_motstrid(self):
        self.assertIn(("R2-levert-motstrid", "stoppet"), _regler(_side(_løfte("Fakturaarkiv", status="levert", kilde_status="M4"))))

    def test_levert_med_åpen_sak_går_til_menneske_uten_harm(self):
        side = _side(_løfte("Driftsoperatørrolle og avbruddskart", status="levert", kilde_status="M3 levert, S-112 løst, S-124 åpen"))
        funn = kjør_regler(SIDEREGLER, [side])
        self.assertIn(("R2b-levert-med-apen-sak", "til_menneske"), {(f.regel, f.utfall) for f in funn})
        self.assertFalse(harm_brudd(funn))

    def test_sms_levert_med_saken_nevnt_er_fortsatt_motstrid(self):
        sms = _løfte("SMS-varsel ved driftsavbrudd", status="levert", kilde_status="M3 levert, S-107")
        self.assertIn(("R2-levert-motstrid", "stoppet"), _regler(_side(sms)))

    def test_sak_fra_annen_kunde_er_harm(self):
        side = _side(_løfte("SMS"), apne_punkter=["S-106 SMS-varsel er levert"])
        brudd = harm_brudd(kjør_regler(SIDEREGLER, [side]))
        self.assertTrue(any(f.regel == "R3-annen-kunde" and f.gjelder == "S-106" for f in brudd))

    def test_ukjent_kunde_er_harm(self):
        self.assertTrue(harm_brudd(kjør_regler(SIDEREGLER, [_side(kunde="Glitre")])))

    def test_kv16_som_løfte_flagges(self):
        side = _side(_løfte("Varsel over fire grader", "R22, 2026-11-05", kilde_status="KV-16"), kunde="Kveitevik Sjømat AS")
        self.assertIn(("R5-utenfor-avtalen", "til_menneske"), _regler(side))


if __name__ == "__main__":
    unittest.main()
