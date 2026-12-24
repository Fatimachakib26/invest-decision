"""
Fournisseurs de données, indépendants de Yahoo Finance.

Chaque actif est décrit par une FICHE traçable : identifiant, nom, source, date, devise, classe,
type, statut d'accès et caractéristiques documentées. Règle absolue : aucune donnée n'est
fabriquée. Une valeur inconnue reste inconnue (None) et s'affiche comme telle.

Fournisseurs
------------
- YahooProvider        : actifs internationaux (cours quotidiens ajustés, via yfinance).
- CasablancaProvider   : Bourse de Casablanca. Aucun flux autorisé n'est intégré : les cours ne
                         sont disponibles QUE par import d'un fichier vérifié (source et date
                         obligatoires), par exemple un export officiel téléchargé par l'utilisateur.
- OpcvmCatalog         : OPCVM marocains. Catalogue VIDE par défaut ; il se remplit uniquement par
                         import d'un fichier vérifié auprès de sources officielles (AMMC, ASFIM,
                         société de gestion), avec URL et date de vérification.
- REFERENCES           : taux directeur (Bank Al-Maghrib) et inflation (HCP) : valeurs utilisées
                         par l'application, avec leur source ; à revérifier à chaque usage.
- Office des Changes   : `exchange_control_note` documente la vérification à faire ; l'application
                         ne prétend pas connaître la situation réglementaire de l'utilisateur.
"""
from __future__ import annotations

import io
from dataclasses import asdict, dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from core.investor.formats import parse_date

ACCESS = {"disponible": "Disponible", "a_verifier": "À vérifier avec votre banque", "simulation": "À l'étranger : demandez à votre banque",
          "hypothese": "Taux d'exemple, pas un vrai produit", "indisponible": "Indisponible"}


@dataclass
class AssetRecord:
    id: str
    nom: str
    source: str
    date: str | None               # date de la dernière donnée ou de la vérification
    devise: str
    classe: str
    type: str                      # Action, ETF, OPCVM, Hypothèse
    marche: str
    acces: str                     # clé de ACCESS
    caracteristiques: dict = field(default_factory=dict)   # valeurs documentées uniquement (None si inconnu)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Reference:
    nom: str
    valeur: float
    source: str
    url: str
    verifie_le: str | None         # None : date de vérification inconnue → à revérifier


REFERENCES = {
    "taux_directeur_ma": Reference("Taux directeur", 0.0225, "Bank Al-Maghrib", "https://www.bkam.ma", None),
    "inflation_ma": Reference("Inflation au Maroc", 0.007, "Haut-Commissariat au Plan (HCP)", "https://www.hcp.ma", None),
}


def reference_status(ref: Reference, today: date | None = None, max_age_days: int = 90) -> str:
    if ref.verifie_le is None:
        return "Date de vérification inconnue : à revérifier auprès de la source."
    age = ((today or date.today()) - date.fromisoformat(ref.verifie_le)).days
    return "À jour." if age <= max_age_days else f"Vérifiée il y a {age} jours : à revérifier."


def exchange_control_note(residence: str, asset_currency: str, investor_currency: str) -> str | None:
    """Vérification à faire (Office des Changes) — jamais une affirmation réglementaire."""
    if residence == "MA" and asset_currency != "MAD":
        return ("Résident au Maroc, placement en devise : l'accès dépend de la réglementation de l'Office des "
                "Changes et de l'offre de votre banque. Vérifiez auprès d'elles avant d'investir.")
    return None


# ------------------------------------------------------------------ import de données vérifiées
PRICE_REQUIRED = {"date", "prix"}
OPCVM_REQUIRED = {"code", "nom", "gestionnaire", "categorie", "devise", "source", "verifie_le"}
OPCVM_OPTIONAL = {"frais_gestion", "frais_entree", "liquidite", "isin", "url"}


def _read(raw: bytes, filename: str) -> pd.DataFrame:
    if filename.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw))
    else:
        text = raw.decode("utf-8-sig", errors="replace")
        first = text.splitlines()[0] if text else ""
        sep = ";" if first.count(";") > first.count(",") else ","
        df = pd.read_csv(io.StringIO(text), sep=sep, decimal="," if sep == ";" else ".")
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def _date_or_nat(x):
    try:
        return parse_date(x)
    except (ValueError, TypeError):
        return pd.NaT


def import_prices(raw: bytes, filename: str, ticker: str, source: str, devise: str) -> tuple[pd.Series | None, list[str], dict]:
    """Série de cours VÉRIFIÉE (ex. export officiel de la Bourse de Casablanca).
    Contrôles : colonnes date/prix, dates valides et uniques, prix > 0, ordre chronologique.
    Aucune interpolation : les jours absents restent absents. Renvoie (série, erreurs, métadonnées)."""
    errs = []
    if not source.strip():
        errs.append("Indiquez la source des données (obligatoire pour la traçabilité).")
    try:
        df = _read(raw, filename)
    except Exception as exc:
        return None, [f"Fichier illisible : {exc}"], {}
    df = df.rename(columns={"cours": "prix", "cloture": "prix", "clôture": "prix", "close": "prix", "vl": "prix",
                            "valeur liquidative": "prix"})
    missing = PRICE_REQUIRED - set(df.columns)
    if missing:
        return None, errs + [f"Colonnes manquantes : {', '.join(sorted(missing))}."], {}
    d = pd.to_datetime(df["date"].map(_date_or_nat))
    p = pd.to_numeric(df["prix"], errors="coerce")
    bad = d.isna() | p.isna() | (p <= 0)
    for i in list(df.index[bad])[:10]:
        errs.append(f"Ligne {i + 2} : date ou prix invalide.")
    s = pd.Series(p[~bad].to_numpy(), index=d[~bad]).sort_index()
    if s.index.duplicated().any():
        errs.append(f"{int(s.index.duplicated().sum())} date(s) en double.")
    if errs:
        return None, errs, {}
    meta = AssetRecord(ticker.strip().upper(), ticker.strip().upper(), source.strip(), f"{s.index[-1]:%Y-%m-%d}",
                       devise, "actions", "Importé", "Import vérifié", "a_verifier",
                       {"observations": len(s), "debut": f"{s.index[0]:%Y-%m-%d}"}).to_dict()
    return s.rename(ticker.strip().upper()), [], meta


def import_opcvm(raw: bytes, filename: str) -> tuple[list[AssetRecord], list[str]]:
    """Catalogue d'OPCVM vérifiés. Chaque ligne doit citer sa source et sa date de vérification ;
    les frais inconnus restent inconnus (jamais remplis par défaut)."""
    try:
        df = _read(raw, filename)
    except Exception as exc:
        return [], [f"Fichier illisible : {exc}"]
    missing = OPCVM_REQUIRED - set(df.columns)
    if missing:
        return [], [f"Colonnes obligatoires manquantes : {', '.join(sorted(missing))}."]
    out, errs = [], []
    for i, row in df.iterrows():
        r = {k: (None if (isinstance(v, float) and np.isnan(v)) else v) for k, v in row.to_dict().items()}
        empty = [k for k in OPCVM_REQUIRED if r.get(k) in (None, "")]
        if empty:
            errs.append(f"Ligne {i + 2} : champs vides ({', '.join(sorted(empty))}).")
            continue
        try:
            date.fromisoformat(str(r["verifie_le"])[:10])
        except ValueError:
            errs.append(f"Ligne {i + 2} : date de vérification invalide (AAAA-MM-JJ).")
            continue
        cls = {"monétaire": "monetaire", "monetaire": "monetaire", "obligataire": "obligations",
               "actions": "actions", "diversifié": "actions", "diversifie": "actions"}.get(str(r["categorie"]).lower(), "actions")
        out.append(AssetRecord(str(r["code"]), str(r["nom"]), str(r["source"]), str(r["verifie_le"])[:10],
                               str(r["devise"]), cls, "OPCVM", "Maroc (OPCVM)", "a_verifier",
                               {k: r.get(k) for k in sorted(OPCVM_OPTIONAL | {"gestionnaire", "categorie"})}))
    return out, errs


def market_records(market, prices: pd.DataFrame | None, sources: dict | None, residence: str,
                   providers: dict | None = None) -> list[AssetRecord]:
    """Fiches des actifs d'un marché de l'application. `providers` : fournisseur réel de chaque série."""
    from core.investor.markets import MODEL, SIMULATION, TO_CHECK, availability
    key = {MODEL: "hypothese", SIMULATION: "simulation", TO_CHECK: "a_verifier"}
    out = []
    for a in market.assets:
        last = None
        if prices is not None and a.ticker in prices.columns and prices[a.ticker].notna().any():
            last = f"{prices[a.ticker].dropna().index[-1]:%Y-%m-%d}"
        src = ("Calcul : taux directeur Bank Al-Maghrib (hypothèse)" if a.synthetique
               else "Données fictives (démo)" if (sources or {}).get(a.ticker) == "demo"
               else (providers or {}).get(a.ticker, "Indisponible"))
        out.append(AssetRecord(a.ticker, a.nom, src, last, a.devise, a.classe,
                               "Hypothèse" if a.synthetique else a.type, market.nom,
                               key.get(availability(a, market.code, residence)[0], "a_verifier"),
                               {"description": a.description, "plafond": a.plafond}))
    return out


def data_quality(s: pd.Series, today: pd.Timestamp | None = None) -> dict:
    """Qualité d'une série : historique, trous, ancienneté. Sert à l'information, jamais à la note."""
    s = s.dropna()
    if s.empty:
        return {"score": 0, "historique_ans": 0.0, "trous": None, "age_jours": None, "texte": "Aucune donnée"}
    today = today or pd.Timestamp.today().normalize()
    years = (s.index[-1] - s.index[0]).days / 365.25
    expected = len(pd.bdate_range(s.index[0], s.index[-1]))
    gaps = 1 - len(s) / expected if expected else 0.0
    age = (today - s.index[-1]).days
    score = int(round(100 * (min(years / 10, 1) * 0.5 + (1 - min(gaps * 5, 1)) * 0.3 + (age <= 7) * 0.2)))
    return {"score": score, "historique_ans": years, "trous": gaps, "age_jours": age,
            "texte": f"{years:.1f} ans · {gaps:.0%} de séances manquantes · dernière donnée il y a {age} j"}
