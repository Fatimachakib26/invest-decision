"""Explorer les placements : recherche, filtres, fiches détaillées, liste de surveillance, imports vérifiés."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, load_market, page_header, pct
from core.investor import providers as P
from core.investor.accounts import Accounts
from core.investor.insights import SECTORS, risk_level
from core.investor.markets import CLASSES, MARKETS
from core.investor.opportunity import market_note

page_header("Placements", "Rechercher, filtrer et comparer. Les notes sont des outils de comparaison, "
            "jamais des ordres.", "2 · Découvrir les placements")
user = st.session_state.get("user")
acc = Accounts()
inv = st.session_state.get("inv", {})
residence = inv.get("residence", "MA")
MKT = {"Maroc · MAD": ("MA", "MAD"), "International · USD": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "Maroc · MAD")
code, ccy = MKT[st.segmented_control("Marché", list(MKT), default=default, key="ex_mkt") or default]
DEMO = bool(st.session_state.get("demo"))
st.caption("" + market_note(code, ccy, residence))
if DEMO:
    st.warning("**Mode démo : cours FICTIFS.** La qualité des données n'est pas notée.", icon=":material/science:")
m = MARKETS[code]
d = load_market(code, ccy)
prices = d["prix"] if d is not None else pd.DataFrame()
imported = st.session_state.setdefault("imported_series", {})      # ticker → (série, métadonnées)
catalog = st.session_state.setdefault("opcvm_catalog", [])


def watch() -> list[str]:
    return acc.watchlist(user) if user else st.session_state.setdefault("guest_watch", [])


def set_watch(items: list[str]) -> None:
    if user:
        acc.set_watchlist(user, items)
    else:
        st.session_state["guest_watch"] = sorted(set(items))


@st.cache_data(show_spinner=False, ttl=3600)
def metrics(px: pd.DataFrame) -> pd.DataFrame:
    r = px.pct_change()
    out = {}
    for t in px.columns:
        s, rt = px[t].dropna(), r[t].dropna()
        if len(rt) < 60:
            out[t] = {"vol": np.nan, "perf1": np.nan, "perf3": np.nan, "dd": np.nan}
            continue
        last3 = rt.iloc[-756:]
        out[t] = {"vol": float(last3.std() * np.sqrt(252)),
                  "perf1": float(s.iloc[-1] / s.iloc[-min(252, len(s))] - 1),
                  "perf3": float((s.iloc[-1] / s.iloc[-min(756, len(s))]) ** (252 / min(756, len(s))) - 1),
                  "dd": float((s / s.cummax() - 1).min())}
    return pd.DataFrame(out).T


records = P.market_records(m, prices if len(prices) else None, d.get("sources") if d else None, residence)
records += [P.AssetRecord(**meta) for _, meta in imported.values()]
records += [r for r in catalog]
met = metrics(prices) if len(prices) else pd.DataFrame()
for t, (s, _) in imported.items():
    met = pd.concat([met, metrics(s.to_frame(t))])
rows = []
for r in records:
    mt = met.loc[r.id] if r.id in met.index else pd.Series(dtype=float)
    series = prices[r.id] if r.id in prices.columns else (imported[r.id][0] if r.id in imported else pd.Series(dtype=float))
    q = P.data_quality(series)
    fees = r.caracteristiques.get("frais_gestion")
    rows.append({"id": r.id, "Nom": r.nom, "Type": r.type, "Classe": CLASSES.get(r.classe, r.classe), "Marché": r.marche,
                 "Devise": r.devise, "Secteur": SECTORS.get(r.id, "Diversifié" if r.type in ("ETF", "OPCVM") else "—"),
                 "Risque": risk_level(mt["vol"]) if pd.notna(mt.get("vol", np.nan)) else "inconnu",
                 "Volatilité": mt.get("vol", np.nan), "Perf. 1 an": mt.get("perf1", np.nan),
                 "Perf. 3 ans (par an)": mt.get("perf3", np.nan), "Pire baisse": mt.get("dd", np.nan),
                 "Liquidité": {"Action": "Quotidienne (bourse)", "ETF": "Quotidienne (bourse)", "Hypothèse": "—"}
                 .get(r.type, r.caracteristiques.get("liquidite") or "inconnue"),
                 "Frais": str(fees) if fees not in (None, "") else "non renseignés",
                 "Accès": P.ACCESS[r.acces], "Qualité des données": 0 if DEMO else q["score"], "Source": r.source, "Date": r.date})
df = pd.DataFrame(rows)

if st.session_state.pop("ex_tab_hint", None) and st.session_state.get("ex_pick"):
    st.info(f"**{st.session_state['ex_pick']}** est présélectionné : ouvrez l'onglet « Fiche détaillée ».", icon=":material/search:")
tab_s, tab_w, tab_f, tab_i = st.tabs(["Recherche", "Ma liste de surveillance", "Fiche détaillée", "Importer des données vérifiées"])
with tab_s:
    q = st.text_input("Rechercher (nom ou code)", placeholder="ex. or, SPY, obligations")
    with st.expander("Filtres", expanded=False):
        f1, f2, f3, f4 = st.columns(4)
        types = f1.multiselect("Type", sorted(df["Type"].unique()))
        classes = f2.multiselect("Classe", sorted(df["Classe"].unique()))
        devs = f3.multiselect("Devise", sorted(df["Devise"].unique()))
        acces = f4.multiselect("Accès", sorted(df["Accès"].unique()))
        g1, g2, g3, g4 = st.columns(4)
        risk = g1.multiselect("Risque", ["Faible", "Modéré", "Moyen", "Élevé", "Très élevé", "inconnu"])
        sect = g2.multiselect("Secteur", sorted(df["Secteur"].unique()))
        liq = g3.multiselect("Liquidité", sorted(df["Liquidité"].unique()))
        qmin = g4.slider("Qualité des données minimale", 0, 100, 0, step=10)
        fee_known = st.checkbox("Seulement les placements dont les frais sont renseignés")
    v = df.copy()
    if q:
        v = v[v["Nom"].str.contains(q, case=False) | v["id"].str.contains(q, case=False) | v["Classe"].str.contains(q, case=False)]
    for col, sel in [("Type", types), ("Classe", classes), ("Devise", devs), ("Accès", acces), ("Risque", risk),
                     ("Secteur", sect), ("Liquidité", liq)]:
        if sel:
            v = v[v[col].isin(sel)]
    v = v[v["Qualité des données"] >= qmin]
    if fee_known:
        v = v[v["Frais"] != "non renseignés"]
    st.caption(f"{len(v)} placement(s) sur {len(df)}. Risque = volatilité des 3 dernières années ; qualité des "
               "données = historique, trous, fraîcheur (information, pas une note de placement).")
    show = v.copy()
    for c_ in ["Volatilité", "Perf. 1 an", "Perf. 3 ans (par an)", "Pire baisse"]:
        show[c_] = show[c_].map(lambda x: pct(x) if pd.notna(x) else "—")
    st.dataframe(show.drop(columns=["Source", "Date"]), hide_index=True, width="stretch",
                 column_config={"Qualité des données": st.column_config.ProgressColumn(min_value=0, max_value=100,
                                                                                         format="%d")})
    add = st.multiselect("Ajouter à ma liste de surveillance", [i for i in v["id"] if i not in watch()])
    if add and st.button("Ajouter", type="primary"):
        set_watch(watch() + add)
        st.rerun()

with tab_w:
    w = [i for i in watch() if i in set(df["id"])]
    if not w:
        st.info("Liste vide. Ajoutez des placements depuis « Recherche ».")
    else:
        sub = df[df["id"].isin(w)].copy()
        for c_ in ["Volatilité", "Perf. 1 an", "Pire baisse"]:
            sub[c_] = sub[c_].map(lambda x: pct(x) if pd.notna(x) else "—")
        st.dataframe(sub[["id", "Nom", "Type", "Risque", "Volatilité", "Perf. 1 an", "Pire baisse", "Accès", "Date"]],
                     hide_index=True, width="stretch")
        rm = st.multiselect("Retirer", w)
        if rm and st.button("Retirer de la liste"):
            set_watch([i for i in watch() if i not in rm])
            st.rerun()
    if not user:
        st.caption("Invité : la liste n'est conservée que pendant la session.")

with tab_f:
    if st.session_state.get("ex_pick") not in list(df["id"]):
        st.session_state.pop("ex_pick", None)
    pick = st.selectbox("Placement", list(df["id"]), format_func=lambda i: f"{i} · {df.set_index('id').at[i, 'Nom']}",
                        key="ex_pick")
    rec = next(r for r in records if r.id == pick)
    row = df.set_index("id").loc[pick]
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown(f"### {rec.nom}\n`{rec.id}` · {rec.type} · {CLASSES.get(rec.classe, rec.classe)} · {rec.devise}")
        st.markdown(f"**Accès** : {P.ACCESS[rec.acces]}")
        note = P.exchange_control_note(residence, rec.devise, ccy)
        if note:
            st.caption("" + note)
        desc = rec.caracteristiques.get("description")
        if desc:
            st.write(desc)
        extra = {k: v_ for k, v_ in rec.caracteristiques.items() if k not in ("description",)}
        if extra:
            st.markdown("**Caractéristiques documentées**\n" + "\n".join(
                f"- {k} : {(pct(v_, 0) if k == 'plafond' else v_) if v_ not in (None, '') else 'non renseigné'}" for k, v_ in extra.items()))
        st.caption(f"Source : {rec.source} · dernière donnée ou vérification : {rec.date or 'inconnue'}")
    with c2:
        k1, k2 = st.columns(2)
        k1.metric("Risque", row["Risque"], help="Volatilité annuelle : " + (pct(row["Volatilité"]) if pd.notna(
            row["Volatilité"]) else "inconnue"))
        k2.metric("Pire baisse", pct(row["Pire baisse"]) if pd.notna(row["Pire baisse"]) else "—")
        k1.metric("Perf. 1 an", pct(row["Perf. 1 an"], 1, True) if pd.notna(row["Perf. 1 an"]) else "—")
        k2.metric("Qualité des données", "Fictives (démo)" if DEMO else "Calculée" if rec.type == "Hypothèse"
                  else f"{row['Qualité des données']}/100")
    series = prices[pick] if pick in prices.columns else (imported[pick][0] if pick in imported else None)
    if series is not None and series.notna().any():
        st.line_chart(series.dropna(), height=240)
        st.caption(P.data_quality(series)["texte"] + " · clôtures quotidiennes, pas du temps réel.")
    else:
        st.info("Pas de série de cours pour ce placement : importez des données vérifiées pour l'analyser.")

with tab_i:
    st.markdown("Aucune donnée n'est inventée : les placements absents de Yahoo Finance (actions de la Bourse de "
                "Casablanca, OPCVM marocains) s'ajoutent **uniquement** à partir de fichiers vérifiés, avec leur source.")
    st.markdown("**1. Cours d'un titre** (ex. export officiel de la Bourse de Casablanca) — colonnes `date`, `prix`")
    i1, i2, i3 = st.columns(3)
    tk = i1.text_input("Code du titre", placeholder="ex. IAM")
    src = i2.text_input("Source des données", placeholder="ex. Export casablanca-bourse.com du 18/12/2026")
    dev = i3.text_input("Devise", value="MAD")
    up = st.file_uploader("Fichier de cours (CSV ou Excel)", type=["csv", "xlsx", "xls"], key="px_up")
    if up is not None and tk and st.button("Importer les cours"):
        s, errs, meta = P.import_prices(up.getvalue(), up.name, tk, src, dev)
        for e in errs:
            st.error(e)
        if s is not None:
            imported[s.name] = (s, meta)
            st.session_state.setdefault("manual_px", {})[s.name] = float(s.iloc[-1])
            st.success(f"{len(s)} cours importés pour {s.name} (dernier : {s.index[-1]:%d/%m/%Y}).")
            st.rerun()
    st.markdown("**2. Catalogue d'OPCVM vérifiés** — colonnes obligatoires : "
                f"`{'`, `'.join(sorted(P.OPCVM_REQUIRED))}` ; facultatives : `{'`, `'.join(sorted(P.OPCVM_OPTIONAL))}`")
    st.download_button("Modèle de catalogue OPCVM", "code;nom;gestionnaire;categorie;devise;source;verifie_le;"
                       "frais_gestion;frais_entree;liquidite;isin;url\n", file_name="modele_opcvm.csv", mime="text/csv")
    up2 = st.file_uploader("Catalogue OPCVM (CSV ou Excel)", type=["csv", "xlsx", "xls"], key="opcvm_up")
    if up2 is not None and st.button("Importer le catalogue"):
        recs, errs = P.import_opcvm(up2.getvalue(), up2.name)
        for e in errs[:20]:
            st.error(e)
        if recs:
            catalog[:] = [c_ for c_ in catalog if c_.id not in {r.id for r in recs}] + recs
            st.success(f"{len(recs)} OPCVM ajouté(s).")
            st.rerun()
    st.markdown("**Données de référence utilisées**")
    st.dataframe(pd.DataFrame([{"Donnée": r.nom, "Valeur": pct(r.valeur, 2), "Source": r.source, "Lien": r.url,
                                "Statut": P.reference_status(r)} for r in P.REFERENCES.values()]),
                 hide_index=True, width="stretch")
    st.caption("Le taux directeur sert d'hypothèse pour le placement monétaire : ce n'est pas le rendement garanti "
               "d'un produit disponible.")
disclaimer()
