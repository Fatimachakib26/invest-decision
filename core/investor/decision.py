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
    lst = lambda items: "".join(f"<li>{h.escape(x)}</li>" for x in items)
    r = plan.get("resume")
    pts = plan.get("points")
    points = "" if not pts else (f"<h2>Points forts et points faibles</h2><div class=box><p><b>Points forts</b></p>"
                                 f"<ul>{lst(pts['forts'])}</ul><p><b>Risques</b></p><ul>{lst(pts['risques'])}</ul>"
                                 f"<p><b>Points à vérifier</b></p><ul>{lst(pts['verifier'])}</ul></div>")
    outcome = lambda label, v: (f"<tr><td>{label}</td><td class=n>{fmt_money(v, ccy)}</td><td class=n>{fmt_money(v - r['total_verse'], ccy)}</td>"
                                f"<td class=n>{fmt_pct(v / r['total_verse'] - 1, 0) if r['total_verse'] else '—'}</td></tr>")
    one_page = "" if not r else f"""<h2>Mon plan en une page</h2><div class=box>
<p>Capital investi : <b>{fmt_money(r['total_verse'], ccy)}</b> sur {plan['horizon']} ans ·
frais estimés : <b>{fmt_money(r['frais'], ccy)}</b> (déjà retirés)</p>
<table><tr><th>Dans {plan['horizon']} ans</th><th class=n>Vous auriez</th><th class=n>Gain ou perte</th><th class=n>Rendement (ROI)</th></tr>
{outcome("Si ça se passe mal (1 fois sur 10, c'est pire)", r['defavorable'])}
{outcome("Si ça se passe normalement", r['median'])}
{outcome("Si ça se passe bien (1 fois sur 10, c'est mieux)", r['favorable'])}</table>
<p><b>Principaux risques</b></p><ul>{lst(r['risques'])}</ul>
<small>Rendement (ROI) = gain divisé par le capital investi. Des scénarios, jamais des promesses.</small></div>"""
    demo = ('<p class=warn><b>MODE DÉMO — DONNÉES FICTIVES.</b> Ces résultats ne reflètent aucun marché réel.</p>'
            if plan.get("demo") else "")
    comp = plan.get("compatibilite")
    if comp:
        bad = [c for c in comp["controles"] if c["etat"] == "echec"]
        unk = [c for c in comp["controles"] if c["etat"] == "inconnu"]
        compat = (f"<div class=box><b>Résultat : {h.escape(comp['libelle'])}</b></div>"
                  + (f"<p><b>Contraintes non respectées</b></p><ul>{lst([c['libelle'] + ' : ' + c['detail'] for c in bad])}</ul>" if bad else "")
                  + (f"<p><b>Informations manquantes</b></p><ul>{lst([c['libelle'] + ' : ' + c['detail'] for c in unk])}</ul>" if unk else "")
                  + (f"<p><b>Alternatives à comparer</b></p><ul>{lst(comp['alternatives'])}</ul>" if comp["alternatives"] else "")
                  + f"<p><b>Conditions à vérifier avant d'investir</b></p><ul>{lst(comp['verifications'])}</ul>")
    else:
        compat = "<p>Statut de compatibilité non calculé (plan enregistré avant la V13).</p>"
    version = f" · version {plan['version']}" if plan.get("version") else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Fiche de décision</title>
<style>body{{font-family:'Hanken Grotesk',Arial,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#133D2E}}
h1{{color:#0f5c42;margin-bottom:0}}h2{{color:#0f5c42;border-bottom:2px solid #e6d3a3;padding-bottom:4px;margin-top:28px}}
table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border-bottom:1px solid #e5e7eb;padding:6px 8px;text-align:start}}
.n{{text-align:end;font-variant-numeric:tabular-nums}}.box{{background:#f6f3e8;border:1px solid #e6d3a3;border-radius:10px;padding:12px 16px}}
.warn{{background:#fbf9f2;border:1px solid #e6d3a3;border-radius:10px;padding:10px 14px;font-size:13px}}
small{{color:#6b7280}}</style></head><body>
<h1>Fiche de décision d'investissement</h1><small>{h.escape(plan['date'])} · {h.escape(plan['investisseur'])} ·
Invest Décision{version} · SIMULATION</small>{demo}{one_page}
{points}<h2>Ce plan est-il adapté ?</h2>{compat}
<h2>1. Décision</h2><div class=box><b>{h.escape(plan['decision'])}</b><br>Stratégie : <b>{h.escape(plan['strategie'])}</b>
— {h.escape(plan['methode'])}</div>
<h2>2. Profil</h2><p>Profil <b>{h.escape(plan['profil'])}</b> ({h.escape(_profile_detail(plan))}). {h.escape(plan['profil_desc'])}</p>
<p>Marché : <b>{h.escape(plan['marche'])}</b> · monnaie : <b>{ccy}</b> · durée : <b>{plan['horizon']} ans</b></p>
<h2>3. Montants</h2><p>Investissement initial : <b>{fmt_money(plan['initial'], ccy)}</b> · versement mensuel :
<b>{fmt_money(plan['mensuel'], ccy)}</b></p>
<h2>4. Répartition</h2><table><tr><th>Placement</th><th>Famille</th><th class=n>Part</th><th class=n>Montant</th>
<th class=n>Quantité</th><th class=n>Prix indicatif</th><th class=n>Frais</th><th class=n>Total</th></tr>{rows}</table>
<p><small>Quantités et prix indicatifs (dernière clôture, {h.escape(str(plan.get('date_prix', '')))}) : simulation à confirmer
auprès de votre intermédiaire.</small></p><p>Argent non placé : {fmt_money(plan['reliquat'], ccy)}</p>
<h2>5. Frais estimés</h2><ul>{lst(plan['frais'])}</ul>
<h2>6. Ce que vous pourriez avoir (pas une promesse)</h2><table><tr><th>Dans</th><th class=n>Capital investi</th>
<th class=n>Si ça se passe mal</th><th class=n>Normalement</th><th class=n>Bien</th></tr>{proj}</table>
<h2>7. Risques</h2><ul>{lst(plan['risques'])}</ul>
<h2>8. Hypothèses</h2><ul>{lst(plan['hypotheses'])}</ul>
<h2>9. Plan de suivi</h2><ul>{lst(plan['suivi'])}</ul>
<p class=warn>Outil pédagogique d'aide à la décision (projet EMSI). Ce document n'est pas un conseil en investissement
agréé et aucun ordre n'a été passé. Les performances passées ne préjugent pas des performances futures.
Données : {h.escape(str(plan.get("source_donnees", "cours de clôture quotidiens")))}.</p></body></html>"""
