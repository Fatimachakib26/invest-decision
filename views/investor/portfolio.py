"""Portefeuille réel : journal de transactions, positions, performances, rééquilibrage.
Distinct de la simulation du plan cible."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, load_market, money, page_header, pct
from core.investor import transactions as T
from core.investor.accounts import Accounts
from core.investor.markets import MARKETS

page_header("Portefeuille réel", "Vos opérations réelles : positions, liquidités, performances.", "Mon portefeuille")
st.caption("Ces chiffres viennent uniquement des opérations que vous saisissez. Ils ne sont jamais mélangés avec "
           "la simulation de votre plan.")
user = st.session_state.get("user")
acc = Accounts()
inv = st.session_state.get("inv", {})
MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
code, base = MKT[st.segmented_control("Marché et devise du portefeuille", list(MKT), default=default,
                                      key="pf_mkt") or default]


def load_tx() -> list[dict]:
    return acc.transactions(user) if user else st.session_state.setdefault("guest_tx", [])


def save_tx(txs: list[dict]) -> None:
    if user:
        acc.set_transactions(user, txs)
    else:
        st.session_state["guest_tx"] = txs


if not user:
    st.info("Mode invité : le journal n'est conservé que pendant cette session. Créez un compte pour l'enregistrer.",
            icon="💾")
txs = [t for t in load_tx() if t.get("devise_portefeuille", base) == base]
d = load_market(code, base)
m = MARKETS[code]
prices = d["prix"] if d is not None else pd.DataFrame()
last = prices.iloc[-1] if len(prices) else pd.Series(dtype=float)
manual = st.session_state.setdefault("manual_px", {})
last = pd.concat([last, pd.Series(manual, dtype=float)])
last = last[~last.index.duplicated(keep="last")]
ledger = T.build(txs, base)
val = T.valuation(ledger, last)

tab_sum, tab_add, tab_imp, tab_log, tab_reb = st.tabs(["Synthèse", "Ajouter une opération", "Importer",
                                                       "Journal", "Rééquilibrage"])
with tab_sum:
    if not txs:
        st.info("Aucune opération. Commencez par un versement, puis vos achats (onglet « Ajouter une opération »), "
                "ou importez un fichier.")
    else:
        for a in ledger.alertes:
            st.warning(a, icon="⚠️")
        c = st.columns(4)
        c[0].metric("Valeur actuelle", money(val["valeur"], base) if val["valeur"] is not None else "incomplète")
        c[1].metric("Liquidités", money(ledger.liquidites, base))
        c[2].metric("Apports nets (versements − retraits)", money(ledger.apports, base))
        c[3].metric("Gain ou perte net d'apports",
                    money(val["valeur"] - ledger.apports, base) if val["valeur"] is not None else "—")
        c = st.columns(4)
        c[0].metric("Plus-values latentes" + (" (titres cotés seulement)" if val["manquants"] else ""),
                    money(val["latent"], base))
        c[1].metric("Plus-values réalisées", money(ledger.realise, base))
        c[2].metric("Dividendes reçus", money(ledger.dividendes, base))
        c[3].metric("Frais payés", money(ledger.frais, base))
        if val["manquants"]:
            st.warning(f"Pas de cours pour : {', '.join(val['manquants'])}. La valeur totale n'est pas calculée "
                       "(aucune estimation inventée). Saisissez un prix manuel ci-dessous.", icon="🕳️")
            with st.form("manual"):
                cols = st.columns(min(4, len(val["manquants"])))
                newp = {t: cols[i % len(cols)].number_input(f"Prix de {t} ({base})", min_value=0.0, value=None,
                                                             format="%.4f") for i, t in enumerate(val["manquants"])}
                if st.form_submit_button("Utiliser ces prix"):
                    manual.update({t: v for t, v in newp.items() if v})
                    st.rerun()
        series = T.daily_values(ledger, txs, prices) if len(prices) else None
        tw = T.twr(series, ledger.flux_externes) if series is not None else None
        xr = (T.xirr(T.investor_flows(ledger, val["valeur"], prices.index[-1]))
              if val["valeur"] is not None and len(prices) else None)
        p1, p2 = st.columns(2)
        p1.metric("Performance pondérée par le temps (TWR)", pct(tw, 2, True) if tw is not None else "non calculable",
                  help="Neutralise l'effet des versements et retraits : mesure la qualité des placements.")
        p2.metric("Rendement annualisé de votre argent (XIRR)", pct(xr, 2, True) if xr is not None else "non calculable",
                  help="Tient compte du moment de chaque versement et retrait.")
        if tw is None or xr is None:
            st.caption("Performance non calculable : cours manquants sur la période, durée trop courte ou flux "
                       "insuffisants.")
        if series is not None:
            st.line_chart(series, height=260)
        pos = val["positions"]
        if not pos.empty:
            names = {a.ticker: a.nom for a in m.assets}
            st.dataframe(pd.DataFrame({
                "Placement": [f"{names.get(t, t)} ({t})" for t in pos.index],
                "Quantité": pos["quantite"].map(lambda q: f"{q:g}").values,
                "Coût moyen": pos["cout_moyen"].map(lambda v: money(v, base, 2)).values,
                "Dernier cours": [money(v, base, 2) if pd.notna(v) else "—" for v in pos["prix"]],
                "Valeur": [money(v, base) if pd.notna(v) else "—" for v in pos["valeur"]],
                "Latent": [money(v, base) if pd.notna(v) else "—" for v in pos["latent"]],
                "Poids": [pct(v) if pd.notna(v) else "—" for v in pos["poids"]]}), hide_index=True, width="stretch")
            if len(prices):
                st.caption(f"Cours de clôture du {prices.index[-1]:%d/%m/%Y} (Yahoo Finance, données quotidiennes, pas du "
                           "temps réel)" + (" — données fictives (mode démo)." if st.session_state.get("demo") else "."))

with tab_add:
    with st.form("add_tx", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        t = c1.selectbox("Type", list(T.TYPES), format_func=T.TYPES.get)
        dt = c2.date_input("Date", format="DD/MM/YYYY")
        tk = c3.text_input("Code du placement (achat, vente, dividende, division)", placeholder="ex. SPY, IAM.MA")
        c4, c5, c6, c7 = st.columns(4)
        q = c4.number_input("Quantité", min_value=0.0, step=1.0, format="%.4f")
        px = c5.number_input("Prix d'exécution", min_value=0.0, step=1.0, format="%.4f")
        fee = c6.number_input("Frais", min_value=0.0, step=1.0, format="%.2f")
        amt = c7.number_input("Montant (versement, retrait, dividende, frais)", min_value=0.0, step=100.0, format="%.2f")
        c8, c9, c10 = st.columns(3)
        ccy = c8.text_input("Devise de l'opération", value=base)
        rate = c9.number_input(f"Taux vers {base} (si autre devise)", min_value=0.0, value=1.0, format="%.6f")
        ratio = c10.number_input("Ratio de division (ex. 2)", min_value=0.0, value=0.0, step=1.0)
        note = st.text_input("Note (facultatif)")
        if st.form_submit_button("Enregistrer l'opération", type="primary"):
            tx = {"date": dt, "type": t, "ticker": tk, "quantite": q, "prix": px, "frais": fee, "montant": amt,
                  "devise": ccy.strip().upper() or base, "taux": rate, "ratio": ratio, "note": note}
            errs = T.validate(tx, base)
            if errs:
                for e in errs:
                    st.error(e)
            else:
                save_tx(load_tx() + [dict(T.normalize(tx, base), devise_portefeuille=base)])
                st.success("Opération enregistrée.")
                st.rerun()

with tab_imp:
    st.markdown("Fichier **CSV** (séparateur `,` ou `;`) ou **Excel**. Colonnes : `date`, `type` "
                f"({', '.join(T.TYPES)}), et selon le type `ticker`, `quantite`, `prix`, `frais`, `montant`, "
                "`devise`, `taux`, `ratio`, `note`.")
    st.download_button("Télécharger un modèle CSV",
                       "date;type;ticker;quantite;prix;frais;montant;devise;taux\n"
                       f"2025-01-02;versement;;;;;10000;{base};\n2025-01-03;achat;SPY;2;500;5;;{base};\n",
                       file_name="modele_transactions.csv", mime="text/csv")
    up = st.file_uploader("Fichier d'opérations", type=["csv", "xlsx", "xls"])
    if up is not None:
        try:
            good, errs = T.parse_import(up.getvalue(), up.name, base)
        except Exception as exc:
            good, errs = [], [f"Fichier illisible : {exc}"]
        for e in errs[:20]:
            st.error(e)
        if good:
            st.success(f"{len(good)} opération(s) valide(s)" + (f", {len(errs)} rejetée(s)." if errs else "."))
            st.dataframe(pd.DataFrame(good)[T.COLUMNS], hide_index=True, width="stretch")
            if st.button("Ajouter ces opérations au journal", type="primary"):
                save_tx(load_tx() + [dict(g, devise_portefeuille=base) for g in good])
                st.success("Import terminé.")
                st.rerun()

with tab_log:
    if txs:
        df = pd.DataFrame(txs).sort_values("date", ascending=False)
        df["type"] = df["type"].map(T.TYPES)
        st.dataframe(df[["date", "type", "ticker", "quantite", "prix", "frais", "montant", "devise", "taux", "note"]],
                     hide_index=True, width="stretch")
        st.download_button("Exporter le journal (CSV)", pd.DataFrame(txs).to_csv(index=False, sep=";"),
                           file_name="journal_transactions.csv", mime="text/csv")
        pick = st.selectbox("Supprimer une opération", [t["id"] for t in txs],
                            format_func=lambda i: next(f"{t['date']} · {T.TYPES[t['type']]} · {t.get('ticker') or ''} "
                                                       f"{t.get('quantite') or t.get('montant')}" for t in txs if t["id"] == i))
        if st.button("Supprimer"):
            save_tx([t for t in load_tx() if t.get("id") != pick])
            st.rerun()
    else:
        st.info("Journal vide.")

with tab_reb:
    plans = [p for p in (acc.plans(user) if user else []) if p.get("devise") == base]
    if not plans:
        st.info("Le rééquilibrage compare vos positions à la répartition d'un plan enregistré dans cette devise.")
    elif not txs:
        st.info("Ajoutez vos opérations pour comparer le portefeuille réel au plan.")
    else:
        plan = plans[-1]
        target = pd.Series(plan["poids"], dtype=float)
        f = plan.get("frais_num", {})
        c1, c2, c3 = st.columns(3)
        allow_sell = c1.toggle("Autoriser les ventes", value=False,
                               help="Sans vente : seuls les liquidités et le prochain versement sont utilisés.")
        contrib = c2.number_input(f"Prochain versement ({base})", 0.0, value=float(plan.get("mensuel", 0.0)),
                                  step=100.0, format="%.0f")
        fixed = c3.number_input(f"Frais fixes par ordre ({base})", 0.0, value=0.0, step=1.0)
        r = T.rebalance(ledger.positions, ledger.liquidites, last, target, float(f.get("entree", f.get("achat", 0.0))),
                        fixed, contrib, allow_sell)
        if r["bloque"]:
            st.error(f"Analyse impossible : pas de cours pour {', '.join(r['manquants'])}. Aucune répartition n'est "
                     "estimée sans prix (saisissez un prix manuel dans « Synthèse »).")
        else:
            o = r["ordres"]
            st.dataframe(pd.DataFrame({
                "Placement": o.index, "Détenu": o["Détenu"].map(lambda v: f"{v:g}").values,
                "Ordre envisagé": o["Ordre"].map(lambda v: f"{v:+g}" if v else "—").values,
                "Prix indicatif": o["Prix indicatif"].map(lambda v: money(v, base, 2)).values,
                "Poids actuel": o["Poids actuel"].map(pct).values, "Poids cible": o["Poids cible"].map(pct).values,
                "Poids après": o["Poids après"].map(pct).values}), hide_index=True, width="stretch")
            st.caption(f"Frais estimés : {money(r['frais_estimes'], base)} · liquidités restantes : "
                       f"{money(r['liquidites_restantes'], base)}. Ordres indicatifs à confirmer auprès de votre "
                       "intermédiaire ; aucun ordre n'est passé.")
disclaimer()
