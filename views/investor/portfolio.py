"""Portefeuille réel : journal de transactions, positions, performances, rééquilibrage.
Distinct de la simulation du plan cible."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.investor_ui import (
    disclaimer,
    load_market,
    money,
    page_header,
    pct,
    sources_text,
)
from core.investor import transactions as T
from core.investor.accounts import Accounts
from core.investor.markets import MARKETS
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Mes achats réels", "Notez ce que vous avez vraiment acheté pour suivre votre argent.")
user = st.session_state.get("user")
acc = Accounts()
inv = st.session_state.get("inv", {})
MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
code, base = MKT[st.segmented_control("Marché et devise du portefeuille", list(MKT), default=default,
                                      key="pf_mkt") or default]


def load_tx() -> list[dict]:
    return acc.transactions(user) if user else st.session_state.setdefault("guest_tx", [])


def add_tx(txs: list[dict]) -> None:
    txs = [dict(t, devise_portefeuille=base) for t in txs]
    if user:
        acc.add_transactions(user, txs)
    else:
        st.session_state["guest_tx"] = load_tx() + txs


def drop_tx(tx_id: str) -> None:
    if user:
        acc.delete_transaction(user, tx_id)
    else:
        st.session_state["guest_tx"] = [t for t in load_tx() if t.get("id") != tx_id]


if not user:
    st.info("Sans compte, vos achats sont oubliés quand vous fermez la page.", icon=":material/save:")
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

names_of = {a.ticker: SIMPLE_NAMES.get(a.ticker, a.nom) for a in m.assets}
tab_sum, tab_buy, tab_log, tab_reb, tab_add, tab_imp = st.tabs(["Synthèse", "Noter un achat", "Journal", "Rééquilibrage",
                                                                "Autre opération", "Importer un fichier"])
with tab_buy:
    listed = [t for t in names_of if t in prices.columns]
    if not listed:
        st.info("Les cours sont indisponibles : utilisez « Autre opération ».")
    else:
        t_buy = st.selectbox("Qu'avez-vous acheté ?", listed, format_func=lambda t: f"{names_of[t]} ({t})")
        with st.form("buy", border=False):
            b1, b2, b3 = st.columns(3)
            d_buy = b1.date_input("Quand ?", format="DD/MM/YYYY", max_value="today")
            q_buy = b2.number_input("Combien de parts ?", min_value=0.0, value=1.0, step=1.0, format="%g")
            p_buy = b3.number_input(f"Prix d'une part, frais compris ({base})", min_value=0.0,
                                    value=float(round(last[t_buy], 2)), format="%.2f", key=f"px_{t_buy}")
            if st.form_submit_button("Enregistrer cet achat", type="primary"):
                # L'argent vient du compte bancaire : un versement du même montant accompagne l'achat
                pair = [{"date": d_buy, "type": "versement", "montant": q_buy * p_buy, "devise": base},
                        {"date": d_buy, "type": "achat", "ticker": t_buy, "quantite": q_buy, "prix": p_buy, "devise": base}]
                errs = [e for x in pair for e in T.validate(x, base)]
                if errs:
                    st.error("Indiquez un nombre de parts et un prix supérieurs à zéro.")
                else:
                    add_tx([T.normalize(x, base) for x in pair])
                    st.session_state["flash_pf"] = "Achat enregistré."
                    st.rerun()
if st.session_state.get("flash_pf"):
    st.toast(st.session_state.pop("flash_pf"), icon=":material/check_circle:")
with tab_sum:
    if not txs:
        st.info("Aucun achat noté pour le moment : ouvrez l'onglet « Noter un achat ».")
    else:
        for a in ledger.alertes:
            st.warning(a, icon=":material/warning:")
        c = st.columns(3)
        c[0].metric("Valeur aujourd'hui", money(val["valeur"], base) if val["valeur"] is not None else "incomplète")
        c[1].metric("Argent versé", money(ledger.apports, base))
        c[2].metric("Gain ou perte", money(val["valeur"] - ledger.apports, base) if val["valeur"] is not None else "—")
        if val["manquants"]:
            st.warning(f"Pas de cours pour : {', '.join(val['manquants'])}. La valeur totale n'est pas calculée "
                       "(aucune estimation inventée). Saisissez un prix manuel ci-dessous.", icon=":material/info:")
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
        if series is not None and series.notna().sum() > 1:
            st.line_chart(series, height=260)
        pos = val["positions"]
        if not pos.empty:
            names = names_of
            st.dataframe(pd.DataFrame({
                "Placement": [f"{names.get(t, t)} ({t})" for t in pos.index],
                "Quantité": pos["quantite"].map(lambda q: f"{q:g}").values,
                "Coût moyen": pos["cout_moyen"].map(lambda v: money(v, base, 2)).values,
                "Dernier cours": [money(v, base, 2) if pd.notna(v) else "—" for v in pos["prix"]],
                "Valeur": [money(v, base) if pd.notna(v) else "—" for v in pos["valeur"]],
                "Latent": [money(v, base) if pd.notna(v) else "—" for v in pos["latent"]],
                "Poids": [pct(v) if pd.notna(v) else "—" for v in pos["poids"]]}), hide_index=True, width="stretch")
            if len(prices):
                st.caption(f"Cours de clôture du {prices.index[-1]:%d/%m/%Y} ({sources_text(d, st.session_state.get('demo'))}, "
                           "données quotidiennes, pas du temps réel).")

        with st.expander("Plus de chiffres"):
            c = st.columns(3)
            c[0].metric("Argent non placé", money(ledger.liquidites, base))
            c[1].metric("Gains déjà encaissés", money(ledger.realise + ledger.dividendes, base),
                        help="Ventes gagnantes et dividendes reçus.")
            c[2].metric("Frais payés", money(ledger.frais, base))
            p1, p2 = st.columns(2)
            p1.metric("Performance des placements (TWR)", pct(tw, 2, True) if tw is not None else "trop tôt",
                      help="Neutralise l'effet des versements et retraits : mesure la qualité des placements.")
            p2.metric("Rendement annuel de votre argent (XIRR)", pct(xr, 2, True) if xr is not None else "trop tôt",
                      help="Tient compte du moment de chaque versement et retrait.")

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
                add_tx([T.normalize(tx, base)])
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
                add_tx(good)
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
            drop_tx(pick)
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
