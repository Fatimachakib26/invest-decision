"""
Tableau de bord : synthèse chiffrée d'un plan et « décisions à examiner ».

Principe : aucune alerte d'achat ou de vente fondée seulement sur une hausse, une baisse ou une
actualité. Chaque point à examiner précise les faits observés, leur importance, les conditions à
vérifier, les options possibles et leurs conséquences. Ne rien faire est toujours une option.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from core.investor.insights import risk_level
from core.investor.notify import plan_alerts

STALE_DAYS = 7


def _first_of_next_month(today: date) -> date:
    return date(today.year + (today.month == 12), today.month % 12 + 1, 1)


def snapshot(plan: dict, prices: pd.DataFrame, today: date | None = None) -> dict:
    """Chiffres clés d'un plan ENREGISTRÉ (simulation d'achat à la date du plan, sans transactions réelles)."""
    today = today or date.today()
    w = pd.Series(plan["poids"], dtype=float)
    avail = [t for t in w.index if t in prices.columns]
    missing = [t for t in w.index if t not in prices.columns]
    start = pd.Timestamp(plan.get("date_prix", plan["enregistre_le"][:10]))
    since = prices.loc[start:, avail].dropna()
    invested = float(plan["initial"]) - float(plan.get("reliquat", 0.0))
    out = {"capital_investi": invested, "liquidites": float(plan.get("reliquat", 0.0)), "valeur": None,
           "gain_net": None, "ecart_max": None, "risque": risk_level(float(plan.get("sigma", 0.0))),
           "prix_manquants": missing, "objectif": plan.get("objectif_montant"), "progression": None,
           "prochain_versement": (_first_of_next_month(today), float(plan.get("mensuel", 0.0))),
           "derniere_donnee": prices.index[-1], "age_donnees": (pd.Timestamp(today) - prices.index[-1]).days}
    if len(since) >= 2 and not missing:
        growth = since.iloc[-1] / since.iloc[0]
        value_assets = float((w[avail] * growth).sum()) * invested
        out["valeur"] = value_assets + out["liquidites"]
        out["gain_net"] = out["valeur"] - float(plan["initial"])     # net des apports
        now = w[avail] * growth / float((w[avail] * growth).sum())
        out["ecart_max"] = float((now - w[avail]).abs().max())
        if out["objectif"]:
            out["progression"] = out["valeur"] / float(out["objectif"])
    return out


def decisions_to_review(plan: dict, prices: pd.DataFrame, names: dict | None = None,
                        today: date | None = None) -> list[dict]:
    """Points à examiner, structurés : titre, faits, importance, conditions, options, conséquences."""
    names = names or {}
    out = []
    for a in plan_alerts(plan, prices, names):
        kind = a["id"].split(":")[0]
        if kind == "reequilibrage":
            out.append({"titre": "La répartition s'écarte de la cible", "importance": "moyenne",
                        "faits": a["texte"],
                        "conditions": ["Vérifier les prix et les quantités réellement détenues.",
                                       "Comparer le coût d'un rééquilibrage (frais) à l'écart."],
                        "options": ["Orienter les prochains versements vers les placements en retard (sans frais de vente).",
                                    "Rééquilibrer par achats et ventes.", "Ne rien faire pour l'instant."],
                        "consequences": "Sans action, le risque réel s'éloigne de celui choisi ; un rééquilibrage "
                                        "a un coût (frais, impôts éventuels)."})
        elif kind == "perte":
            out.append({"titre": "Perte au-delà de la limite que vous aviez fixée", "importance": "élevée",
                        "faits": a["texte"],
                        "conditions": ["Votre horizon et votre besoin d'argent ont-ils changé ?",
                                       "Votre épargne de précaution est-elle intacte ?"],
                        "options": ["Garder le plan si l'horizon est inchangé.", "Réduire le risque des prochains versements.",
                                    "Revoir le profil dans « Construire mon plan »."],
                        "consequences": "Vendre après une baisse fige la perte ; garder expose à de nouvelles "
                                        "variations. Aucune option ne garantit le résultat."})
        elif kind == "concentration":
            out.append({"titre": a["titre"], "importance": "moyenne", "faits": a["texte"],
                        "conditions": ["Cette concentration est-elle voulue ?"],
                        "options": ["Diluer avec les prochains versements.", "Remplacer par un fonds diversifié.",
                                    "Ne rien faire."],
                        "consequences": "Une forte concentration augmente l'effet d'une mauvaise nouvelle sur un seul titre."})
    comp = plan.get("compatibilite")
    if comp and comp.get("statut") != "compatible":
        out.append({"titre": f"Plan « {comp['libelle']} »", "importance": "élevée" if comp["statut"] == "incompatible" else "moyenne",
                    "faits": "; ".join(c["libelle"] + " : " + c["detail"] for c in comp["controles"]
                                       if c["etat"] != "ok")[:600],
                    "conditions": comp.get("verifications", [])[:3],
                    "options": comp.get("alternatives", [])[:3] or ["Revoir le plan."],
                    "consequences": "Investir sans lever ces points expose à un plan inadapté."})
    age = (pd.Timestamp(today or date.today()) - prices.index[-1]).days
    if age > STALE_DAYS:
        out.append({"titre": "Données anciennes", "importance": "faible",
                    "faits": f"Derniers cours du {prices.index[-1]:%d/%m/%Y} ({age} jours).",
                    "conditions": ["Connexion Internet, disponibilité de la source."],
                    "options": ["Actualiser les données.", "Ne pas décider sur ces chiffres."],
                    "consequences": "Les montants affichés peuvent être éloignés de la réalité."})
    return out


def progress_and_alerts(plan: dict, snap: dict, today=None) -> dict:
    """Indicateurs de progression vers l'objectif et alertes simples (seuils affichés)."""
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    start = pd.Timestamp(plan["enregistre_le"][:10])
    months = max(0, (today.year - start.year) * 12 + today.month - start.month)
    horizon_m = max(1, int(plan.get("horizon", 1)) * 12)
    expected_paid = float(plan["initial"]) + float(plan.get("mensuel", 0.0)) * months
    out = {"temps_ecoule": min(1.0, months / horizon_m), "mois": months, "verse_prevu": expected_paid,
           "progression": snap.get("progression"), "alertes": []}
    al = out["alertes"]
    if snap.get("ecart_max") is not None and snap["ecart_max"] > 0.05:
        al.append(("conseil", f"Répartition éloignée de la cible ({snap['ecart_max']:.0%} sur un placement, seuil 5 %)."))
    loss = plan.get("perte_acceptee")
    if snap.get("valeur") is not None and loss is not None and snap["capital_investi"] > 0:
        perf = snap["valeur"] / float(plan["initial"]) - 1
        if perf < -loss:
            al.append(("urgent", f"Baisse de {-perf:.0%} : au-delà de la perte que vous acceptiez ({loss:.0%})."))
        elif perf < -0.5 * loss:
            al.append(("conseil", f"Baisse de {-perf:.0%} : plus de la moitié de la perte acceptée ({loss:.0%})."))
    if snap.get("age_donnees", 0) > 7:
        al.append(("info", f"Données vieilles de {snap['age_donnees']} jours : actualisez les cours."))
    comp = plan.get("compatibilite") or {}
    if comp.get("statut") in ("incompatible", "a_adapter"):
        al.append(("conseil", f"Plan « {comp.get('libelle', comp['statut'])} » : revoir le profil ou la stratégie."))
    if snap.get("progression") is not None and snap.get("objectif") and out["temps_ecoule"] >= 0.5 \
            and snap["progression"] < out["temps_ecoule"] * 0.6:
        al.append(("conseil", "Objectif en retard sur le calendrier : augmenter le versement ou allonger la durée."))
    return out
