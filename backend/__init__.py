"""Backend d'Invest Décision : base de données, comptes, sessions, plans, opérations, alertes, journal.

    settings.py   lecture de la configuration (variables d'environnement, secrets Streamlit)
    schema.py     tables et migrations versionnées
    db.py         connexion (PostgreSQL en production, SQLite en local) et transactions
    auth.py       inscription, connexion, verrouillage, sessions, mot de passe, suppression
    store.py      plans, opérations, surveillance, brouillons, alertes, simulations, avis, cours
    jobs.py       tâches périodiques (une seule exécution par période, même avec plusieurs serveurs)

Aucun module n'importe Streamlit (sauf settings, de façon facultative) : tout est testable avec pytest.
"""
