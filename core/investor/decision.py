"""Fiche de décision téléchargeable (HTML autonome, imprimable en PDF)."""
from __future__ import annotations

import html as h


def _profile_detail(plan: dict) -> str:
    """Lecture du questionnaire ; les plans enregistrés avant les questions A/B/C gardent leur score."""
    return plan.get("profil_detail") or (f"score {plan['score']:.0f}/{plan.get('score_max', 100)}" if "score" in plan
                                         else "questionnaire")


def fmt_money(x: float, ccy: str) -> str:
    return f"{x:,.0f}".replace(",", " ") + f" {ccy}"


def fmt_pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}".replace(".", ",") + " %"


def build_sheet(plan: dict) -> str:
    """`plan` : dictionnaire produit par le parcours (voir views/investor/journey.py)."""
    ccy = plan["devise"]
    rows = "".join(
        f"<tr><td>{h.escape(a['nom'])} ({h.escape(a['ticker'])})</td><td>{h.escape(a['classe'])}</td>"
        f"<td class=n>{fmt_pct(a['poids'])}</td><td class=n>{fmt_money(a['montant'], ccy)}</td>"
        f"<td class=n>{a['titres']:g}</td><td class=n>{fmt_money(a['prix'], ccy) if a.get('prix') else '—'}</td>"
        f"<td class=n>{fmt_money(a.get('frais', 0), ccy)}</td><td class=n>{fmt_money(a.get('total', 0), ccy)}</td></tr>"
        for a in plan["allocation"])
    proj = "".join(
        f"<tr><td>{p['horizon']} ans</td><td class=n>{fmt_money(p['verse'], ccy)}</td>"
        f"<td class=n>{fmt_money(p['p10'], ccy)}</td><td class=n>{fmt_money(p['p50'], ccy)}</td>"
        f"<td class=n>{fmt_money(p['p90'], ccy)}</td></tr>" for p in plan["projection"])
    lst = lambda items: "".join(f"<li>{h.escape(x)}</li>" for x in items)  # noqa: E731
    r = plan.get("resume")
    pts = plan.get("points")
    points = "" if not pts else (f"<h2>Synthèse d'aide à la décision</h2><div class=box><p><b>Points forts</b></p>"
                                 f"<ul>{lst(pts['forts'])}</ul><p><b>Risques</b></p><ul>{lst(pts['risques'])}</ul>"
                                 f"<p><b>Points à vérifier</b></p><ul>{lst(pts['verifier'])}</ul></div>")
    one_page = "" if not r else f"""<h2>Mon plan en une page</h2><div class=box>
<p>Somme investie : <b>{fmt_money(r['total_verse'], ccy)}</b> sur {plan['horizon']} ans ·
frais estimés : <b>{fmt_money(r['frais'], ccy)}</b></p>
<table><tr><th>Scénario dans {plan['horizon']} ans</th><th class=n>Valeur</th><th class=n>Gain ou perte</th></tr>
<tr><td>Défavorable (1 sur 10 fait pire)</td><td class=n>{fmt_money(r['defavorable'], ccy)}</td>
<td class=n>{fmt_money(r['defavorable'] - r['total_verse'], ccy)}</td></tr>
<tr><td>Médian</td><td class=n>{fmt_money(r['median'], ccy)}</td><td class=n>{fmt_money(r['median'] - r['total_verse'], ccy)}</td></tr>
<tr><td>Favorable (1 sur 10 fait mieux)</td><td class=n>{fmt_money(r['favorable'], ccy)}</td>
<td class=n>{fmt_money(r['favorable'] - r['total_verse'], ccy)}</td></tr></table>
<p><b>Principaux risques</b></p><ul>{lst(r['risques'])}</ul>
<small>Des scénarios, jamais des promesses.</small></div>"""
    demo = ('<p class=warn><b>MODE DÉMO — DONNÉES FICTIVES.</b> Ces résultats ne reflètent aucun marché réel.</p>'
            if plan.get("demo") else "")
    comp = plan.get("compatibilite")
    if comp:
        bad = [c for c in comp["controles"] if c["etat"] == "echec"]
        unk = [c for c in comp["controles"] if c["etat"] == "inconnu"]
        compat = (f"<div class=box><b>Statut : {h.escape(comp['libelle'])}</b></div>"
                  + (f"<p><b>Contraintes non respectées</b></p><ul>{lst([c['libelle'] + ' : ' + c['detail'] for c in bad])}</ul>" if bad else "")
                  + (f"<p><b>Informations manquantes</b></p><ul>{lst([c['libelle'] + ' : ' + c['detail'] for c in unk])}</ul>" if unk else "")
                  + (f"<p><b>Alternatives à comparer</b></p><ul>{lst(comp['alternatives'])}</ul>" if comp["alternatives"] else "")
                  + f"<p><b>Conditions à vérifier avant d'investir</b></p><ul>{lst(comp['verifications'])}</ul>")
    else:
        compat = "<p>Statut de compatibilité non calculé (plan enregistré avant la V13).</p>"
    version = f" · version {plan['version']}" if plan.get("version") else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Fiche de décision</title>
<style>body{{font-family:Inter,Arial,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#19161f}}
h1{{color:#5b21b6;margin-bottom:0}}h2{{color:#5b21b6;border-bottom:2px solid #ddd6fe;padding-bottom:4px;margin-top:28px}}
table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border-bottom:1px solid #e5e7eb;padding:6px 8px;text-align:start}}
.n{{text-align:end;font-variant-numeric:tabular-nums}}.box{{background:#f5f3ff;border:1px solid #ddd6fe;border-radius:10px;padding:12px 16px}}
.warn{{background:#faf7ff;border:1px solid #ddd6fe;border-radius:10px;padding:10px 14px;font-size:13px}}
small{{color:#6b7280}}</style></head><body>
<h1>Fiche de décision d'investissement</h1><small>{h.escape(plan['date'])} · {h.escape(plan['investisseur'])} ·
Invest Décision{version} · SIMULATION</small>{demo}{one_page}
{points}<h2>Compatibilité</h2>{compat}
<h2>1. Décision</h2><div class=box><b>{h.escape(plan['decision'])}</b><br>Stratégie : <b>{h.escape(plan['strategie'])}</b>
— {h.escape(plan['methode'])}</div>
<h2>2. Profil</h2><p>Profil <b>{h.escape(plan['profil'])}</b> ({h.escape(_profile_detail(plan))}). {h.escape(plan['profil_desc'])}</p>
<p>Marché : <b>{h.escape(plan['marche'])}</b> · devise : <b>{ccy}</b> · horizon : <b>{plan['horizon']} ans</b></p>
<h2>3. Montants</h2><p>Investissement initial : <b>{fmt_money(plan['initial'], ccy)}</b> · versement mensuel :
<b>{fmt_money(plan['mensuel'], ccy)}</b></p>
<h2>4. Répartition</h2><table><tr><th>Actif</th><th>Classe</th><th class=n>Poids</th><th class=n>Montant</th>
<th class=n>Quantité</th><th class=n>Prix indicatif</th><th class=n>Frais</th><th class=n>Total</th></tr>{rows}</table>
<p><small>Quantités et prix indicatifs (dernière clôture, {h.escape(str(plan.get('date_prix', '')))}) : simulation à confirmer
auprès de votre intermédiaire.</small></p><p>Liquidités non investies : {fmt_money(plan['reliquat'], ccy)}</p>
<h2>5. Frais estimés</h2><ul>{lst(plan['frais'])}</ul>
<h2>6. Scénarios possibles (pas une promesse)</h2><table><tr><th>Horizon</th><th class=n>Versé</th>
<th class=n>Défavorable (10 %)</th><th class=n>Médian</th><th class=n>Favorable (90 %)</th></tr>{proj}</table>
<h2>7. Risques</h2><ul>{lst(plan['risques'])}</ul>
<h2>8. Hypothèses</h2><ul>{lst(plan['hypotheses'])}</ul>
<h2>9. Plan de suivi</h2><ul>{lst(plan['suivi'])}</ul>
<p class=warn>Outil pédagogique d'aide à la décision (projet EMSI). Ce document n'est pas un conseil en investissement
agréé et aucun ordre n'a été passé. Les performances passées ne préjugent pas des performances futures.
Données : {h.escape(str(plan.get("source_donnees", "cours de clôture quotidiens")))}.</p></body></html>"""
