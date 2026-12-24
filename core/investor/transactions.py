"""
Portefeuille RÉEL : journal de transactions, positions, liquidités, plus-values, performances.

Distinct de la simulation du portefeuille cible : rien ici n'est calculé à partir d'un plan.

Conventions
-----------
- Devise de référence du portefeuille : `base`. Une opération dans une autre devise porte un
  `taux` (1 unité de la devise de l'opération = `taux` unités de `base`) ; à défaut elle est refusée.
- Coût d'acquisition : méthode du coût moyen pondéré, frais d'achat inclus.
- Plus-value réalisée (vente) = produit net de frais − coût moyen × quantité vendue.
- Dividende : crédité en liquidités une seule fois ; il ne modifie ni la quantité ni le coût.
  Les cours utilisés pour la valorisation sont les DERNIERS cours de clôture (l'ajustement des
  séries historiques pour dividendes ne touche que le passé), donc le dividende n'est pas compté deux fois.
- Division d'actions (split) : quantité × ratio, coût total inchangé (aucun flux de trésorerie).
- Versement / retrait : flux EXTERNES (servent au TWR et au XIRR). Achat, vente, dividende, frais :
  flux internes.
"""
from __future__ import annotations

import io
import uuid
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from core.investor.formats import parse_date

TYPES = {"versement": "Versement", "retrait": "Retrait", "achat": "Achat", "vente": "Vente",
         "dividende": "Dividende", "frais": "Frais", "split": "Division d'actions"}
NEEDS_TICKER = {"achat", "vente", "dividende", "split"}
COLUMNS = ["date", "type", "ticker", "quantite", "prix", "frais", "montant", "devise", "taux", "ratio", "note"]
# En-têtes acceptés à l'import (minuscules, sans accents gérés par alias)
ALIASES = {"date": "date", "type": "type", "operation": "type", "opération": "type", "ticker": "ticker",
           "code": "ticker", "symbole": "ticker", "quantite": "quantite", "quantité": "quantite", "qte": "quantite",
           "prix": "prix", "cours": "prix", "frais": "frais", "commission": "frais", "montant": "montant",
           "devise": "devise", "taux": "taux", "taux de change": "taux", "ratio": "ratio", "note": "note"}


def _f(x, default: float = 0.0) -> float:
    try:
        v = float(x)
        return default if np.isnan(v) else v
    except (TypeError, ValueError):
        return default


def validate(tx: dict, base: str) -> list[str]:
    """Erreurs d'une opération (liste vide = valide)."""
    errs = []
    t = tx.get("type")
    if t not in TYPES:
        errs.append(f"Type inconnu « {t} » (attendu : {', '.join(TYPES)}).")
        return errs
    try:
        parse_date(tx.get("date"))
    except (ValueError, TypeError):
        errs.append("Date absente ou invalide.")
    if t in NEEDS_TICKER and not str(tx.get("ticker") or "").strip():
        errs.append("Code du placement manquant.")
    if t in ("achat", "vente"):
        if _f(tx.get("quantite")) <= 0:
            errs.append("Quantité strictement positive requise.")
        if _f(tx.get("prix")) <= 0:
            errs.append("Prix d'exécution strictement positif requis.")
    if t in ("versement", "retrait", "dividende", "frais") and _f(tx.get("montant")) <= 0:
        errs.append("Montant strictement positif requis.")
    if t == "split" and _f(tx.get("ratio")) <= 0:
        errs.append("Ratio de division strictement positif requis (ex. 2 pour 1 action → 2).")
    if _f(tx.get("frais")) < 0:
        errs.append("Frais négatifs.")
    ccy = (tx.get("devise") or base)
    if ccy != base and _f(tx.get("taux")) <= 0:
        errs.append(f"Opération en {ccy} : taux de conversion vers {base} requis.")
    return errs


def normalize(tx: dict, base: str) -> dict:
    out = {k: tx.get(k) for k in COLUMNS}
    out["date"] = parse_date(tx["date"]).strftime("%Y-%m-%d")
    out["ticker"] = (str(tx.get("ticker") or "").strip().upper()) or None
    out["devise"] = tx.get("devise") or base
    for k in ("quantite", "prix", "frais", "montant", "ratio"):
        out[k] = _f(tx.get(k))
    out["taux"] = 1.0 if out["devise"] == base else _f(tx.get("taux"))
    out["note"] = str(tx.get("note") or "")[:200]
    out["id"] = tx.get("id") or uuid.uuid4().hex[:12]
    return out


@dataclass
class Ledger:
    base: str
    positions: pd.DataFrame          # par titre : quantité, coût total, coût moyen
    liquidites: float
    realise: float                    # plus-values réalisées (nettes de frais)
    dividendes: float
    frais: float
    apports: float                    # versements − retraits (nets)
    flux_externes: pd.Series          # date → +versement / −retrait (en base)
    historique: pd.DataFrame          # quantités détenues après chaque date d'opération
    alertes: list[str] = field(default_factory=list)


def build(transactions: list[dict], base: str) -> Ledger:
    """Rejoue le journal dans l'ordre chronologique (ordre de saisie pour une même date)."""
    txs = sorted(enumerate(transactions), key=lambda it: (it[1]["date"], it[0]))
    qty: dict[str, float] = {}
    cost: dict[str, float] = {}
    cash = realized = divs = fees_total = contrib = 0.0
    flows: dict[pd.Timestamp, float] = {}
    hist_rows, alerts = [], []
    for _, tx in txs:
        t, k = tx["type"], tx.get("ticker")
        fx = tx.get("taux") or 1.0
        fee = _f(tx.get("frais")) * fx
        d = pd.Timestamp(tx["date"])
        if t == "versement":
            cash += _f(tx["montant"]) * fx
            contrib += _f(tx["montant"]) * fx
            flows[d] = flows.get(d, 0.0) + _f(tx["montant"]) * fx
        elif t == "retrait":
            cash -= _f(tx["montant"]) * fx
            contrib -= _f(tx["montant"]) * fx
            flows[d] = flows.get(d, 0.0) - _f(tx["montant"]) * fx
        elif t == "achat":
            gross = _f(tx["quantite"]) * _f(tx["prix"]) * fx
            cash -= gross + fee
            qty[k] = qty.get(k, 0.0) + _f(tx["quantite"])
            cost[k] = cost.get(k, 0.0) + gross + fee
        elif t == "vente":
            q = _f(tx["quantite"])
            held = qty.get(k, 0.0)
            if q > held + 1e-9:
                alerts.append(f"{tx['date']} : vente de {q:g} {k} alors que {held:g} seulement sont détenus "
                              "(vérifiez le journal).")
            avg = cost.get(k, 0.0) / held if held > 0 else 0.0
            proceeds = q * _f(tx["prix"]) * fx - fee
            realized += proceeds - avg * min(q, held)
            cash += proceeds
            qty[k] = held - q
            cost[k] = cost.get(k, 0.0) - avg * min(q, held)
        elif t == "dividende":
            cash += _f(tx["montant"]) * fx - fee
            divs += _f(tx["montant"]) * fx
        elif t == "frais":
            cash -= _f(tx["montant"]) * fx
        elif t == "split":
            qty[k] = qty.get(k, 0.0) * _f(tx["ratio"])
        fees_total += fee + (_f(tx["montant"]) * fx if t == "frais" else 0.0)
        if cash < -1e-6:
            alerts.append(f"{tx['date']} : liquidités négatives ({cash:,.2f} {base}) — un versement manque-t-il ?"
                          .replace(",", " "))
        hist_rows.append({"date": d, **{kk: v for kk, v in qty.items()}})
    pos = pd.DataFrame([{"ticker": k, "quantite": q, "cout_total": cost.get(k, 0.0),
                         "cout_moyen": cost.get(k, 0.0) / q if q > 1e-12 else 0.0}
                        for k, q in qty.items() if abs(q) > 1e-12]).set_index("ticker") if any(
        abs(q) > 1e-12 for q in qty.values()) else pd.DataFrame(columns=["quantite", "cout_total", "cout_moyen"])
    hist = (pd.DataFrame(hist_rows).groupby("date").last().fillna(0.0) if hist_rows else pd.DataFrame())
    return Ledger(base, pos, cash, realized, divs, fees_total, contrib, pd.Series(flows).sort_index(), hist,
                  list(dict.fromkeys(alerts)))


def valuation(ledger: Ledger, last_prices: pd.Series) -> dict:
    """Valeur actuelle. Un titre sans prix n'est PAS valorisé (et le total est marqué incomplet) :
    aucune renormalisation silencieuse."""
    pos = ledger.positions.copy()
    if pos.empty:
        return {"positions": pos, "valeur_titres": 0.0, "valeur": ledger.liquidites, "latent": 0.0,
                "manquants": [], "complet": True}
    px = last_prices.reindex(pos.index)
    pos["prix"] = px
    pos["valeur"] = pos["quantite"] * px
    pos["latent"] = pos["valeur"] - pos["cout_total"]
    missing = list(pos.index[px.isna()])
    vt = float(pos["valeur"].sum(skipna=True))
    total = vt + ledger.liquidites
    pos["poids"] = pos["valeur"] / total if total > 0 and not missing else np.nan
    return {"positions": pos, "valeur_titres": vt, "valeur": None if missing else total,
            "latent": float(pos["latent"].sum(skipna=True)), "manquants": missing, "complet": not missing}


def daily_values(ledger: Ledger, transactions: list[dict], prices: pd.DataFrame) -> pd.Series | None:
    """Valeur quotidienne (titres + liquidités). None si un titre détenu n'a pas de cours."""
    if not transactions:
        return None
    start = pd.Timestamp(min(t["date"] for t in transactions))
    idx = prices.loc[start:].index
    if len(idx) == 0:
        return None
    vals = []
    sorted_tx = sorted(transactions, key=lambda t: t["date"])
    j, held_tx, lg = 0, [], build([], ledger.base)
    for day in idx:
        added = False
        while j < len(sorted_tx) and pd.Timestamp(sorted_tx[j]["date"]) <= day:
            held_tx.append(sorted_tx[j])
            j += 1
            added = True
        if added:
            lg = build(held_tx, ledger.base)
        if not lg.positions.empty:
            missing = [k for k in lg.positions.index if k not in prices.columns or pd.isna(prices.at[day, k])]
            if missing:
                return None
            v = float((lg.positions["quantite"] * prices.loc[day, lg.positions.index]).sum())
        else:
            v = 0.0
        vals.append(v + lg.liquidites)
    return pd.Series(vals, index=idx)


def twr(values: pd.Series, flows: pd.Series) -> float | None:
    """Rendement pondéré par le temps : produit des rendements entre flux externes, flux supposé
    arrivé en début de journée. Neutralise l'effet des versements et retraits."""
    if values is None or len(values) < 2:
        return None
    f = flows.reindex(values.index, fill_value=0.0).groupby(level=0).sum() if len(flows) else pd.Series(0.0, index=values.index)
    f = f.reindex(values.index, fill_value=0.0)
    growth = 1.0
    prev = None
    for day, v in values.items():
        if prev is not None:
            base = prev + f[day]
            if base <= 0:
                return None
            growth *= v / base
        prev = v
    return growth - 1


def xirr(flows: list[tuple[pd.Timestamp, float]]) -> float | None:
    """Taux de rendement interne annualisé (convention : apport = flux négatif, valeur finale positive)."""
    if len(flows) < 2 or not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        return None
    t0 = min(d for d, _ in flows)
    times = np.array([(d - t0).days / 365.25 for d, _ in flows])
    amts = np.array([a for _, a in flows])
    if times.max() < 1 / 365:
        return None

    def npv(r: float) -> float:
        return float((amts / (1 + r) ** times).sum())
    try:
        return float(brentq(npv, -0.9999, 100.0, maxiter=500))
    except ValueError:
        return None


def investor_flows(ledger: Ledger, final_value: float, when: pd.Timestamp) -> list[tuple[pd.Timestamp, float]]:
    return [(d, -a) for d, a in ledger.flux_externes.items()] + [(when, final_value)]


def parse_import(raw: bytes, filename: str, base: str) -> tuple[list[dict], list[str]]:
    """Import CSV (séparateur , ou ;) ou Excel. Renvoie (opérations valides, erreurs par ligne).
    Si une ligne est invalide, elle est rejetée avec son numéro ; les autres sont conservées."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw))
    else:
        text = raw.decode("utf-8-sig", errors="replace")
        if not text.strip():
            return [], ["Le fichier est vide."]
        first = text.splitlines()[0]
        sep = ";" if first.count(";") > first.count(",") else ","
        df = pd.read_csv(io.StringIO(text), sep=sep, decimal="," if sep == ";" else ".")
    df.columns = [ALIASES.get(str(c).strip().lower(), str(c).strip().lower()) for c in df.columns]
    missing = {"date", "type"} - set(df.columns)
    if missing:
        return [], [f"Colonnes obligatoires absentes : {', '.join(sorted(missing))}."]
    good, errs = [], []
    for i, row in df.iterrows():
        tx = {k: (None if (isinstance(v, float) and np.isnan(v)) else v) for k, v in row.to_dict().items()}
        tx["type"] = str(tx.get("type") or "").strip().lower()
        e = validate(tx, base)
        if e:
            errs.append(f"Ligne {i + 2} : " + " ".join(e))
        else:
            good.append(normalize(tx, base))
    return good, errs


def rebalance(positions: pd.DataFrame, cash: float, prices: pd.Series, target: pd.Series, fee_rate: float,
              fee_fixed: float = 0.0, next_contribution: float = 0.0, allow_sell: bool = False) -> dict:
    """Ordres (parts entières) pour se rapprocher de la cible.
    Sans vente (par défaut) : seuls les liquidités et le prochain versement sont utilisés.
    Avec vente : ventes des titres en excès puis achats. Si un prix manque pour un titre concerné,
    l'analyse est bloquée (pas de renormalisation silencieuse)."""
    tick = sorted(set(target.index) | set(positions.index))
    px = prices.reindex(tick)
    missing = [t for t in tick if pd.isna(px.get(t))]
    if missing:
        return {"bloque": True, "manquants": missing, "ordres": pd.DataFrame()}
    held = positions["quantite"].reindex(tick).fillna(0.0) if not positions.empty else pd.Series(0.0, index=tick)
    tgt = target.reindex(tick).fillna(0.0)
    value_now = float((held * px).sum())
    budget = cash + next_contribution
    total = value_now + budget
    want = tgt * total
    orders = pd.Series(0.0, index=tick)
    if allow_sell:
        excess = (held * px - want).clip(lower=0)
        sell = np.floor(excess / px)
        orders -= sell
        budget += float((sell * px).sum() * (1 - fee_rate)) - fee_fixed * int((sell > 0).sum())
    cur = (held + orders) * px
    for _ in range(10_000):
        gap = want - cur
        cost = px * (1 + fee_rate) + np.where(orders > 0, 0.0, fee_fixed)
        ok = (gap >= px * 0.5) & (cost <= budget + 1e-9)
        if not ok.any():
            break
        t = (gap / want.replace(0, np.nan)).where(ok).idxmax()
        orders[t] += 1
        cur[t] += px[t]
        budget -= float(cost[t])
    after = (held + orders) * px
    total_after = float(after.sum()) + budget
    df = pd.DataFrame({"Détenu": held, "Ordre": orders, "Prix indicatif": px, "Montant": orders * px,
                       "Poids cible": tgt, "Poids actuel": held * px / total if total > 0 else 0.0,
                       "Poids après": after / total_after if total_after > 0 else 0.0})
    return {"bloque": False, "manquants": [], "ordres": df, "liquidites_restantes": budget,
            "frais_estimes": float((orders.abs() * px).sum() * fee_rate + fee_fixed * int((orders != 0).sum()))}


def today_str() -> str:
    return date.today().isoformat()
