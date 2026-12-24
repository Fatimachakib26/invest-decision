"""
Synthèse d'une opportunité d'investissement : score global, niveau de risque, compatibilité
avec le profil, évaluation, points forts, points de vigilance et points à vérifier.

Méthode transparente (affichée dans l'application) :
- SCORE GLOBAL /100 : moyenne pondérée de sous-notes sur barème FIXE (pas de classement relatif),
  pondérations selon le profil, calculée sur les seuls critères disponibles (une donnée absente
  est signalée, jamais remplacée).
- COMPATIBILITÉ % : 5 contrôles notés (volatilité, pire baisse, horizon, accès, données) ;
  pourcentage = points obtenus / points possibles.
- ÉVALUATION : règle explicite combinant les deux. Jamais « acheter » ni « vendre ».
Aucune donnée n'est inventée ; le passé ne garantit pas l'avenir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from core.investor.profile import PROFILES

PPY = 252
# critère : (barème 0/100, barème 100/100, explication)
SCALES = {
    "Rendement": (0.0, 0.15, "rendement annualisé : 0/100 à 0 % ou moins, 100/100 à 15 % ou plus"),
    "Risque": (0.40, 0.05, "volatilité annuelle : 100/100 à 5 % ou moins, 0/100 à 40 % ou plus"),
    "Baisse maximale": (-0.60, -0.05, "pire baisse historique : 100/100 si moins de 5 %, 0/100 au-delà de 60 %"),
    "Régularité": (0.40, 0.75, "part des mois positifs : 0/100 à 40 % ou moins, 100/100 à 75 % ou plus"),
    "Valorisation": (40.0, 10.0, "PER (actions) : 100/100 à 10 ou moins, 0/100 à 40 ou plus ; absent → non noté"),
    "Qualité des données": (0.0, 100.0, "historique, séances manquantes, fraîcheur (0 à 100)"),
}
WEIGHTS = {
    "conservateur": {"Rendement": .10, "Risque": .30, "Baisse maximale": .30, "Régularité": .15, "Valorisation": .05, "Qualité des données": .10},
    "modere": {"Rendement": .15, "Risque": .25, "Baisse maximale": .25, "Régularité": .15, "Valorisation": .10, "Qualité des données": .10},
    "equilibre": {"Rendement": .25, "Risque": .20, "Baisse maximale": .20, "Régularité": .15, "Valorisation": .10, "Qualité des données": .10},
    "agressif": {"Rendement": .35, "Risque": .15, "Baisse maximale": .10, "Régularité": .15, "Valorisation": .15, "Qualité des données": .10},
}
# Durée de détention minimale conseillée par classe d'actifs (années)
MIN_HORIZON = {"monetaire": 0, "obligations": 3, "or": 5, "immobilier": 5, "actions": 5}
COMPAT_POINTS = {"Volatilité": 30, "Pire baisse": 30, "Horizon": 20, "Accès": 10, "Données": 10}
EXCEED = {"Volatilité": "Ses hauts et ses bas dépassent votre profil", "Pire baisse": "Il a déjà baissé plus que ce que vous acceptez",
          "Horizon": "Votre durée est courte pour ce placement"}
EVAL_RULES = ("« Intéressante à étudier » : score ≥ 70 et compatibilité ≥ 80 % · « Peu adaptée à votre profil » : "
              "compatibilité < 50 % · « Non évaluable » : moins d'un an de données · sinon « À approfondir ».")


def _p(x: float, d: int = 1) -> str:
    """Pourcentage au format français (19,2 %)."""
    return f"{x * 100:.{d}f}".replace(".", ",") + " %"


def risk_label(vol: float | None) -> str:
    if vol is None or np.isnan(vol):
        return "Inconnu"
    return "Faible" if vol < 0.06 else "Modéré" if vol < 0.12 else "Élevé" if vol < 0.25 else "Très élevé"


def _scale(x: float, zero: float, hundred: float) -> float:
    return float(np.clip(100 * (x - zero) / (hundred - zero), 0, 100))


def metrics(prices: pd.Series) -> dict:
    """Mesures historiques d'une série de cours (jamais complétée)."""
    s = prices.dropna()
    r = s.pct_change().dropna()
    n = len(r)
    if n < 20:
        return {"observations": n, "annees": n / PPY}
    monthly = s.resample("ME").last().pct_change().dropna()
    return {"observations": n, "annees": n / PPY,
            "Rendement": float((1 + r).prod() ** (PPY / n) - 1),
            "Risque": float(r.std(ddof=1) * np.sqrt(PPY)),
            "Baisse maximale": float((s / s.cummax() - 1).min()),
            "Régularité": float((monthly > 0).mean()) if len(monthly) >= 6 else np.nan,
            "Perf. 1 an": float(s.iloc[-1] / s.iloc[-min(PPY, len(s))] - 1),
            **_one_year(s), "debut": s.index[0], "fin": s.index[-1]}


def _one_year(s: pd.Series) -> dict:
    """Gains et pertes sur 1 an observés dans le passé (fenêtres glissantes de 252 séances)."""
    if len(s) < PPY + 60:
        return {}
    r1 = (s / s.shift(PPY) - 1).dropna()
    return {"1 an défavorable": float(r1.quantile(.10)), "1 an médian": float(r1.median()),
            "1 an favorable": float(r1.quantile(.90)), "1 an pire": float(r1.min()), "1 an fenetres": len(r1)}


@dataclass
class Opportunity:
    id: str
    nom: str
    score: float | None
    sous_notes: dict
    niveau_risque: str
    compatibilite: float
    controles: list = field(default_factory=list)       # (critère, points obtenus, maximum, explication)
    evaluation: str = ""
    points_forts: list = field(default_factory=list)
    vigilance: list = field(default_factory=list)
    a_verifier: list = field(default_factory=list)
    mesures: dict = field(default_factory=dict)
    manquantes: list = field(default_factory=list)
    acces: str = ""
    demo: bool = False
    etranger: bool = False


def assess(asset_id: str, nom: str, prices: pd.Series, profile: str, horizon: int | None, classe: str,
           acces: str, quality: int, pe: float | None = None, loss_accepted: float | None = None,
           asset_ccy: str | None = None, investor_ccy: str | None = None, type_: str = "",
           demo: bool = False) -> Opportunity:
    p = PROFILES[profile]
    m = metrics(prices)
    raw = {k: m.get(k, np.nan) for k in ("Rendement", "Risque", "Baisse maximale", "Régularité")}
    raw["Valorisation"] = pe if (pe is not None and pe > 0) else np.nan
    # En mode démo, les cours sont fictifs : la qualité des données n'a pas de sens et n'est pas notée.
    raw["Qualité des données"] = np.nan if demo else float(quality)
    subs = {k: (None if raw[k] is None or np.isnan(raw[k]) else round(_scale(raw[k], *SCALES[k][:2])))
            for k in SCALES}
    w = WEIGHTS[profile]
    avail = {k: v for k, v in subs.items() if v is not None}
    missing = [k for k in SCALES if subs[k] is None and not (k == "Valorisation" and type_ != "Action")
               and not (k == "Qualité des données" and demo)]
    core = [k for k in ("Rendement", "Risque", "Baisse maximale") if k in avail]
    score = (sum(avail[k] * w[k] for k in avail) / sum(w[k] for k in avail)) if len(core) == 3 else None

    # Compatibilité avec le profil
    limit_loss = loss_accepted if loss_accepted is not None else p.perte_max
    checks = []
    vol, dd = raw["Risque"], raw["Baisse maximale"]
    if not np.isnan(vol):
        pts = 30 if vol <= p.vol_max else 30 * max(0.0, 1 - (vol - p.vol_max) / p.vol_max)
        checks.append(("Volatilité", pts, 30, f"{_p(vol, 1)} pour une limite de {_p(p.vol_max, 0)} ({p.nom})"))
    else:
        checks.append(("Volatilité", 0, 30, "inconnue"))
    if not np.isnan(dd):
        pts = 30 if -dd <= limit_loss else 30 * max(0.0, 1 - (-dd - limit_loss) / max(limit_loss, 0.05))
        checks.append(("Pire baisse", pts, 30, f"{_p(-dd, 1)} pour une perte acceptée de {_p(limit_loss, 0)}"))
    else:
        checks.append(("Pire baisse", 0, 30, "inconnue"))
    need = MIN_HORIZON.get(classe, 5)
    if horizon is None:
        checks.append(("Horizon", 10, 20, f"horizon non renseigné ; {need} ans conseillés pour cette classe"))
    else:
        checks.append(("Horizon", 20 if horizon >= need else 20 * horizon / max(need, 1), 20,
                       f"{horizon} ans pour {need} ans conseillés"))
    acc_pts = {"disponible": 10, "hypothese": 10, "a_verifier": 5, "simulation": 5}.get(acces, 0)
    checks.append(("Accès", acc_pts, 10, {"disponible": "disponible", "hypothese": "hypothèse de calcul",
                                          "a_verifier": "à vérifier auprès de votre banque",
                                          "simulation": "à confirmer avec votre banque"}.get(acces, "indisponible")))
    yrs = m.get("annees", 0)
    checks.append(("Données", 10 if yrs >= 3 else 10 * yrs / 3, 10, f"{yrs:.1f} ans d'historique"))
    compat = 100 * sum(c[1] for c in checks) / sum(c[2] for c in checks)

    if yrs < 1 or score is None:
        evaluation = "Non évaluable"
    elif compat < 50:
        evaluation = "Peu adaptée à votre profil"
    elif score >= 70 and compat >= 80:
        evaluation = "Intéressante à étudier"
    else:
        evaluation = "À approfondir"

    strong, watch = [], []
    txt_good = {"Rendement": "Bon rendement dans le passé", "Risque": "Son prix varie peu",
                "Baisse maximale": "Il a peu baissé dans le passé", "Régularité": "Il gagne presque tous les mois",
                "Valorisation": "Prix raisonnable par rapport aux bénéfices (PER bas)", "Qualité des données": "Cours complets et récents"}
    txt_bad = {"Rendement": "Faible rendement dans le passé", "Risque": "Son prix monte et descend beaucoup (volatilité élevée)",
               "Baisse maximale": "Il a déjà fortement baissé", "Régularité": "Il perd de l'argent un mois sur deux, ou presque",
               "Valorisation": "Prix élevé par rapport aux bénéfices (PER haut)", "Qualité des données": "Cours incomplets ou anciens"}
    for k, v in avail.items():
        if v >= 70:
            strong.append(txt_good[k])
        elif v <= 40:
            watch.append(txt_bad[k])
    for name, pts, mx, why in checks:
        if pts < mx * 0.5 and name in ("Volatilité", "Pire baisse", "Horizon"):
            watch.append(f"{EXCEED[name]} : {why}")
    watch.append("Son rendement futur est inconnu : le passé ne garantit pas l'avenir")

    verify = []
    if demo:
        verify.append("Données FICTIVES : refaites le calcul avec les cours réels")
    if acces not in ("disponible", "hypothese"):
        verify.append("Votre banque permet-elle de l'acheter ?")
    if asset_ccy and investor_ccy and asset_ccy != investor_ccy:
        verify.append(f"Le change ({asset_ccy} → {investor_ccy}) peut augmenter ou réduire votre rendement")
    verify.append("Les frais de votre banque : ils réduisent votre rendement")
    if type_ == "Action" and subs["Valorisation"] is None:
        verify.append("Les derniers résultats publiés par l'entreprise")
    if acces == "hypothese":
        verify.append("Ce taux est une hypothèse : choisissez un vrai produit (par exemple un OPCVM monétaire) et vérifiez son rendement")

    return Opportunity(asset_id, nom, None if score is None else round(score), subs, risk_label(vol), round(compat),
                       checks, evaluation, strong, watch, verify, m, missing, acces, demo,
                       bool(asset_ccy and investor_ccy and asset_ccy != investor_ccy) or acces == "simulation")


def profile_summary(profile: str, detail: str, horizon: int | None, initial: float, monthly: float,
                    loss_accepted: float | None, capacity_limit: str | None, money_fmt) -> list[str]:
    """Synthèse personnalisée du profil, en phrases simples."""
    p = PROFILES[profile]
    out = [f"Votre profil est **{p.nom}**" + (f" ({detail})" if detail else "") + f". Votre objectif : {p.objectif}"]
    if horizon:
        out.append(f"Votre horizon de **{horizon} ans** " + ("respecte" if horizon >= p.horizon_conseille else
                   "est plus court que") + f" la durée conseillée pour ce profil ({p.horizon_conseille} ans minimum).")
    if loss_accepted is not None:
        out.append(f"Vous acceptez une baisse temporaire d'environ **{_p(loss_accepted, 0)}**, soit "
                   f"{money_fmt(initial * loss_accepted)} sur {money_fmt(initial)} investis.")
    if monthly:
        out.append(f"Avec **{money_fmt(monthly)} par mois**, vous lissez vos prix d'achat dans le temps.")
    if capacity_limit:
        out.append(f"Votre situation financière limite le risque au profil **{PROFILES[capacity_limit].nom}** : "
                   "c'est le plus prudent qui est retenu.")
    out.append(f"Rendement visé : **{p.rendement_indicatif}**, avec des baisses possibles jusqu'à environ "
               f"{_p(p.perte_max, 0)} pour un portefeuille diversifié de ce profil.")
    return [s for s in out if s]


def assess_records(records, prices: pd.DataFrame, profile: str, horizon: int | None, loss_accepted: float | None,
                   investor_ccy: str, quality_fn, demo: bool = False) -> list[Opportunity]:
    """Synthèse de chaque fiche (AssetRecord) disposant d'une série de cours."""
    out = []
    for r in records:
        if r.id not in prices.columns or prices[r.id].dropna().empty:
            continue
        s = prices[r.id]
        out.append(assess(r.id, r.nom, s, profile, horizon, r.classe, r.acces, quality_fn(s)["score"],
                          None, loss_accepted, r.devise, investor_ccy, r.type, demo))
    return out


def overview(opps: list[Opportunity]) -> pd.DataFrame:
    return pd.DataFrame([{"Code": o.id, "Placement": o.nom, "Score /100": o.score, "Risque": o.niveau_risque,
                          "Compatibilité %": o.compatibilite, "Évaluation": o.evaluation,
                          "Rendement annualisé": o.mesures.get("Rendement"), "Volatilité": o.mesures.get("Risque"),
                          "Pire baisse": o.mesures.get("Baisse maximale"), "Mois positifs": o.mesures.get("Régularité"),
                          "Perf. 1 an": o.mesures.get("Perf. 1 an")} for o in opps])


def decision_points(compat: dict, plan: dict) -> dict:
    """Fiche de décision synthétique : points forts, risques, points à vérifier (issus des contrôles)."""
    ok = [c for c in compat.get("controles", []) if c["etat"] == "ok"]
    bad = [c for c in compat.get("controles", []) if c["etat"] == "echec"]
    unk = [c for c in compat.get("controles", []) if c["etat"] == "inconnu"]
    forts = [f"{c['libelle']} : {c['detail']}" for c in sorted(ok, key=lambda c: not c["essentielle"])][:5]
    risques = [f"{c['libelle']} : {c['detail']}" for c in bad] + list(plan.get("risques", []))[:3]
    verifier = [f"{c['libelle']} : {c['detail']}" for c in unk] + list(compat.get("verifications", []))
    return {"forts": forts, "risques": risques[:6], "verifier": verifier[:6]}


def loss_gap(potential: float | None, accepted: float | None) -> dict:
    """Compare une perte possible (positive, ex. 0.20) à la perte acceptée par l'utilisateur."""
    if potential is None or accepted is None or np.isnan(potential):
        return {"etat": "inconnu", "depasse": None, "texte": "Perte acceptée non renseignée : faites le questionnaire."}
    if potential > accepted + 1e-9:
        return {"etat": "depasse", "depasse": True,
                "texte": f"Perte possible {_p(potential, 0)} > perte que vous acceptez {_p(accepted, 0)} "
                         f"(dépassement de {_p(potential - accepted, 0)})"}
    return {"etat": "ok", "depasse": False,
            "texte": f"Perte possible {_p(potential, 0)} ≤ perte que vous acceptez {_p(accepted, 0)}"}


def four_answers(o: Opportunity, accepted: float | None, amount: float | None, money_fmt) -> list[dict]:
    """Les 4 questions de l'investisseur : profil, rendement, risque, à vérifier."""
    m = o.mesures
    out = []
    verdict = "Oui" if o.compatibilite >= 80 else "En partie" if o.compatibilite >= 50 else "Non"
    worst = min(o.controles[:3], key=lambda c: c[1] / c[2]) if o.controles else None
    reason = {"Volatilité": "Ses hauts et ses bas dépassent ce que prévoit votre profil",
              "Pire baisse": "Il a déjà baissé plus que ce que vous acceptez",
              "Horizon": "Votre durée est courte pour ce type de placement"}.get(worst[0], worst[0]) if worst else ""
    out.append({"question": "Convient-il à mon profil ?", "reponse": verdict,
                "etat": {"Oui": "ok", "En partie": "attention", "Non": "alerte"}[verdict],
                "detail": "Ses variations, sa pire baisse et votre durée vont ensemble." if verdict == "Oui" or worst is None
                else f"{reason}."})
    if "1 an médian" in m:
        amt = (f" Sur {money_fmt(amount)} : entre {money_fmt(amount * m['1 an défavorable'])} et "
               f"{money_fmt(amount * m['1 an favorable'])} de résultat.") if amount else ""
        out.append({"question": "Quel rendement sur un an ?", "reponse": f"{_p(m['1 an médian'], 0)} une année habituelle",
                    "etat": "info", "detail": f"Dans le passé, 8 fois sur 10 : entre {_p(m['1 an défavorable'], 0)} et "
                                              f"{_p(m['1 an favorable'], 0)}.{amt} Ce n'est pas une promesse."})
    else:
        out.append({"question": "Quel rendement sur un an ?", "reponse": "On ne sait pas encore", "etat": "inconnu",
                    "detail": "Moins de 15 mois de cours : trop peu pour l'estimer sans inventer."})
    dd = -m["Baisse maximale"] if "Baisse maximale" in m else None
    gap = loss_gap(dd, accepted)
    amt = f" Sur {money_fmt(amount)}, cela ferait {money_fmt(amount * dd)} de perte." if (amount and dd is not None) else ""
    out.append({"question": "Quel risque de perte ?",
                "reponse": "On ne sait pas encore" if dd is None else f"−{_p(dd, 0)} au pire moment",
                "etat": {"depasse": "alerte", "ok": "ok", "inconnu": "attention"}[gap["etat"]],
                "detail": {"depasse": f"C'est plus que les {_p(accepted or 0, 0)} de baisse que vous acceptez.",
                           "ok": f"C'est moins que les {_p(accepted or 0, 0)} de baisse que vous acceptez.",
                           "inconnu": "Faites votre plan pour comparer avec la baisse que vous acceptez."}[gap["etat"]]
                + amt + " L'avenir peut faire pire."})
    n = len(o.a_verifier)
    out.append({"question": "Que vérifier avant d'investir ?", "reponse": f"{n} point{'s' if n > 1 else ''}" if n else "Rien de plus",
                "etat": "attention" if n else "ok", "detail": " · ".join(o.a_verifier[:3])})
    return out


def market_note(code: str, ccy: str, residence: str = "MA") -> str:
    """Explique la différence entre marché, devise d'affichage et accès aux placements étrangers."""
    where = "au Maroc" if residence == "MA" else "hors du Maroc"
    if code == "MA":
        return (f"**Marché Maroc** : placements proposés à un investisseur résidant {where}. **Devise {ccy}** : "
                "seulement la devise d'affichage des montants (les cours étrangers sont convertis). Les fonds cotés à "
                "l'étranger (ETF en USD) ne s'achètent pas librement depuis le Maroc (Office des Changes) : ils sont "
                "marqués « à confirmer avec votre banque » et leurs résultats restent des **simulations**.")
    return (f"**Marché international** : ETF et actions cotés hors du Maroc. **Devise {ccy}** : devise d'affichage. "
            + ("Résident au Maroc : l'achat dépend des règles de l'Office des Changes, à vérifier avec votre banque."
               if residence == "MA" else "Vérifiez l'accès auprès de votre courtier."))
