#!/bin/bash
# Double-cliquez sur ce fichier pour ouvrir QuantInvest Pro (Mac).
# 1re fois : installe ce qu'il faut (1 à 3 minutes). Ensuite : démarre directement.
cd "$(dirname "$0")" || exit 1
echo "=== QuantInvest Pro ==="
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 n'est pas installé. Installez-le depuis https://www.python.org/downloads/ puis relancez."
  read -r -p "Appuyez sur Entrée pour fermer." _; exit 1
fi
pkill -f "streamlit run" >/dev/null 2>&1   # arrête une ancienne version encore ouverte
if [ ! -x .venv/bin/streamlit ]; then
  echo "Première ouverture : installation en cours (1 à 3 minutes)…"
  python3 -m venv .venv && .venv/bin/pip install --upgrade pip -q && .venv/bin/pip install -r requirements.txt -q \
    || { echo "L'installation a échoué. Envoyez une capture de cette fenêtre."; read -r -p "Entrée pour fermer." _; exit 1; }
fi
echo "Ouverture de la plateforme dans votre navigateur : http://localhost:8501"
echo "Gardez cette fenêtre ouverte. Pour arrêter : Ctrl + C."
(sleep 4 && open "http://localhost:8501") &
.venv/bin/streamlit run app.py --server.port 8501 --server.headless true
