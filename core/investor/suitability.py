"""
Moteur de compatibilité des décisions (indépendant de l'interface).

Entrée : ce que l'on sait de l'investisseur et du plan (toute information absente = INCONNUE).
Sortie : un résultat structuré et explicable :
  statut ∈ {compatible, a_adapter, incompatible, non_verifiable}
  + contraintes respectées / non respectées, données manquantes, risques principaux,
    alternatives à comparer, vérifications à faire, hypothèses et preuves utilisées.

Règles de statut (dans cet ordre) :
  1. une contrainte ESSENTIELLE non respectée            → incompatible ;
  2. une information ESSENTIELLE inconnue                → non_verifiable ;
  3. une contrainte secondaire non respectée             → a_adapter ;
  4. sinon                                               → compatible.
Une réponse au questionnaire ou une case cochée ne peut JAMAIS lever une incompatibilité :
le moteur ne lit pas les confirmations de l'utilisateur.
Un plan peut toujours être enregistré, mais avec son statut exact.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

COMPATIBLE, A_ADAPTER, INCOMPATIBLE, NON_VERIFIABLE = "compatible", "a_adapter", "incompatible", "non_verifiable"
LABELS = {COMPATIBLE: "Compatible", A_ADAPTER: "À adapter", INCOMPATIBLE: "Incompatible",
          NON_VERIFIABLE: "À confirmer"}
ICONS = {COMPATIBLE: "✓", A_ADAPTER: "△", INCOMPATIBLE: "✕", NON_VERIFIABLE: "?"}

# Seuils documentés (repères prudents, modifiables)
SINGLE_LIMIT = 0.10        # une action individuelle
SECTOR_LIMIT = 0.20        # un secteur (actions individuelles)
ENTRY_FEE_LIMIT = 0.03     # frais d'entrée effectifs
ANNUAL_FEE_LIMIT = 0.02    # frais annuels
STALE_DAYS = 7             # cours plus anciens : à actualiser
DD_TOLERANCE = 1.5         # baisse historique > 1,5 × perte acceptée : essentielle
ZERO_SHARE_LIMIT = 0.20    # part de l'allocation cible non achetable (0 part)
VOL_TOL = 1e-6


@dataclass
class Check:
    code: str
    libelle: str
    etat: str                 # "ok" | "echec" | "inconnu"
    essentielle: bool
    detail: str
    preuve: str = ""


@dataclass
class Suitability:
    statut: str
    controles: list[Check]
    risques: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)
    verifications: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)

    @property
    def libelle(self) -> str:
        return LABELS[self.statut]

    @property
    def respectees(self) -> list[Check]:
        return [c for c in self.controles if c.etat == "ok"]

    @property
    def non_respectees(self) -> list[Check]:
        return [c for c in self.controles if c.etat == "echec"]

    @property
    def manquantes(self) -> list[Check]:
        return [c for c in self.controles if c.etat == "inconnu"]

    @property
    def enregistrable(self) -> bool:
        return True   # toujours enregistrable, avec son statut exact

    def to_dict(self) -> dict:
        return {"statut": self.statut, "libelle": self.libelle, "controles": [asdict(c) for c in self.controles],
                "risques": self.risques, "alternatives": self.alternatives,
                "verifications": self.verifications, "hypotheses": self.hypotheses}


def _pct(x: float, d: int = 0) -> str:
    return f"{x * 100:.{d}f}".replace(".", ",") + " %"


def _status(checks: list[Check]) -> str:
    if any(c.etat == "echec" and c.essentielle for c in checks):
        return INCOMPATIBLE
    if any(c.etat == "inconnu" and c.essentielle for c in checks):
        return NON_VERIFIABLE
    if any(c.etat == "echec" for c in checks):
        return A_ADAPTER
    return COMPATIBLE


def assess(*, profile=None, horizon: float | None = None, accepted_loss: float | None = None,
           initial: float | None = None, monthly: float | None = None, available_cash: float | None = None,
           emergency_ok: bool | None = None, liquidity_need: float | None = None,
           weights: dict[str, float] | None = None, class_of: dict[str, str] | None = None,
           caps: dict[str, float] | None = None, volatility: float | None = None,
           hist_drawdown: float | None = None, entry_fee: float | None = None, annual_fee: float | None = None,
           access: dict[str, str] | None = None, sectors: dict[str, str] | None = None,
           real_weights: dict[str, float] | None = None, zero_share_weight: float | None = None,
           data_age_days: int | None = None) -> Suitability:
    """Évalue un plan. Les montants sont dans la devise de l'investisseur, les taux en fractions.
    `access` : ticker → 'disponible' | 'a_verifier' | 'simulation' | 'indisponible'.
    `real_weights` : poids APRÈS arrondi des quantités (pour la concentration)."""
    ch: list[Check] = []
    risques, alternatives, verifs, hyp = [], [], [], []
    w = {k: float(v) for k, v in (weights or {}).items() if v > 1e-9}
    class_w: dict[str, float] = {}
    for t, v in w.items():
        if class_of and t in class_of:
            class_w[class_of[t]] = class_w.get(class_of[t], 0.0) + v
    equity = class_w.get("actions", 0.0)

    # 1. Risque : volatilité estimée vs maximum du profil (essentielle)
    if profile is None or volatility is None:
        ch.append(Check("risque", "Risque adapté à votre profil", "inconnu", True,
                        "Profil ou volatilité estimée inconnus."))
    else:
        ok = volatility <= profile.vol_max + VOL_TOL
        ch.append(Check("risque", "Risque adapté à votre profil", "ok" if ok else "echec", True,
                        f"Variations estimées (volatilité) : {_pct(volatility, 1)} par an, pour un maximum de {_pct(profile.vol_max)} "
                        f"({profile.nom}).", "covariance Ledoit-Wolf, 5 dernières années"))
        if not ok:
            alternatives.append("Choisir une stratégie moins volatile ou un profil plus prudent.")

    # 2. Perte acceptée (essentielle)
    if accepted_loss is None:
        ch.append(Check("perte", "Perte acceptée", "inconnu", True, "Perte maximale acceptable non renseignée."))
    elif accepted_loss <= 0 and (equity > 0 or (volatility or 0) > 0.01):
        ch.append(Check("perte", "Perte acceptée", "echec", True,
                        "Vous n'acceptez aucune perte, mais ce plan peut baisser (placements risqués)."))
        alternatives.append("Placement sans risque de capital (compte à terme, monétaire) : à vérifier auprès de "
                            "votre banque.")
    elif hist_drawdown is None:
        ch.append(Check("perte", "Perte acceptée", "inconnu", True, "Baisse historique du plan non calculée."))
    else:
        dd = -hist_drawdown
        if dd <= max(accepted_loss, 0.0) + 1e-9:
            ch.append(Check("perte", "Perte acceptée", "ok", True,
                            f"Pire baisse passée {_pct(dd, 1)}, dans la limite des {_pct(accepted_loss)} acceptés.",
                            "historique du portefeuille cible"))
        else:
            essential = dd > max(accepted_loss, 0.01) * DD_TOLERANCE
            ch.append(Check("perte", "Perte acceptée", "echec", essential,
                            f"Pire baisse passée {_pct(dd, 1)}, au-delà des {_pct(accepted_loss)} acceptés.",
                            "historique du portefeuille cible"))
            alternatives.append("Réduire la part d'actions pour rapprocher la baisse historique de votre limite.")
        risques.append(f"Une baisse d'au moins {_pct(dd, 0)} s'est déjà produite ; l'avenir peut faire pire.")

    # 3. Horizon
    if horizon is None or profile is None:
        ch.append(Check("horizon", "Durée suffisante", "inconnu", True, "Durée ou profil inconnus."))
    elif horizon < 2 and equity > 0.15:
        ch.append(Check("horizon", "Durée suffisante", "echec", True,
                        f"Moins de 2 ans avec {_pct(equity)} en actions : une baisse pourrait ne pas être rattrapée."))
        alternatives.append("Attendre plus longtemps ou garder cet argent sur un compte sans risque.")
    elif horizon < profile.horizon_conseille:
        ch.append(Check("horizon", "Durée suffisante", "echec", False,
                        f"{horizon:g} an(s) pour {profile.horizon_conseille} ans conseillés ({profile.nom})."))
        alternatives.append(f"Attendre {profile.horizon_conseille} ans ou réduire le risque.")
    else:
        ch.append(Check("horizon", "Durée suffisante", "ok", True,
                        f"{horizon:g} ans, pour {profile.horizon_conseille} ans conseillés."))

    # 4. Budget et épargne de précaution (essentielles)
    if initial is not None and available_cash is not None:
        ok = initial <= available_cash + 1e-9
        ch.append(Check("budget", "Budget disponible", "ok" if ok else "echec", True,
                        f"Montant prévu {initial:,.0f} ; disponible {available_cash:,.0f}.".replace(",", " ")))
        if not ok:
            alternatives.append("Réduire le montant initial et compléter par des versements mensuels.")
    elif initial is not None and initial < 0:
        ch.append(Check("budget", "Budget disponible", "echec", True, "Montant négatif."))
    if emergency_ok is None:
        ch.append(Check("precaution", "Épargne de précaution", "inconnu", True,
                        "On ne sait pas si une épargne de précaution (3 à 6 mois de dépenses) existe à côté."))
        verifs.append("Confirmer qu'une épargne de précaution reste disponible en dehors de ce placement.")
    else:
        ch.append(Check("precaution", "Épargne de précaution", "ok" if emergency_ok else "echec", True,
                        "Épargne de précaution disponible à côté." if emergency_ok
                        else "Pas d'épargne de précaution : une dépense imprévue forcerait à vendre au mauvais moment."))
        if not emergency_ok:
            alternatives.append("Constituer d'abord l'épargne de précaution, puis investir le surplus.")

    # 5. Besoin de liquidité avant l'horizon (secondaire)
    if liquidity_need is not None and initial:
        share = liquidity_need / initial
        ok = share <= 0.10 or equity <= 0.15
        ch.append(Check("liquidite", "Besoin de liquidité", "ok" if ok else "echec", False,
                        f"Besoin avant l'horizon : {_pct(share)} du montant ; actions : {_pct(equity)}."))
        if not ok:
            alternatives.append("Mettre de côté le montant nécessaire avant l'horizon sur un support sans risque.")

    # 6. Bornes par classe et plafonds par actif (essentielles)
    if profile is not None and w and class_of:
        bad = [f"{c} {_pct(v)} hors [{_pct(profile.bornes[c][0])} ; {_pct(profile.bornes[c][1])}]"
               for c, v in class_w.items() if c in profile.bornes
               and not (profile.bornes[c][0] - 1e-6 <= v <= profile.bornes[c][1] + 1e-6)]
        ch.append(Check("classes", "Répartition par classe dans les bornes du profil",
                        "echec" if bad else "ok", True, "; ".join(bad) or "Toutes les classes sont dans les bornes."))
    if caps and w:
        over = [f"{t} {_pct(v)} > {_pct(caps[t])}" for t, v in w.items() if t in caps and v > caps[t] + 1e-6]
        ch.append(Check("plafonds", "Plafond par placement", "echec" if over else "ok", True,
                        "; ".join(over) or "Aucun placement au-dessus de son plafond."))
    if w and abs(sum(w.values()) - 1) > 1e-4:
        ch.append(Check("somme", "Poids totalisant 100 %", "echec", True, f"Somme des poids : {_pct(sum(w.values()), 2)}."))

    # 7. Concentration après arrondi (secondaire)
    rw = real_weights if real_weights is not None else w
    if rw and sectors:
        conc = [f"{t} {_pct(v, 1)}" for t, v in rw.items() if t in sectors and v > SINGLE_LIMIT + 1e-9]
        by_sec: dict[str, float] = {}
        for t, v in rw.items():
            if t in sectors:
                by_sec[sectors[t]] = by_sec.get(sectors[t], 0.0) + v
        conc += [f"secteur {s} {_pct(v, 1)}" for s, v in by_sec.items() if v > SECTOR_LIMIT + 1e-9]
        ch.append(Check("concentration", "Concentration", "echec" if conc else "ok", False,
                        "; ".join(conc) or "Aucune action > 10 % ni secteur > 20 %.", "poids après arrondi"))
        if conc:
            alternatives.append("Répartir sur plus d'actions ou remplacer une action par un fonds diversifié.")

    # 8. Frais (secondaire)
    if entry_fee is None or annual_fee is None:
        ch.append(Check("frais", "Frais raisonnables", "inconnu", False, "Frais non renseignés."))
        verifs.append("Demander la grille tarifaire exacte à votre intermédiaire.")
    else:
        ok = entry_fee <= ENTRY_FEE_LIMIT and annual_fee <= ANNUAL_FEE_LIMIT
        ch.append(Check("frais", "Frais raisonnables", "ok" if ok else "echec", False,
                        f"Entrée {_pct(entry_fee, 2)} (repère ≤ {_pct(ENTRY_FEE_LIMIT)}), annuels "
                        f"{_pct(annual_fee, 2)} (repère ≤ {_pct(ANNUAL_FEE_LIMIT)}).", "paramètres de frais saisis"))
        if not ok:
            alternatives.append("Comparer les frais d'autres intermédiaires ou des fonds indiciels moins chers.")

    # 9. Accessibilité des placements
    if w:
        acc = access or {}
        missing = [t for t in w if t not in acc]
        sim = [t for t in w if acc.get(t) == "simulation"]
        check = [t for t in w if acc.get(t) == "a_verifier"]
        unavailable = [t for t in w if acc.get(t) == "indisponible"]
        if unavailable:
            ch.append(Check("acces", "Placements accessibles", "echec", True,
                            f"Indisponible(s) pour vous : {', '.join(unavailable)}."))
            alternatives.append("Remplacer les placements indisponibles par un équivalent accessible.")
        elif sim or missing:
            ch.append(Check("acces", "Placements accessibles", "inconnu", True,
                            f"Demandez à votre banque si vous pouvez acheter : {', '.join(sim + missing)}."))
            verifs.append(f"Confirmer auprès de votre intermédiaire l'accès à : {', '.join(sim + missing)}.")
        else:
            ch.append(Check("acces", "Placements accessibles", "ok", True,
                            "Tous les placements sont disponibles ou à confirmer." if check
                            else "Tous les placements sont disponibles."))
        if check:
            verifs.append(f"Vérifier les conditions d'accès à : {', '.join(check)}.")

    # 10. Budget suffisant pour acheter (secondaire)
    if zero_share_weight is not None:
        ok = zero_share_weight <= ZERO_SHARE_LIMIT
        ch.append(Check("achetable", "Budget suffisant pour acheter les parts", "ok" if ok else "echec", False,
                        f"{_pct(zero_share_weight)} de l'allocation cible ne peut pas être achetée (0 part).",
                        "simulation d'achat en parts entières"))
        if not ok:
            alternatives.append("Augmenter le montant, accepter des parts fractionnaires si possible, ou choisir "
                                "des placements dont la part coûte moins cher.")

    # 11. Fraîcheur des données (secondaire)
    if data_age_days is None:
        ch.append(Check("donnees", "Données récentes", "inconnu", False, "Date des derniers cours inconnue."))
    else:
        ok = data_age_days <= STALE_DAYS
        ch.append(Check("donnees", "Données récentes", "ok" if ok else "echec", False,
                        f"Derniers cours il y a {data_age_days} jour(s) (repère ≤ {STALE_DAYS})."))
        if not ok:
            verifs.append("Actualiser les cours avant de décider.")

    verifs.append("Vérifier les prix au moment de l'ordre : les prix affichés sont indicatifs.")
    hyp += ["Les rendements passés ne garantissent pas les rendements futurs.",
            "Volatilité et baisses estimées sur l'historique disponible ; aucune protection contre les pertes.",
            "Aucun ordre réel n'est passé : simulation à confirmer auprès de votre intermédiaire."]
    statut = _status(ch)
    if statut != COMPATIBLE and not alternatives:
        alternatives.append("Revoir les éléments signalés avant d'investir.")
    return Suitability(statut, ch, risques, list(dict.fromkeys(alternatives)), list(dict.fromkeys(verifs)), hyp)
