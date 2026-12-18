"""Mise à jour d'un plan enregistré : recalcul des projections et de la synthèse, avec
les MÊMES frais d'entrée que le parcours (achat + change sur la part en devise étrangère)."""
from __future__ import annotations

import copy

from core.investor.projection import project


def entry_fee(plan: dict) -> float:
    """Frais d'entrée effectifs enregistrés avec le plan (achat + change pondéré) ;
    à défaut (anciens plans), achat + change × part étrangère si elle est connue."""
    f = plan.get("frais_num", {})
    if "entree" in f:
        return float(f["entree"])
    return float(f.get("achat", 0.0)) + float(f.get("change", 0.0)) * float(plan.get("part_etrangere", 0.0))


def projection_for(plan: dict, monthly: float, horizon: int):
    f = plan.get("frais_num", {})
    hs = tuple(sorted({5, 10, 20, int(horizon)}))
    return project(plan["initial"], monthly, int(horizon), plan["mu"], plan["sigma"], entry_fee(plan),
                   float(f.get("annuels", 0.0)), float(plan.get("inflation", 0.0)), horizons=hs)


def recompute(plan: dict, monthly: float, horizon: int) -> dict:
    """Nouveau plan avec versement et horizon modifiés : projections, synthèse et décision
    recalculées. La version précédente est conservée dans `versions` (historique)."""
    new = copy.deepcopy(plan)
    prev = {k: v for k, v in plan.items() if k != "versions"}
    new["versions"] = [*plan.get("versions", []), prev]
    new["version"] = len(new["versions"]) + 1
    new["mensuel"], new["horizon"] = float(monthly), int(horizon)
    pj = projection_for(new, monthly, horizon)
    new["projection"] = [{"horizon": int(h), "verse": float(r["Total versé"]), "p10": float(r["Pessimiste (10 %)"]),
                          "p50": float(r["Médian"]), "p90": float(r["Optimiste (90 %)"])} for h, r in pj.resume.iterrows()]
    rn = pj.resume.loc[int(horizon)]
    res = dict(new.get("resume") or {})
    res.update(total_verse=float(rn["Total versé"]), frais=float(rn["Frais payés (médian)"]),
               defavorable=float(rn["Pessimiste (10 %)"]), median=float(rn["Médian"]),
               favorable=float(rn["Optimiste (90 %)"]),
               sous_verse=float(rn["Probabilité de finir sous le total versé"]))
    new["resume"] = res
    if isinstance(new.get("decision"), str) and new["decision"].startswith("Investir"):
        ccy = new.get("devise", "")
        new["decision"] = (f"Investir {new['initial']:,.0f} {ccy} selon la stratégie {new.get('strategie', '')}, puis "
                           f"{monthly:,.0f} {ccy} par mois pendant {int(horizon)} ans.").replace(",", " ")
    return new
