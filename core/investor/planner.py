"""Moteur du plan : une seule implémentation pour le parcours simple et le mode détaillé.

`Planner(inv)` lit les réponses de l'investisseur (dictionnaire `inv`) et calcule frais, capacité, projections,
compatibilité et plan enregistrable. Aucune dépendance à Streamlit.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from core.investor.capacity import assess_capacity
from core.investor.formats import money, pct, sources_text
from core.investor.insights import (
    SECTORS,
    SINGLE_LIMIT,
    concentration_alerts,
    fee_impact,
)
from core.investor.markets import (
    CLASSES,
    MARKETS,
    MODEL,
    SIMULATION,
    TO_CHECK,
    availability,
    entry_cost,
)
from core.investor.profile import PROFILES, accepted_loss
from core.investor.projection import bootstrap_project, fx_effect, project, risk_report
from core.investor.selection import allocate
from core.investor.strategies import METHODS, NAMES
from core.investor.suitability import COMPATIBLE, INCOMPATIBLE, assess
from core.portfolio import buy_and_hold_returns

SITUATION = [("income", "Revenus mensuels nets du foyer"), ("expenses", "Dépenses mensuelles du foyer"),
             ("commitments", "Crédits et engagements mensuels"),
             ("reserve", "Épargne de précaution gardée de côté (hors ce placement)"),
             ("need_before", "Argent dont vous aurez besoin avant l'horizon"),
             ("goal", "Objectif à atteindre (montant)")]


MIN_LINE = 0.02           # une ligne plus petite ne change rien au plan et coûte un ordre de plus


def group_small(w: pd.Series, class_of: dict, caps: dict, funds: set) -> pd.Series:
    """Regroupe chaque fonds de moins de 2 % avec le plus gros fonds de la même classe, sans dépasser son plafond.
    La part de chaque classe ne change pas. Les actions choisies par l'utilisateur ne sont jamais regroupées."""
    w = w.copy()
    for t in w[w < MIN_LINE].sort_values().index:
        same = [x for x in w.index if x != t and x in funds and class_of[x] == class_of[t] and w[x] + w[t] <= caps[x] + 1e-9]
        if t in funds and same:
            w[max(same, key=w.get)] += w[t]
            w = w.drop(t)
    return w


class Planner:
    def __init__(self, inv: dict, demo: bool = False, user_name: str = "Invité"):
        self.inv, self.demo, self.user_name = inv, demo, user_name

    @property
    def market(self):
        return MARKETS[self.inv.get("market", "MA")]

    @property
    def ccy(self) -> str:
        return self.inv.get("currency", "MAD")

    def fees(self) -> dict:
        m = self.market
        base = {"achat": m.frais_achat, "change": m.frais_change, "annuels": m.frais_annuels, "rf": m.taux_sans_risque}
        return base | self.inv.get("fees", {})

    def costs(self) -> dict:
        f = self.fees()
        return {"achat": f["achat"], "change": f["change"], "annuels": f["annuels"]}

    def foreign_map(self) -> dict[str, bool]:
        """Actif coté dans une autre devise que celle de l'investisseur → frais et risque de change."""
        return {a.ticker: a.devise != self.ccy for a in self.market.assets}

    def status(self, t: str) -> tuple[str, str]:
        return availability(self.market.asset(t), self.inv.get("market", "MA"), self.inv.get("residence", "MA"))

    def capacity(self):
        return assess_capacity(income=self.inv.get("income"), expenses=self.inv.get("expenses"), commitments=self.inv.get("commitments"),
                               emergency=self.inv.get("reserve"), need_before=self.inv.get("need_before"),
                               initial=float(self.inv.get("initial", 0) or 0), monthly=float(self.inv.get("monthly", 0) or 0))

    def emergency(self) -> str | None:
        """Épargne de précaution : réponse du mode détaillé, sinon celle du questionnaire (« oui », « non » ou None)."""
        said = self.inv.get("answers", {}).get("capacite")
        return self.inv.get("emergency") or (None if said is None else "oui" if said else "non")

    def results(self, pr, d: dict) -> dict | None:
        """Calculs partagés par les étapes Résultats, Risques et Décision. Frais d'achat et de change
        appliqués de la même façon que dans les tests des stratégies."""
        key = self.inv.get("strategy") or pr.defaut
        s = next(x for x in pr.strategies if x.cle == key)
        f = self.fees()
        m = self.market
        w = s.poids[s.poids > 1e-4]
        w = group_small(w / w.sum(), {a.ticker: a.classe for a in m.assets}, {a.ticker: a.plafond for a in m.assets},
                        set(m.etfs()))
        prices = d["prix"].iloc[-1]
        amount = self.inv["initial"]
        foreign = float(sum(w[t] for t in w.index if m.asset(t).devise != self.ccy))
        entry = f["achat"] + f["change"] * foreign          # frais d'entrée effectifs par versement
        fee_line = pd.Series({t: entry_cost(m.asset(t), m, self.ccy, f) for t in w.index})   # achat + change par ligne
        alloc = (allocate(amount, w, prices, fee_line, float(self.inv.get("fee_fixed", 0.0)), bool(self.inv.get("fractional")),
                          single_limit=SINGLE_LIMIT) if amount > 0 else None)
        if alloc is not None:
            alloc.attrs.update(date_prix=d["prix"].index[-1], source=sources_text(d, self.demo))
        r_hist = buy_and_hold_returns(d["prix"].pct_change().dropna()[w.index], w)
        args = dict(initial=amount, monthly=self.inv["monthly"], years=self.inv["horizon"], fee_buy=entry,
                    fee_annual=f["annuels"], inflation=m.inflation)
        pj = project(mu=s.rendement_attendu, sigma=s.volatilite, **args)
        gross = project(mu=s.rendement_attendu, sigma=s.volatilite, **{**args, "fee_buy": 0.0, "fee_annual": 0.0})
        try:
            pb = bootstrap_project(r_hist, mu=s.rendement_attendu, **args)
        except ValueError:
            pb = None
        fx = {}
        if foreign > 0:
            for src, rate in d["taux"].items():
                share = float(sum(w[t] for t in w.index if m.asset(t).devise == src))
                if share > 0 and len(rate) > 300:
                    fx[src] = (share, rate, fx_effect(rate, share, max(amount, 1000 if self.ccy == "MAD" else 100)))
        return {"pr": pr, "s": s, "w": w, "alloc": alloc, "foreign": foreign, "entry": entry, "pj": pj, "pb": pb,
                "gross": gross, "r": r_hist, "d": d, "f": f, "fx": fx}

    def concentration(self, w: pd.Series) -> list[dict]:
        m = self.market
        return concentration_alerts(w.to_dict(), {t: m.asset(t).nom for t in w.index})

    def concentration_text(self, a: dict) -> str:
        if a["type"] == "action":
            return (f"**{a['nom']}** représente **{pct(a['poids'], 0)}** de votre portefeuille (repère : pas plus de "
                    f"{pct(a['limite'], 0)} sur une seule action). Si cette entreprise a un problème, tout votre plan "
                    "en souffre.")
        return (f"Le secteur **{a['nom']}** pèse **{pct(a['poids'], 0)}** via {', '.join(a['actions'])} (repère : pas plus "
                f"de {pct(a['limite'], 0)} sur un secteur). Ces actions ont tendance à baisser en même temps.")

    def suitability(self, res: dict):
        """Contrôle de compatibilité du plan calculé (moteur indépendant, sans les cases cochées)."""
        m, p = self.market, PROFILES[self.inv["profile"]]
        rk = risk_report(res["r"], max(self.inv["initial"], 1))
        acc_map = {SIMULATION: "simulation", TO_CHECK: "a_verifier", MODEL: "a_verifier"}
        alloc = res["alloc"]
        zero = (float(alloc.loc[alloc["Nombre de titres"] == 0, "Poids cible"].sum()) if alloc is not None else None)
        real = (alloc["Poids réel investi"].to_dict() if alloc is not None else None)
        cap = self.capacity()
        em = "oui" if cap.precaution_ok else "non" if cap.precaution_ok is False else self.emergency()
        loss = accepted_loss(self.inv.get("answers"))
        last = res["d"]["prix"].index[-1]
        # Une partie de l'argent gardée sur un compte ne baisse pas : le risque se mesure sur l'ensemble.
        share = float(self.inv.get("part_investie", 1.0))
        return assess(profile=p, horizon=self.inv["horizon"], accepted_loss=loss, initial=self.inv["initial"],
                      liquidity_need=self.inv.get("need_before"),
                      emergency_ok=None if em is None else em == "oui",
                      weights=res["w"].to_dict(), class_of={a.ticker: a.classe for a in m.assets},
                      caps={a.ticker: a.plafond for a in m.assets}, volatility=res["s"].volatilite * share,
                      hist_drawdown=rk["drawdown"] * share, entry_fee=res["entry"], annual_fee=res["f"]["annuels"],
                      access={t: acc_map.get(self.status(t)[0], "disponible") for t in res["w"].index},
                      sectors=SECTORS, real_weights=real, zero_share_weight=zero,
                      data_age_days=None if self.demo else (pd.Timestamp.today().normalize() - last).days)

    def build_plan(self, res: dict) -> dict:
        m, p, c, f = self.market, PROFILES[self.inv["profile"]], self.ccy, res["f"]
        s, pj, pb, alloc, pr = res["s"], res["pj"], res["pb"], res["alloc"], res["pr"]
        rk = risk_report(res["r"], max(self.inv["initial"], 1))
        h = self.inv["horizon"]
        comfort_ok = self.inv.get("comfort") == "oui"
        suit = self.suitability(res)
        if suit.statut == INCOMPATIBLE:
            decision = ("Ne pas investir selon ce plan : au moins une contrainte essentielle n'est pas respectée. "
                        "Plan enregistrable uniquement comme simulation à revoir.")
        elif comfort_ok and suit.statut == COMPATIBLE:
            decision = (f"Investir {money(self.inv['initial'], c)} selon la stratégie {NAMES[s.cle]}, puis "
                        f"{money(self.inv['monthly'], c)} par mois pendant {h} ans.")
        elif not comfort_ok:
            decision = "Reporter l'investissement : le niveau de risque ne vous convient pas. Réduisez le risque avant d'investir."
        else:
            decision = (f"Plan {suit.libelle.lower()} : vérifier les points signalés avant d'investir "
                        f"{money(self.inv['initial'], c)} selon la stratégie {NAMES[s.cle]}.")
        allocation = []
        for t in res["w"].index:
            a = m.asset(t)
            allocation.append({"ticker": t, "nom": a.nom, "classe": CLASSES[a.classe], "poids": float(res["w"][t]),
                               "montant": float(self.inv["initial"] * res["w"][t]), "statut": self.status(t)[0],
                               "titres": (float(alloc.loc[t, "Nombre de titres"]) if alloc.attrs.get("fractionnaire")
                                          else int(alloc.loc[t, "Nombre de titres"])) if alloc is not None else 0,
                               "prix": float(alloc.loc[t, "Prix d'un titre"]) if alloc is not None and pd.notna(alloc.loc[t, "Prix d'un titre"]) else None,
                               "total": float(alloc.loc[t, "Montant total"]) if alloc is not None else 0.0,
                               "frais": float(alloc.loc[t, "Frais d'achat"]) if alloc is not None else 0.0})
        reliquat = alloc.attrs["liquidites"] if alloc is not None else 0.0
        sim = [x["ticker"] for x in allocation if x["statut"] == SIMULATION]
        rn = pj.resume.loc[h]
        sy = pr.synthese.loc[s.cle]
        choix = (f"Stratégie dominante sur {pr.n_fenetres} périodes testées : {NAMES[pr.recommandee]}" if pr.recommandee
                 else f"Aucune stratégie ne domine sur {pr.n_fenetres} périodes testées : plusieurs options présentées")
        proj = [{"horizon": int(hh), "verse": float(r_["Total versé"]), "p10": float(r_["Pessimiste (10 %)"]),
                 "p50": float(r_["Médian"]), "p90": float(r_["Optimiste (90 %)"])} for hh, r_ in pj.resume.iterrows()]
        fx_lines = [f"Change {src}/{c} : une baisse de 10 % du {src} réduirait le portefeuille d'environ "
                    f"{pct(0.10 * share, 1)} ({pct(share, 0)} exposés)" for src, (share, _, _) in res["fx"].items()]
        risques = [f"Pire baisse historique de ce portefeuille : {pct(rk['drawdown'])} ({money(rk['perte_drawdown'], c)})",
                   f"Un mois sur 20 fait pire que {pct(rk['var_mois'])}",
                   f"Cas défavorable des tests (1 période sur 10) : {pct(sy['rendement_defavorable'])} par an",
                   *fx_lines, *m.risques[:2], "Les rendements passés ne garantissent pas les rendements futurs."]
        if sim:
            risques.insert(0, f"Accès non confirmé (simulation) pour : {', '.join(sim)}")
        hyp = [f"Rendement espéré modéré : {pct(s.rendement_attendu)} par an ; volatilité : {pct(s.volatilite)}",
               f"{choix} (en tête {pct(sy['en_tete'], 0)} du temps, rendement médian {pct(sy['rendement_median'])})",
               f"Taux sans risque : {pct(f['rf'], 2)} ; inflation : {pct(m.inflation)}",
               f"Prix et cours de change : {sources_text(res['d'], self.demo)}, au {res['d']['prix'].index[-1]:%d/%m/%Y}",
               "Impôts non simulés ; nombre entier de parts achetées"]
        if pb is not None:
            rb = pb.resume.loc[h]
            hyp.insert(1, f"À {h} ans, scénario défavorable : {money(rn['Pessimiste (10 %)'], c)} (loi normale) et "
                          f"{money(rb['Pessimiste (10 %)'], c)} (rééchantillonnage historique)")
        total = rn["Total versé"]
        resume = {"total_verse": float(total), "frais": float(rn["Frais payés (médian)"]),
                  "defavorable": float(rn["Pessimiste (10 %)"]), "median": float(rn["Médian"]),
                  "favorable": float(rn["Optimiste (90 %)"]), "sous_verse": float(rn["Probabilité de finir sous le total versé"]),
                  "risques": [f"Une forte baisse est possible : jusqu'à {money(rk['perte_drawdown'], c)} sur "
                              f"{money(max(self.inv['initial'], 1), c)} dans le passé de ce portefeuille",
                              f"{pct(rn['Probabilité de finir sous le total versé'], 0)} de risque de finir sous le total "
                              f"versé après {h} ans",
                              (fx_lines[0] if fx_lines else "Les rendements passés ne garantissent pas l'avenir")]}
        fi = fee_impact(res["gross"].resume.loc[h, "Médian"], rn["Médian"], rn["Total versé"])
        resume["risques"].append(f"Les frais réduisent le résultat médian de {money(fi['ecart'], c)} "
                                 f"({money(fi['sans_frais'], c)} sans frais, {money(fi['avec_frais'], c)} avec frais)")
        resume["risques"] += [self.concentration_text(a).replace("**", "") for a in self.concentration(res["w"])]
        return {
            "resume": resume, "demo": bool(self.demo),
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"), "investisseur": self.user_name,
            "marche": m.nom, "marche_code": m.code, "devise": c, "profil": p.nom, "profil_cle": p.cle,
            "profil_detail": self.inv.get("profil_detail", ""), "profil_desc": p.description, "horizon": h,
            "initial": float(self.inv["initial"]), "mensuel": float(self.inv["monthly"]), "strategie": NAMES[s.cle],
            "strategie_cle": s.cle, "methode": METHODS[s.cle], "decision": decision, "recommandee": pr.recommandee,
            "options": list(pr.options), "simulation": sim, "compatibilite": suit.to_dict(), "version": 1,
            "part_investie": float(self.inv.get("part_investie", 1.0)),
            "objectif_montant": self.inv.get("goal"), "situation": {k: self.inv.get(k) for k, _ in SITUATION},
            "poids": {t: float(v) for t, v in res["w"].items()}, "mu": s.rendement_attendu, "sigma": s.volatilite,
            "allocation": allocation, "reliquat": float(reliquat),
            "frais_num": {**{k: float(v) for k, v in f.items()}, "entree": float(res["entry"])},
            # Rapportée à la seule partie placée (le reste, gardé sur un compte, ne baisse pas)
            "perte_acceptee": float(accepted_loss(self.inv.get("answers")) or p.perte_max) / float(self.inv.get("part_investie", 1.0)),
            "source_donnees": sources_text(res["d"], self.demo),
            "inflation": m.inflation, "date_prix": f"{res['d']['prix'].index[-1]:%Y-%m-%d}",
            "frais": [f"Frais d'achat : {pct(f['achat'], 2)} de chaque versement",
                      f"Conversion de devise : {pct(f['change'], 2)} sur la part en devise étrangère ({pct(res['foreign'], 0)})",
                      f"Frais annuels : {pct(f['annuels'], 2)} par an",
                      f"Total estimé sur {h} ans (médian) : {money(rn['Frais payés (médian)'], c)} pour "
                      f"{money(rn['Total versé'], c)} versés"],
            "projection": proj,
            "risques": risques, "hypotheses": hyp,
            "suivi": [f"Verser {money(self.inv['monthly'], c)} chaque mois, selon la même répartition",
                      "Rééquilibrer une fois par an, ou dès qu'un placement s'écarte de plus de 5 points de sa part cible",
                      "Refaire le questionnaire de profil en cas de changement de situation (revenus, projet, âge)",
                      "Suivre le plan sur l'accueil d'Invest Décision"],
        }
