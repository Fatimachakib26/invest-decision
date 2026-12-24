"""Synthèse d'opportunité, fiche de décision synthétique, progression et alertes."""
import numpy as np
import pandas as pd

from core.investor import opportunity as O
from core.investor.review import progress_and_alerts


def _series(mu=0.0003, sig=0.01, start="2018-01-01", seed=0):
    idx = pd.bdate_range(start, "2026-12-01")
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(mu, sig, len(idx)))), idx)


def test_score_and_compatibility_are_bounded_and_explained():
    o = O.assess("A", "A", _series(), "modere", 10, "actions", "a_verifier", 90, pe=15, type_="Action",
                 asset_ccy="USD", investor_ccy="MAD")
    assert 0 <= o.score <= 100 and 0 <= o.compatibilite <= 100
    assert sum(mx for _, _, mx, _ in o.controles) == 100
    assert any("change" in v for v in o.a_verifier)
    assert o.vigilance[-1].startswith("Son rendement futur est inconnu")          # toujours rappelée
    assert o.evaluation in ("Intéressante à étudier", "À approfondir", "Peu adaptée à votre profil", "Non évaluable")


def test_missing_per_is_not_invented():
    o = O.assess("A", "A", _series(), "modere", 10, "actions", "disponible", 90, pe=None, type_="Action")
    assert o.sous_notes["Valorisation"] is None
    assert "Valorisation" in o.manquantes
    assert any("résultats publiés" in v for v in o.a_verifier)


def test_short_history_is_not_evaluable():
    o = O.assess("A", "A", _series(start="2026-06-01"), "agressif", 10, "actions", "disponible", 50)
    assert o.evaluation == "Non évaluable"


def test_low_risk_asset_more_compatible_for_prudent_profile():
    calm = O.assess("C", "C", _series(0.0001, 0.002), "conservateur", 5, "obligations", "disponible", 90)
    wild = O.assess("W", "W", _series(0.0005, 0.03), "conservateur", 5, "actions", "disponible", 90)
    assert calm.compatibilite > wild.compatibilite
    assert calm.niveau_risque == "Faible" and wild.niveau_risque in ("Élevé", "Très élevé")


def test_decision_points_come_from_checks():
    comp = {"controles": [{"libelle": "Risque", "detail": "ok", "etat": "ok", "essentielle": True},
                          {"libelle": "Horizon", "detail": "trop court", "etat": "echec", "essentielle": True},
                          {"libelle": "Données", "detail": "inconnues", "etat": "inconnu", "essentielle": False}],
            "verifications": ["Frais réels"]}
    pts = O.decision_points(comp, {"risques": ["Baisse possible"]})
    assert pts["forts"] == ["Risque : ok"]
    assert "Horizon : trop court" in pts["risques"] and "Baisse possible" in pts["risques"]
    assert "Données : inconnues" in pts["verifier"] and "Frais réels" in pts["verifier"]


def test_progress_and_alerts_thresholds():
    plan = {"enregistre_le": "2026-01-15", "horizon": 2, "initial": 10000.0, "mensuel": 100.0, "perte_acceptee": 0.10,
            "compatibilite": {"statut": "incompatible", "libelle": "Incompatible"}}
    snap = {"ecart_max": 0.08, "valeur": 8500.0, "capital_investi": 10000.0, "age_donnees": 10,
            "progression": 0.3, "objectif": 30000.0}
    pa = progress_and_alerts(plan, snap, today="2026-12-15")
    assert pa["mois"] == 11 and abs(pa["verse_prevu"] - 11100.0) < 1e-9
    kinds = " ".join(t for _, t in pa["alertes"])
    assert "Répartition" in kinds and "au-delà de la perte" in kinds and "Données" in kinds and "Incompatible" in kinds


def test_loss_gap_flags_excess():
    assert O.loss_gap(0.20, 0.15)["depasse"] is True
    assert "20 %" in O.loss_gap(0.20, 0.15)["texte"] and "15 %" in O.loss_gap(0.20, 0.15)["texte"]
    assert O.loss_gap(0.12, 0.15)["depasse"] is False
    assert O.loss_gap(0.12, None)["depasse"] is None


def test_demo_profile_never_exceeds_accepted_loss_when_possible():
    from components.example import ACCEPTED, _profile
    from core.investor.profile import PROFILES
    for loss, acc in ACCEPTED.items():
        p = PROFILES[_profile(loss, 10)]
        if acc >= PROFILES["conservateur"].perte_max:
            assert p.perte_max <= acc, (loss, p.cle)
    assert [_profile("20 %", y) for y in (3, 5, 20)] == ["modere", "equilibre", "equilibre"]     # même règle que « Mon plan »
    assert [_profile("35 %", y) for y in (5, 8)] == ["equilibre", "agressif"]


def test_demo_data_quality_is_not_scored():
    o = O.assess("A", "A", _series(), "modere", 10, "actions", "disponible", 100, demo=True)
    assert o.sous_notes["Qualité des données"] is None
    assert not any("fiables" in t for t in o.points_forts)
    assert any("FICTIVES" in v for v in o.a_verifier)


def test_four_answers_cover_profile_gains_losses_checks():
    o = O.assess("A", "A", _series(0.0004, 0.015), "modere", 10, "actions", "simulation", 90,
                 asset_ccy="USD", investor_ccy="MAD")
    a = O.four_answers(o, 0.05, 10000.0, lambda v: f"{v:.0f}")
    assert [x["question"].split(" ")[1] for x in a] == ["à", "rendement", "risque", "vérifier"]
    assert a[2]["etat"] == "alerte"                    # pire baisse > 5 % acceptés
    assert "8 fois sur 10" in a[1]["detail"]
    assert o.etranger


def test_presentation_cases_give_expected_profiles_within_bounds():
    from core.investor.cases import CASES, profile_of
    from core.investor.profile import PROFILES
    for key, c in CASES.items():
        r = profile_of(key)
        assert r.profil == key and not r.plafonds
        assert abs(sum(c["weights"].values()) - 1) < 1e-9
        for cl, w in c["weights"].items():
            lo, hi = PROFILES[key].bornes[cl]
            assert lo - 1e-9 <= w <= hi + 1e-9, (key, cl)
