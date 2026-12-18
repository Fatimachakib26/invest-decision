"""
Alertes par e-mail (SMTP) pour les plans enregistrés.

- Configuration SMTP lue dans les variables d'environnement (jamais dans le code ni dans Git) :
  QI_SMTP_HOST, QI_SMTP_PORT (587 par défaut), QI_SMTP_USER, QI_SMTP_PASSWORD, QI_SMTP_FROM (facultatif).
- Alertes détectées : rééquilibrage nécessaire, perte au-delà de la limite acceptée, concentration.
- Chaque alerte n'est envoyée qu'une fois tant qu'elle reste active (journal data/alerts/sent.json) ;
  si elle disparaît puis revient, elle est renvoyée.
"""
from __future__ import annotations

import json
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import pandas as pd

from config import ROOT_DIR
from core.investor.insights import concentration_alerts

ALERTS_FILE = ROOT_DIR / "data" / "alerts" / "sent.json"
DRIFT_LIMIT = 0.05   # écart de plus de 5 points à la part choisie → rééquilibrer

# Serveurs SMTP gratuits courants (hôte, port STARTTLS)
PROVIDERS = {
    "gmail": ("smtp.gmail.com", 587),          # mot de passe d'application Google, ≈ 500 e-mails / jour
    "outlook": ("smtp-mail.outlook.com", 587),
    "brevo": ("smtp-relay.brevo.com", 587),     # offre gratuite : 300 e-mails / jour
    "mailjet": ("in-v3.mailjet.com", 587),      # offre gratuite : 200 e-mails / jour
}


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    user: str
    password: str
    sender: str


def smtp_config(env: dict | None = None) -> SmtpConfig | None:
    """Configuration SMTP depuis l'environnement, ou None si elle est incomplète."""
    e = os.environ if env is None else env
    host, user, pwd = e.get("QI_SMTP_HOST", ""), e.get("QI_SMTP_USER", ""), e.get("QI_SMTP_PASSWORD", "")
    if not (host and user and pwd):
        return None
    host, port = PROVIDERS.get(host.lower(), (host, int(e.get("QI_SMTP_PORT", 587))))
    return SmtpConfig(host, int(e.get("QI_SMTP_PORT", port)), user, pwd, e.get("QI_SMTP_FROM", user))


def build_message(cfg: SmtpConfig, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg.sender, to, subject
    msg.set_content(body)
    return msg


def send_email(to: str, subject: str, body: str, cfg: SmtpConfig | None = None) -> None:
    """Envoie un e-mail. Lève RuntimeError si le SMTP n'est pas configuré."""
    cfg = cfg or smtp_config()
    if cfg is None:
        raise RuntimeError("SMTP non configuré : définissez QI_SMTP_HOST, QI_SMTP_USER et QI_SMTP_PASSWORD.")
    msg = build_message(cfg, to, subject, body)
    ctx = ssl.create_default_context()
    if cfg.port == 465:
        with smtplib.SMTP_SSL(cfg.host, cfg.port, context=ctx, timeout=30) as s:
            s.login(cfg.user, cfg.password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(cfg.host, cfg.port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(cfg.user, cfg.password)
            s.send_message(msg)


def _fmt(x: float, ccy: str) -> str:
    return f"{x:,.0f}".replace(",", " ") + f" {ccy}"


def _p(x: float) -> str:
    return f"{x * 100:.1f}".replace(".", ",") + " %"


def plan_alerts(plan: dict, prices: pd.DataFrame, names: dict | None = None) -> list[dict]:
    """Alertes urgentes d'un plan, d'après les cours depuis la date d'achat.
    Chaque alerte : {'id', 'titre', 'texte'}. L'id est stable tant que la situation ne change pas."""
    names = names or {}
    w = pd.Series(plan["poids"], dtype=float)
    w = w[w.index.isin(prices.columns)]
    if w.empty:
        return []
    w = w / w.sum()
    since = prices.loc[pd.Timestamp(plan.get("date_prix", plan["enregistre_le"][:10])):, w.index].dropna()
    if len(since) < 2:
        return []
    growth = since.iloc[-1] / since.iloc[0]
    now = w * growth / (w * growth).sum()
    value = plan["initial"] * float((w * growth).sum())
    ccy, out = plan["devise"], []
    gap = (now - w)
    big = gap[gap.abs() > DRIFT_LIMIT]
    if len(big):
        lines = [f"- {names.get(t, t)} : {_p(w[t])} prévu, {_p(now[t])} aujourd'hui "
                 f"({'vendre' if gap[t] > 0 else 'acheter'} environ {_fmt(abs(gap[t]) * value, ccy)})" for t in big.index]
        out.append({"id": "reequilibrage:" + ",".join(sorted(big.index)), "titre": "Rééquilibrage nécessaire",
                    "texte": "Votre portefeuille s'écarte de plus de 5 points de la répartition choisie :\n"
                             + "\n".join(lines)})
    loss = float((w * growth).sum()) - 1
    accepted = plan.get("perte_acceptee")
    if accepted is not None and -loss > max(accepted, 0.01):
        out.append({"id": "perte", "titre": "Perte au-delà de votre limite",
                    "texte": f"Votre investissement initial vaut {_fmt(value, ccy)} ({_p(loss)} depuis l'achat), "
                             f"soit plus que la perte de {_p(accepted)} que vous aviez dit accepter. "
                             "Ne vendez pas dans la précipitation : relisez votre plan et votre horizon."})
    for a in concentration_alerts(now.to_dict(), names):
        out.append({"id": f"concentration:{a['type']}:{a['nom']}", "titre": f"Concentration : {a['nom']}",
                    "texte": f"{a['nom']} représente {_p(a['poids'])} de votre portefeuille "
                             f"(repère : {_p(a['limite'])} au maximum)."})
    return out


def compose(plan: dict, alerts: list[dict], name: str = "") -> tuple[str, str]:
    subject = (f"[QuantInvest Pro] ⚠️ {alerts[0]['titre']}" if len(alerts) == 1
               else f"[QuantInvest Pro] ⚠️ {len(alerts)} alertes sur votre plan")
    body = (f"Bonjour {name},\n\nAction à faire sur votre plan « {plan['strategie']} » "
            f"({_fmt(plan['initial'], plan['devise'])}, enregistré le {plan['enregistre_le'][:10]}) :\n\n"
            + "\n\n".join(f"■ {a['titre']}\n{a['texte']}" for a in alerts)
            + f"\n\nDétecté le {datetime.now():%d/%m/%Y à %H:%M}. Ouvrez « Mon suivi » dans QuantInvest Pro pour le "
              "détail.\n\nOutil pédagogique : ce n'est pas un conseil en investissement.\n")
    return subject, body


class AlertLog:
    """Mémorise les alertes déjà envoyées pour ne pas renvoyer le même e-mail chaque minute."""

    def __init__(self, path: Path = ALERTS_FILE):
        self.path = path

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def new_alerts(self, key: str, alerts: list[dict]) -> list[dict]:
        sent = set(self._load().get(key, []))
        return [a for a in alerts if a["id"] not in sent]

    def record(self, key: str, alerts: list[dict]) -> None:
        """Enregistre les alertes actives (celles qui ont disparu sont oubliées : elles pourront revenir)."""
        data = self._load()
        data[key] = sorted({a["id"] for a in alerts})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
