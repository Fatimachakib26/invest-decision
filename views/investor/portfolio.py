"""Mes achats : ce que la personne a vraiment acheté, ce que cela vaut et son rendement.
Distinct de la simulation du plan."""
from __future__ import annotations

from datetime import date
from uuid import uuid4

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.investor_ui import (
    disclaimer,
    load_market,
    money,
    page_header,
    pct,
    sources_text,
)
from components.simple_ui import figures, reading
from core.investor import transactions as T
from core.investor.accounts import Accounts
from core.investor.markets import MARKETS
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Mes achats", "Notez ce que vous avez vraiment acheté : l'application calcule votre rendement.")
user = st.session_state.get("user")
acc = Accounts()
inv = st.session_state.get("inv", {})
MKT = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "En dirhams")
PAIR = "-v"                                 # identifiant du versement créé avec un achat
code, base = MKT[st.segmented_control("Montants", list(MKT), default=default, key="pf_mkt") or default]


def load_tx() -> list[dict]:
    return acc.transactions(user) if user else st.session_state.setdefault("guest_tx", [])


def add_tx(txs: list[dict]) -> None:
    txs = [dict(t, devise_portefeuille=base) for t in txs]
    if user:
        acc.add_transactions(user, txs)
    else:
        st.session_state["guest_tx"] = load_tx() + txs


def drop_tx(tx_id: str) -> None:
    """Supprime une opération et, pour un achat noté ici, le versement qui l'accompagne."""
    ids = {tx_id, tx_id + PAIR}
    if user:
        for i in ids:
            acc.delete_transaction(user, i)
    else:
        st.session_state["guest_tx"] = [t for t in load_tx() if t.get("id") not in ids]


def price_on(ticker: str, day: date) -> float:
    """Cours de fermeture du jour choisi, ou du dernier jour de bourse avant lui."""
    s = prices[ticker].dropna().loc[:pd.Timestamp(day)]
    return float(round(s.iloc[-1] if len(s) else last[ticker], 2))


def flash(where: str) -> None:
    if st.session_state.get("flash_pf", ("",))[0] == where:
        st.success(st.session_state.pop("flash_pf")[1], icon=":material/check_circle:")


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


def ops_table(rows: list[dict]) -> None:
    """Opérations, de la plus récente à la plus ancienne, sans colonne ni case inutile."""
    cols = {"date": "Date", "type": "Opération", "ticker": "Placement", "quantite": "Parts", "prix": "Prix d'une part",
            "frais": "Frais", "montant": "Montant", "devise": "Monnaie", "ratio": "Nouvelles parts pour une", "note": "Note"}
    df = pd.DataFrame(rows).reindex(columns=list(cols)).sort_values("date", ascending=False)
    df["type"], df["date"] = df["type"].map(T.TYPES), pd.to_datetime(df["date"])
    df["ticker"] = [names_of.get(t, t) if isinstance(t, str) else "" for t in df["ticker"]]
    df["note"] = df["note"].fillna("")
    for c_ in ("quantite", "prix", "frais", "montant", "ratio"):
        df[c_] = [f"{v:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",") if v and v == v else "" for v in df[c_]]
    df = df[[c_ for c_ in cols if (df[c_] != "").any()]]
    st.dataframe(df.rename(columns=cols), hide_index=True, width="stretch",
                 column_config={"Date": st.column_config.DateColumn(format="DD/MM/YYYY")})
tab_sum, tab_buy, tab_log, tab_reb, tab_add, tab_imp = st.tabs(["Mon rendement", "Noter un achat", "Historique", "Que racheter ?",
                                                                "Vente, dividende, retrait", "Importer un fichier"])
with tab_buy:
    listed = [t for t in names_of if t in prices.columns]
    if not listed:
        st.info("Les cours sont indisponibles : utilisez l'onglet « Vente, dividende, retrait ».")
    else:
        t_buy = st.selectbox("Qu'avez-vous acheté ?", listed, format_func=lambda t: f"{names_of[t]} ({t})")
        b1, b2, b3 = st.columns(3)
        d_buy = b1.date_input("Quand ?", format="DD/MM/YYYY", max_value="today") or date.today()
        q_buy = b2.number_input("Combien de parts ?", min_value=0.0, value=1.0, step=1.0, format="%g")
        p_buy = b3.number_input(f"Prix d'une part, frais compris ({base})", min_value=0.0, value=price_on(t_buy, d_buy), format="%.2f",
                                key=f"px_{t_buy}_{d_buy}", help="Le prix du marché ce jour-là est proposé. Remplacez-le par ce que vous avez vraiment payé.")
        st.markdown(f"Capital investi : **{money(q_buy * p_buy, base)}**")
        if st.button("Enregistrer cet achat", type="primary", key="buy_save"):
            # L'argent vient du compte bancaire : un versement du même montant accompagne l'achat
            ref = uuid4().hex[:12]
            pair = [{"id": ref + PAIR, "date": d_buy, "type": "versement", "montant": q_buy * p_buy, "devise": base},
                    {"id": ref, "date": d_buy, "type": "achat", "ticker": t_buy, "quantite": q_buy, "prix": p_buy, "devise": base}]
            errs = [e for x in pair for e in T.validate(x, base)]
            if errs:
                st.error("Indiquez un nombre de parts et un prix supérieurs à zéro.")
            else:
                add_tx([T.normalize(x, base) for x in pair])
                st.session_state["flash_pf"] = ("buy", f"Achat enregistré : {names_of[t_buy]}, {money(q_buy * p_buy, base)}. "
                                                       "Votre rendement est dans le premier onglet.")
                st.rerun()
        flash("buy")
with tab_sum:
    if not txs:
        st.info("Aucun achat noté pour le moment : ouvrez l'onglet « Noter un achat ».")
    else:
        for a in ledger.alertes:
            st.warning(a, icon=":material/warning:")
        known = val["valeur"] is not None
        gain = val["valeur"] - ledger.apports if known else None
        figures([("Capital investi", money(ledger.apports, base), f"valeur : {money(val['valeur'], base)}" if known else "valeur incomplète"),
                 ("Gain", money(gain, base) if known else "—", "frais compris"),
                 ("Rendement (ROI)", pct(gain / ledger.apports, 1, True) if known and ledger.apports > 0 else "—", "depuis vos achats")])
        if val["manquants"]:
            st.warning(f"Nous n'avons pas le prix de : {', '.join(val['manquants'])}. Écrivez-le ci-dessous pour voir votre rendement.",
                       icon=":material/info:")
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
            shown = series.dropna()
            fig = go.Figure(go.Scatter(x=shown.index, y=shown, mode="lines", line=dict(color="#E3C17A", width=3),
                                       hovertemplate="%{x|%d/%m/%Y} : <b>%{y:,.0f} " + base + "</b><extra></extra>"))
            fig.update_layout(height=260, margin=dict(l=0, r=8, t=10, b=0), xaxis=dict(showgrid=False, nticks=6),
                              yaxis=dict(ticksuffix=f" {base}", tickformat=",.0f", nticks=4))
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="pf_curve")
            reading("la ligne montre la valeur de vos placements jour après jour. Elle monte aussi quand vous ajoutez de l'argent.")
        pos = val["positions"]
        if not pos.empty:
            names = names_of
            st.dataframe(pd.DataFrame({
                "Placement": [f"{names.get(t, t)} ({t})" for t in pos.index],
                "Parts": pos["quantite"].map(lambda q: f"{q:g}").values,
                "Prix payé par part": pos["cout_moyen"].map(lambda v: money(v, base, 2)).values,
                "Prix aujourd'hui": [money(v, base, 2) if pd.notna(v) else "—" for v in pos["prix"]],
                "Valeur": [money(v, base) if pd.notna(v) else "—" for v in pos["valeur"]],
                "Gain ou perte": [money(v, base) if pd.notna(v) else "—" for v in pos["latent"]],
                "Rendement (ROI)": [pct(g / (n * k), 1, True) if pd.notna(g) and n * k > 0 else "—"
                                    for g, n, k in zip(pos["latent"], pos["quantite"], pos["cout_moyen"])],
                "Place dans le total": [pct(v, 0) if pd.notna(v) else "—" for v in pos["poids"]]}), hide_index=True, width="stretch")
            if len(prices):
                st.caption(f"Prix du {prices.index[-1]:%d/%m/%Y} à la fermeture ({sources_text(d, st.session_state.get('demo'))}).")

        with st.expander("Pour les experts : dividendes, frais, TWR et XIRR", icon=":material/calculate:"):
            c = st.columns(3)
            c[0].metric("Argent non placé", money(ledger.liquidites, base))
            c[1].metric("Gains déjà encaissés", money(ledger.realise + ledger.dividendes, base),
                        help="Ventes gagnantes et dividendes reçus.")
            c[2].metric("Frais payés", money(ledger.frais, base))
            p1, p2 = st.columns(2)
            p1.metric("Rendement des placements (TWR)", pct(tw, 2, True) if tw is not None else "trop tôt",
                      help="Neutralise l'effet des versements et retraits : mesure la qualité des placements.")
            p2.metric("Rendement par an de votre argent (XIRR)", pct(xr, 2, True) if xr is not None else "trop tôt",
                      help="Tient compte du moment de chaque versement et retrait.")

with tab_add:
    flash("add")
    with st.form("add_tx", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        t = c1.selectbox("Que s'est-il passé ?", list(T.TYPES), index=list(T.TYPES).index("vente"), format_func=T.TYPES.get)
        dt = c2.date_input("Date", format="DD/MM/YYYY")
        tk = c3.text_input("Code du placement", placeholder="ex. SPY, IAM.MA", help="Pour un achat, une vente, un dividende ou une division.")
        c4, c5, c6, c7 = st.columns(4)
        q = c4.number_input("Nombre de parts", min_value=0.0, step=1.0, format="%.4f")
        px = c5.number_input("Prix d'une part", min_value=0.0, step=1.0, format="%.4f")
        fee = c6.number_input("Frais", min_value=0.0, step=1.0, format="%.2f")
        amt = c7.number_input("Montant total", min_value=0.0,
                              help="Pour un versement, un retrait, un dividende ou des frais.", step=100.0, format="%.2f")
        c8, c9, c10 = st.columns(3)
        ccy = c8.text_input("Monnaie", value=base)
        rate = c9.number_input(f"Valeur d'une unité en {base}", min_value=0.0, help="À remplir seulement si la monnaie est différente.", value=1.0, format="%.6f")
        ratio = c10.number_input("Division : nouvelles parts pour une", min_value=0.0, help="Exemple : 2 si chaque part est devenue deux parts.", value=0.0, step=1.0)
        note = st.text_input("Note (facultatif)")
        if st.form_submit_button("Enregistrer", type="primary"):
            tx = {"date": dt, "type": t, "ticker": tk, "quantite": q, "prix": px, "frais": fee, "montant": amt,
                  "devise": ccy.strip().upper() or base, "taux": rate, "ratio": ratio, "note": note}
            errs = T.validate(tx, base)
            if errs:
                for e in errs:
                    st.error(e)
            else:
                add_tx([T.normalize(tx, base)])
                st.session_state["flash_pf"] = ("add", "Enregistré.")
                st.rerun()

with tab_imp:
    flash("imp")
    st.markdown("Pour ajouter beaucoup d'achats d'un coup : téléchargez le modèle, remplissez-le dans Excel, puis déposez-le ici.")
    with st.expander("Colonnes acceptées"):
        st.markdown("Fichier **Excel** ou **CSV** (séparateur `,` ou `;`). Colonnes : `date`, `type` "
                    f"({', '.join(T.TYPES)}), et selon le type `ticker`, `quantite`, `prix`, `frais`, `montant`, "
                    "`devise`, `taux`, `ratio`, `note`.")
    st.download_button("Télécharger le modèle",
                       "date;type;ticker;quantite;prix;frais;montant;devise;taux\n"
                       f"2025-01-02;versement;;;;;10000;{base};\n2025-01-03;achat;SPY;2;500;5;;{base};\n",
                       file_name="modele_transactions.csv", mime="text/csv")
    turn = st.session_state.setdefault("imp_turn", 0)           # champ vidé après l'ajout : pas de doublon
    up = st.file_uploader("Votre fichier", type=["csv", "xlsx", "xls"], key=f"imp_{turn}")
    if up is not None:
        try:
            good, errs = T.parse_import(up.getvalue(), up.name, base)
        except Exception as exc:
            good, errs = [], [f"Fichier illisible : {exc}"]
        for e in errs[:20]:
            st.error(e)
        if good:
            st.success(f"{len(good)} opération(s) valide(s)" + (f", {len(errs)} rejetée(s)." if errs else "."))
            ops_table(good)
            if st.button("Ajouter à mes achats", type="primary"):
                add_tx(good)
                st.session_state["flash_pf"] = ("imp", f"{len(good)} opération(s) ajoutée(s).")
                st.session_state["imp_turn"] = turn + 1
                st.rerun()

with tab_log:
    flash("log")
    if txs:
        ops_table(txs)
        st.download_button("Télécharger l'historique", pd.DataFrame(txs).to_csv(index=False, sep=";"),
                           file_name="journal_transactions.csv", mime="text/csv")
        own = {t["id"] for t in txs}
        left = [t for t in txs if not (t["id"].endswith(PAIR) and t["id"].removesuffix(PAIR) in own)]
        day = lambda t: f"{t['date'][8:10]}/{t['date'][5:7]}/{t['date'][:4]}"
        what = lambda t: f"{t['quantite']:g} × {names_of.get(t['ticker'], t['ticker'])}" if t.get("ticker") else money(t["montant"], base)
        pick = st.selectbox("Supprimer une opération", range(len(left)), format_func=lambda i: f"{i + 1}. {day(left[i])} · "
                            f"{T.TYPES[left[i]['type']]} · {what(left[i])}")
        if st.button("Supprimer", key="tx_drop", help="Pour un achat, le versement noté en même temps est supprimé aussi."):
            drop_tx(left[pick]["id"])
            st.session_state["flash_pf"] = ("log", "Opération supprimée.")
            st.rerun()
    else:
        st.info("Rien n'est encore noté.")

with tab_reb:
    plans = [p for p in (acc.plans(user) if user else []) if p.get("devise") == base]
    if not plans:
        st.info("Enregistrez d'abord un plan : nous vous dirons quoi acheter pour vous en rapprocher.")
        st.page_link("views/investor/plan.py", label="Faire mon plan", icon=":material/flag:")
    elif not txs:
        st.info("Notez d'abord un achat : nous le comparerons à votre plan.")
    else:
        plan = plans[-1]
        target = pd.Series(plan["poids"], dtype=float)
        f = plan.get("frais_num", {})
        c1, c2, c3 = st.columns(3)
        allow_sell = c1.toggle("Accepter de vendre", value=False,
                               help="Sinon, seuls votre argent non placé et votre prochain versement sont utilisés.")
        contrib = c2.number_input(f"Prochain versement ({base})", 0.0, value=float(plan.get("mensuel", 0.0)),
                                  step=100.0, format="%.0f")
        fixed = c3.number_input(f"Frais fixes par achat ({base})", 0.0, value=0.0, step=1.0)
        r = T.rebalance(ledger.positions, ledger.liquidites, last, target, float(f.get("entree", f.get("achat", 0.0))),
                        fixed, contrib, allow_sell)
        if r["bloque"]:
            st.error(f"Il manque le prix de {', '.join(r['manquants'])}. Écrivez-le dans l'onglet « Mon rendement ».")
        else:
            o = r["ordres"]
            st.dataframe(pd.DataFrame({
                "Placement": [names_of.get(t, t) for t in o.index], "Parts que vous avez": o["Détenu"].map(lambda v: f"{v:g}").values,
                "À acheter (+) ou vendre (−)": o["Ordre"].map(lambda v: f"{v:+g}".replace("-", "−") if v else "rien").values,
                "Prix d'une part": o["Prix indicatif"].map(lambda v: money(v, base, 2)).values,
                "Place aujourd'hui": o["Poids actuel"].map(lambda v: pct(v, 0)).values,
                "Place prévue": o["Poids cible"].map(lambda v: pct(v, 0)).values,
                "Place après": o["Poids après"].map(lambda v: pct(v, 0)).values}), hide_index=True, width="stretch")
            st.caption(f"Frais estimés : {money(r['frais_estimes'], base)} · argent restant : "
                       f"{money(r['liquidites_restantes'], base)}. L'application n'achète rien : montrez cette liste à votre banque.")
disclaimer()
