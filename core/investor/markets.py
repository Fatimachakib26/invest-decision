"""
Les deux modes de marché (Maroc et international) : devise, taux sans risque,
inflation, frais, risques et actifs disponibles.

Toutes les valeurs chiffrées sont des HYPOTHÈSES affichées à l'utilisateur et
modifiables ; elles ne remplacent pas la grille tarifaire de sa banque.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Classes d'actifs (clé interne → libellé)
CLASSES = {
    "actions": "Actions",
    "obligations": "Obligations",
    "or": "Or",
    "immobilier": "Immobilier coté",
    "monetaire": "Monétaire en dirhams",
}

# Rendements annuels de long terme (en USD, nominaux) utilisés pour modérer les
# rendements historiques dans les projections : le passé récent n'est pas une promesse.
LONG_TERM_RETURN = {"actions": 0.07, "obligations": 0.035, "or": 0.04, "immobilier": 0.06, "monetaire": 0.0225}


@dataclass(frozen=True)
class Asset:
    ticker: str
    nom: str
    classe: str            # clé de CLASSES
    devise: str            # devise de cotation
    type: str              # "ETF", "Action" ou "Fonds"
    description: str
    plafond: float         # poids maximal dans un portefeuille
    synthetique: bool = False   # série calculée (pas de cotation Yahoo Finance)


@dataclass(frozen=True)
class Market:
    code: str
    nom: str
    devises: tuple[str, ...]          # devises d'affichage proposées (la 1re par défaut)
    taux_sans_risque: float
    source_taux: str
    inflation: float
    source_inflation: str
    frais_achat: float                # commission par achat (fraction du montant)
    frais_change: float               # coût d'une conversion de devise
    frais_annuels: float              # droits de garde + frais des fonds, par an
    risques: tuple[str, ...]
    assets: tuple[Asset, ...] = field(default_factory=tuple)

    def asset(self, ticker: str) -> Asset:
        return next(a for a in self.assets if a.ticker == ticker)

    @property
    def tickers(self) -> list[str]:
        """Actifs à télécharger sur Yahoo Finance."""
        return [a.ticker for a in self.assets if not a.synthetique]

    def etfs(self) -> list[str]:
        """Cœur du portefeuille : fonds indiciels et placement monétaire."""
        return [a.ticker for a in self.assets if a.type in ("ETF", "Fonds")]

    def stocks(self) -> list[str]:
        return [a.ticker for a in self.assets if a.type == "Action"]


_ETF = (
    Asset("SPY", "S&P 500 (500 grandes entreprises américaines)", "actions", "USD", "ETF",
          "Panier des 500 plus grandes entreprises américaines : diversification immédiate.", 0.50),
    Asset("VEA", "Marchés développés hors États-Unis", "actions", "USD", "ETF",
          "Europe, Japon, Canada, Australie : réduit la dépendance aux États-Unis.", 0.35),
    Asset("SHY", "Obligations d'État américaines 1–3 ans", "obligations", "USD", "ETF",
          "Placement très peu volatil, proche d'un placement monétaire.", 0.60),
    Asset("IEF", "Obligations d'État américaines 7–10 ans", "obligations", "USD", "ETF",
          "Obligations de durée moyenne : amortit souvent les baisses des actions.", 0.50),
    Asset("TLT", "Obligations d'État américaines 20 ans et plus", "obligations", "USD", "ETF",
          "Obligations longues : plus sensibles aux taux (forte baisse en 2022).", 0.30),
    Asset("GLD", "Or", "or", "USD", "ETF",
          "Valeur refuge, peu corrélée aux actions sur longue période.", 0.15),
    Asset("VNQ", "Immobilier coté américain", "immobilier", "USD", "ETF",
          "Sociétés immobilières cotées (loyers, dividendes).", 0.15),
)
_STOCKS = (
    Asset("AAPL", "Apple", "actions", "USD", "Action", "Technologie : smartphones, services.", 0.15),
    Asset("MSFT", "Microsoft", "actions", "USD", "Action", "Technologie : logiciels, cloud.", 0.15),
    Asset("NVDA", "NVIDIA", "actions", "USD", "Action", "Semi-conducteurs, intelligence artificielle.", 0.15),
    Asset("AMZN", "Amazon", "actions", "USD", "Action", "Commerce en ligne, cloud.", 0.15),
    Asset("GOOGL", "Alphabet (Google)", "actions", "USD", "Action", "Publicité en ligne, cloud.", 0.15),
    Asset("META", "Meta Platforms", "actions", "USD", "Action", "Réseaux sociaux, publicité.", 0.15),
    Asset("JPM", "JPMorgan Chase", "actions", "USD", "Action", "Banque.", 0.15),
    Asset("JNJ", "Johnson & Johnson", "actions", "USD", "Action", "Santé (secteur défensif).", 0.15),
    Asset("KO", "Coca-Cola", "actions", "USD", "Action", "Consommation de base (secteur défensif).", 0.15),
    Asset("XOM", "ExxonMobil", "actions", "USD", "Action", "Énergie.", 0.15),
)

MAROC = Market(
    code="MA", nom="Maroc", devises=("MAD",),
    taux_sans_risque=0.0225, source_taux="Taux directeur de Bank Al-Maghrib (2,25 %)",
    inflation=0.007, source_inflation="Inflation au Maroc (0,7 %, HCP)",
    frais_achat=0.006, frais_change=0.005, frais_annuels=0.004,
    risques=(
        "Risque de change : la plupart des actifs sont en dollars ou en euros ; une hausse du dirham réduit "
        "leur valeur en MAD.",
        "Réglementation des changes : un résident marocain doit passer par sa banque et respecter les règles "
        "de l'Office des changes pour investir à l'étranger.",
        "Les actions de la Bourse de Casablanca ne sont pas diffusées de façon fiable par Yahoo Finance "
        "(la série de Maroc Telecom à Paris contient des erreurs) : elles ne sont pas proposées.",
        "Frais de courtage et de conversion plus élevés qu'à l'international.",
    ),
    assets=(Asset("MONE.MA", "Hypothèse monétaire en dirhams (au taux directeur, pas un produit)", "monetaire", "MAD",
                  "Fonds", "Hypothèse : rendement égal au taux directeur de Bank Al-Maghrib, sans variation ni "
                  "risque de change. À souscrire auprès d'une banque marocaine.", 0.40, synthetique=True),)
    + _ETF + _STOCKS,
)
INTERNATIONAL = Market(
    code="INT", nom="International", devises=("USD", "EUR", "MAD"),
    taux_sans_risque=0.04, source_taux="Bons du Trésor américain (≈ 4 %)",
    inflation=0.025, source_inflation="Inflation de long terme des pays développés (≈ 2,5 %)",
    frais_achat=0.001, frais_change=0.002, frais_annuels=0.002,
    risques=(
        "Risque de change si votre devise n'est pas le dollar.",
        "Les marchés américains représentent l'essentiel des actifs proposés.",
        "Fiscalité des dividendes et plus-values selon votre pays de résidence (non simulée).",
    ),
    assets=_ETF + _STOCKS,
)
MARKETS = {"MA": MAROC, "INT": INTERNATIONAL}

# Conversion devise_source → devise_cible = produit des cours Yahoo Finance élevés à
# la puissance indiquée. USD → MAD passe par le cours croisé EUR/MAD ÷ EUR/USD : la
# série directe USDMAD=X de Yahoo contient des pics erronés de ±5 % en une séance.
FX = {("USD", "MAD"): (("EURMAD=X", 1), ("EURUSD=X", -1)), ("EUR", "MAD"): (("EURMAD=X", 1),),
      ("EUR", "USD"): (("EURUSD=X", 1),), ("USD", "EUR"): (("EURUSD=X", -1),)}


def fx_needed(market: Market, currency: str) -> dict[str, tuple[tuple[str, int], ...]]:
    """Cours de change nécessaires pour exprimer tous les actifs du marché dans `currency`."""
    out = {}
    for d in {a.devise for a in market.assets}:
        if d != currency:
            if (d, currency) not in FX:
                raise ValueError(f"Conversion {d} → {currency} non prise en charge.")
            out[d] = FX[(d, currency)]
    return out


def fx_tickers(fx: dict) -> list[str]:
    return sorted({tk for legs in fx.values() for tk, _ in legs})


# --------------------------------------------------------------------------- #
# Lieu de cotation et disponibilité RÉELLE pour l'investisseur
# --------------------------------------------------------------------------- #
PLACES = {"SPY": "NYSE Arca (États-Unis)", "VEA": "NYSE Arca (États-Unis)", "SHY": "NASDAQ (États-Unis)",
          "IEF": "NASDAQ (États-Unis)", "TLT": "NASDAQ (États-Unis)", "GLD": "NYSE Arca (États-Unis)",
          "VNQ": "NYSE Arca (États-Unis)", "AAPL": "NASDAQ (États-Unis)", "MSFT": "NASDAQ (États-Unis)",
          "NVDA": "NASDAQ (États-Unis)", "AMZN": "NASDAQ (États-Unis)", "GOOGL": "NASDAQ (États-Unis)",
          "META": "NASDAQ (États-Unis)", "JPM": "NYSE (États-Unis)", "JNJ": "NYSE (États-Unis)",
          "KO": "NYSE (États-Unis)", "XOM": "NYSE (États-Unis)", "MONE.MA": "Maroc (OPCVM, hors bourse)"}
SIMULATION = "Simulation — accès non confirmé"
TO_CHECK = "À vérifier auprès de votre intermédiaire"
MODEL = "Modèle — produit équivalent à souscrire"


def availability(asset: Asset, market_code: str, residence: str) -> tuple[str, str]:
    """(statut, explication). Aucun actif n'est présenté comme « achetable » sans confirmation :
    la plateforme ne connaît ni la banque ni le courtier de l'utilisateur."""
    if asset.synthetique:
        return MODEL, ("Des OPCVM monétaires en dirhams existent auprès des banques marocaines ; ce placement "
                       "est un modèle (rendement = taux directeur), pas un fonds précis.")
    if residence == "MA" or market_code == "MA":
        return SIMULATION, ("Coté à l'étranger : un résident marocain n'y accède pas directement sans dispositif "
                            "autorisé (règles de l'Office des changes, offre de sa banque). Résultats simulés.")
    if asset.type == "ETF":
        return TO_CHECK, ("ETF coté aux États-Unis : souvent non proposé aux particuliers de l'Union européenne "
                          "(règlement PRIIPs) ; un équivalent européen (UCITS) peut exister.")
    return TO_CHECK, "Action américaine : généralement accessible via un courtier international, à confirmer."


def entry_cost(asset: Asset, market: Market, currency: str, fees: dict) -> float:
    """Frais d'entrée estimés : achat + change si l'actif n'est pas coté dans la devise de l'investisseur."""
    return fees["achat"] + (fees["change"] if asset.devise != currency else 0.0)
