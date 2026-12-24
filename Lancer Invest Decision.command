#!/bin/bash
# Double-cliquez sur ce fichier pour ouvrir Invest Décision (Mac). La première fois : installation automatique.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 n'est pas installé. Installez-le depuis https://www.python.org/downloads/ puis relancez."
  read -r -p "Appuyez sur Entrée pour fermer." _; exit 1
fi
python3 lancer.py "$@" || read -r -p "Appuyez sur Entrée pour fermer." _
