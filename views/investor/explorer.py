"""Chercher un placement : recherche, favoris, fiche, et ajout de cours vérifiés."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from components.investor_ui import disclaimer, load_market, money, page_header, pct
from components.simple_ui import ago, money_line, reading, stake
from core.investor import providers as P
from core.investor.accounts import Accounts
from core.investor.insights import SECTORS, risk_level
from core.investor.markets import CLASSES, MARKETS
from core.investor.simple_plan import SIMPLE_NAMES

page_header("Chercher un placement", "Son rendement, son risque et sa fiche. Vous pouvez aussi ajouter le vôtre.")
user = st.session_state.get("user")
acc = Accounts()
inv = st.session_state.get("inv", {})
residence = inv.get("residence", "MA")
MKT = {"En dirhams": ("MA", "MAD"), "En dollars": ("INT", "USD")}
default = next((k for k, v in MKT.items() if v[0] == inv.get("market", "MA")), "En dirhams")
code, ccy = MKT[st.segmented_control("Montants", list(MKT), default=default, key="ex_mkt") or default]
DEMO = bool(st.session_state.get("demo"))
if DEMO:
    st.warning("Données fictives : les rendements ci-dessous sont inventés.", icon=":material/science:")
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


records = P.market_records(m, prices if len(prices) else None, d.get("sources") if d else None, residence,
                           d.get("fournisseurs") if d else None)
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
df["Type"] = df["Type"].replace({"ETF": "Fonds (ETF)", "Hypothèse": "Épargne"})
exact = dict(zip(df["id"], df["Nom"]))
label = lambda i: SIMPLE_NAMES.get(i, exact.get(i, i))
df["Placement"] = df["id"].map(label)
TABS = ["Chercher", "Mes favoris", "Fiche", "Ajouter un placement"]
SHORT = ["Placement", "Type", "Risque", "Perf. 1 an", "Perf. 3 ans (par an)", "Pire baisse", "Accès"]
RENAME = {"id": "Code", "Nom": "Nom exact", "Classe": "Famille", "Devise": "Monnaie", "Perf. 1 an": "Rendement sur 1 an",
          "Perf. 3 ans (par an)": "Rendement par an (3 ans)", "Liquidité": "Revente possible"}

if st.session_state.pop("ex_tab_hint", None) and st.session_state.get("ex_pick"):
    st.session_state["ex_tabs"] = TABS[2]
tab_s, tab_w, tab_f, tab_i = st.tabs(TABS, key="ex_tabs", on_change="rerun")
with tab_s:
    q = st.text_input("Nom ou code", placeholder="or, actions, SPY…")
    with st.expander("Filtres", expanded=False):
        f1, f2, f3, f4 = st.columns(4)
        types = f1.multiselect("Type", sorted(df["Type"].unique()), placeholder="Choisir")
        classes = f2.multiselect("Famille", sorted(df["Classe"].unique()), placeholder="Choisir")
        devs = f3.multiselect("Monnaie", sorted(df["Devise"].unique()), placeholder="Choisir")
        acces = f4.multiselect("Accès", sorted(df["Accès"].unique()), placeholder="Choisir")
        g1, g2, g3, g4 = st.columns(4)
        risk = g1.multiselect("Risque", ["Faible", "Modéré", "Moyen", "Élevé", "Très élevé", "inconnu"], placeholder="Choisir")
        sect = g2.multiselect("Secteur", sorted(df["Secteur"].unique()), placeholder="Choisir")
        liq = g3.multiselect("Revente possible", sorted(df["Liquidité"].unique()), placeholder="Choisir")
        qmin = g4.slider("Qualité des données minimale", 0, 100, 0, step=10)
        fee_known = st.checkbox("Seulement les placements dont les frais sont renseignés")
    v = df.copy()
    if q:
        q = q.strip()
        v = v[v["Placement"].str.contains(q, case=False, regex=False) | v["Nom"].str.contains(q, case=False, regex=False) |
              v["id"].str.contains(q, case=False, regex=False) | v["Classe"].str.contains(q, case=False, regex=False)]
    for col, sel in [("Type", types), ("Classe", classes), ("Devise", devs), ("Accès", acces), ("Risque", risk),
                     ("Secteur", sect), ("Liquidité", liq)]:
        if sel:
            v = v[v[col].isin(sel)]
    v = v[v["Qualité des données"] >= qmin]
    if fee_known:
        v = v[v["Frais"] != "non renseignés"]
    if v.empty:
        st.info("Aucun placement trouvé. Essayez un mot plus court, ou retirez un filtre.")
    show = v.copy()
    for c_ in ["Volatilité", "Perf. 1 an", "Perf. 3 ans (par an)", "Pire baisse"]:
        show[c_] = show[c_].map(lambda x: pct(x) if pd.notna(x) else "—")
    every = st.toggle("Voir toutes les colonnes", key="ex_all", help="Volatilité, secteur, frais, qualité des données… pour les experts.")
    if len(v):
        st.dataframe((show if every else show[SHORT]).rename(columns=RENAME), hide_index=True, width="stretch",
                     column_config={"Qualité des données": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d")})
    add = st.multiselect("Ajouter à mes favoris", [i for i in v["id"] if i not in watch()], format_func=label, placeholder="Choisir")
    if add and st.button("Ajouter", type="primary"):
        set_watch(watch() + add)
        st.rerun()

with tab_w:
    w = [i for i in watch() if i in set(df["id"])]
    if not w:
        st.info("Pas encore de favori. Ajoutez-en depuis « Chercher ».")
    else:
        sub = df[df["id"].isin(w)].copy()
        for c_ in ["Volatilité", "Perf. 1 an", "Perf. 3 ans (par an)", "Pire baisse"]:
            sub[c_] = sub[c_].map(lambda x: pct(x) if pd.notna(x) else "—")
        st.dataframe(sub[SHORT[:-1]].rename(columns=RENAME), hide_index=True, width="stretch")
        rm = st.multiselect("Retirer", w, format_func=label, placeholder="Choisir")
        if rm and st.button("Retirer de mes favoris"):
            set_watch([i for i in watch() if i not in rm])
            st.rerun()
    if not user:
        st.caption("Sans compte, vos favoris sont oubliés quand vous fermez la page.")

with tab_f:
    if st.session_state.get("ex_pick") not in list(df["id"]):
        st.session_state.pop("ex_pick", None)
    pick = st.selectbox("Placement", list(df["id"]), format_func=label, key="ex_pick")
    rec = next(r for r in records if r.id == pick)
    row = df.set_index("id").loc[pick]
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown(f"### {label(pick)}\n{rec.nom} · code {rec.id} · cote en {rec.devise}")
        st.markdown(f"**Accès** : {P.ACCESS[rec.acces]}")
        note = P.exchange_control_note(residence, rec.devise, ccy)
        if note:
            st.caption("" + note)
        desc = rec.caracteristiques.get("description")
        if desc:
            st.write(desc)
        extra = {k: v_ for k, v_ in rec.caracteristiques.items() if k not in ("description",)}
        if extra:
            st.markdown("**En détail**\n" + "\n".join(
                f"- {k} : {(pct(v_, 0) if k == 'plafond' else v_) if v_ not in (None, '') else 'non renseigné'}" for k, v_ in extra.items()))
        st.caption(f"Source : {rec.source} · dernière donnée ou vérification : {rec.date or 'inconnue'}")
    with c2:
        k1, k2 = st.columns(2)
        k1.metric("Risque", row["Risque"], help="Volatilité annuelle : " + (pct(row["Volatilité"]) if pd.notna(
            row["Volatilité"]) else "inconnue"))
        k2.metric("Pire baisse", pct(row["Pire baisse"], 0) if pd.notna(row["Pire baisse"]) else "—")
        k1.metric("Rendement sur 1 an", pct(row["Perf. 1 an"], 1, True) if pd.notna(row["Perf. 1 an"]) else "—")
        k2.metric("Qualité des données", "Fictives (démo)" if DEMO else "Calculée" if rec.type == "Hypothèse"
                  else f"{row['Qualité des données']}/100")
    series = prices[pick] if pick in prices.columns else (imported[pick][0] if pick in imported else None)
    if series is not None and series.notna().any():
        money_line({label(pick): series.dropna()}, ccy, "ex_curve")
        reading(f"la ligne montre ce que valent {money(stake(ccy), ccy)} investis {ago(series.dropna())}.")
        st.caption(P.data_quality(series)["texte"])
    else:
        st.info("Nous n'avons pas les cours de ce placement. Ajoutez-les dans l'onglet « Ajouter un placement ».")

with tab_i:
    st.markdown("Les actions de la Bourse de Casablanca et les OPCVM marocains n'ont pas de source gratuite automatique. "
                "Vous pouvez les ajouter avec un fichier officiel : rien n'est inventé.")
    st.markdown("**1. Les cours d'une action ou d'un fonds** : un fichier avec deux colonnes, `date` et `prix`")
    i1, i2, i3 = st.columns(3)
    tk = i1.text_input("Code", placeholder="ex. IAM")
    src = i2.text_input("D'où vient le fichier ?", placeholder="ex. Export casablanca-bourse.com du 18/12/2026")
    dev = i3.text_input("Monnaie", value="MAD")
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
    st.markdown("**2. Une liste d'OPCVM** : téléchargez le modèle et remplissez-le. Colonnes obligatoires : "
                f"`{'`, `'.join(sorted(P.OPCVM_REQUIRED))}` ; facultatives : `{'`, `'.join(sorted(P.OPCVM_OPTIONAL))}`")
    st.download_button("Télécharger le modèle", "code;nom;gestionnaire;categorie;devise;source;verifie_le;"
                       "frais_gestion;frais_entree;liquidite;isin;url\n", file_name="modele_opcvm.csv", mime="text/csv")
    up2 = st.file_uploader("Liste d'OPCVM (CSV ou Excel)", type=["csv", "xlsx", "xls"], key="opcvm_up")
    if up2 is not None and st.button("Ajouter ces OPCVM"):
        recs, errs = P.import_opcvm(up2.getvalue(), up2.name)
        for e in errs[:20]:
            st.error(e)
        if recs:
            catalog[:] = [c_ for c_ in catalog if c_.id not in {r.id for r in recs}] + recs
            st.success(f"{len(recs)} OPCVM ajouté(s).")
            st.rerun()
    st.markdown("**Taux utilisés dans les calculs**")
    st.dataframe(pd.DataFrame([{"Donnée": r.nom, "Valeur": pct(r.valeur, 2), "Source": r.source, "Lien": r.url,
                                "Statut": P.reference_status(r)} for r in P.REFERENCES.values()]),
                 hide_index=True, width="stretch")
    st.caption("Le taux directeur sert d'hypothèse pour le placement monétaire : ce n'est pas le rendement garanti "
               "d'un produit disponible.")
disclaimer()
