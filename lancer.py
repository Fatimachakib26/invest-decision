"""
Lance Invest Décision comme une application de bureau (Windows, Mac, Linux).

    python lancer.py               # installe si besoin, démarre, ouvre la fenêtre
    python lancer.py --reseau      # visible aussi depuis un téléphone du même réseau Wi-Fi
    python lancer.py --raccourci   # Windows : crée une icône « Invest Décision » sur le Bureau

La fenêtre est celle d'Edge ou de Chrome sans barre d'adresse ; sans eux, le navigateur habituel est utilisé.
Fermer la fenêtre arrête l'application. Seule la bibliothèque standard est utilisée : ce fichier doit
fonctionner avant l'installation des dépendances.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
RUN = ROOT / "data" / "run"                    # port en cours, journal, profil de la fenêtre
PORT_FILE, LOG_FILE = RUN / "port", RUN / "app.log"
START_TIMEOUT = 90                             # secondes


# --------------------------------------------------------------------------- installation
def install() -> None:
    """Environnement Python du projet : créé une fois, mis à jour si requirements.txt change."""
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 ou plus récent est nécessaire : https://www.python.org/downloads/")
    digest = hashlib.sha256(REQUIREMENTS.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    mark = VENV / "requirements.sha256"
    if PYTHON.exists() and mark.exists() and mark.read_text() == digest:
        return
    print("Installation en cours (quelques minutes, une seule fois)…", flush=True)
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(REQUIREMENTS)], check=True)
    mark.write_text(digest)


# --------------------------------------------------------------------------- serveur
def healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2) as r:
            return r.read().strip() == b"ok"
    except OSError:
        return False


def running_port() -> int | None:
    """Port de l'application si elle est déjà ouverte."""
    try:
        port = int(PORT_FILE.read_text())
    except (OSError, ValueError):
        return None
    return port if healthy(port) else None


def free_port() -> int:
    for port in range(8501, 8531):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("Aucun port libre entre 8501 et 8530.")


def start_server(port: int, network: bool) -> subprocess.Popen:
    RUN.mkdir(parents=True, exist_ok=True)
    cmd = [str(PYTHON), "-m", "streamlit", "run", str(ROOT / "app.py"), "--server.port", str(port), "--server.headless", "true",
           "--server.address", "0.0.0.0" if network else "localhost"]
    with LOG_FILE.open("w", encoding="utf-8") as log:
        return subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1"},
                                creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)


def wait_until_ready(port: int, server: subprocess.Popen) -> bool:
    end = time.time() + START_TIMEOUT
    while time.time() < end and server.poll() is None:
        if healthy(port):
            return True
        time.sleep(0.3)
    return False


# --------------------------------------------------------------------------- fenêtre
def app_browser() -> str | None:
    """Edge ou Chrome : ils savent ouvrir un site dans une fenêtre d'application."""
    if WINDOWS:
        roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        tails = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
        paths = [Path(r) / t for t in tails for r in roots if r]
    elif sys.platform == "darwin":
        paths = [Path("/Applications") / p for p in ("Google Chrome.app/Contents/MacOS/Google Chrome",
                                                     "Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    else:
        paths = [Path(p) for n in ("google-chrome", "chromium", "microsoft-edge") if (p := shutil.which(n))]
    return next((str(p) for p in paths if p.exists()), None)


def open_window(port: int) -> subprocess.Popen | None:
    url, browser = f"http://localhost:{port}", app_browser()
    if browser is None:
        webbrowser.open(url)
        return None
    # Profil séparé : la fenêtre est un vrai processus, dont la fermeture arrête l'application
    return subprocess.Popen([browser, f"--app={url}", f"--user-data-dir={RUN / 'fenetre'}", "--window-size=1280,860",
                             "--no-first-run", "--no-default-browser-check", "--disable-background-mode"])


def run(network: bool) -> int:
    """Démarre le serveur, ouvre la fenêtre et attend sa fermeture."""
    port = running_port()
    if port:
        open_window(port)
        return 0
    port = free_port()
    server = start_server(port, network)
    try:
        if not wait_until_ready(port, server):
            return 1
        PORT_FILE.write_text(str(port))
        window = open_window(port)
        if window is None:
            print(f"Application ouverte : http://localhost:{port} (Ctrl + C pour arrêter).", flush=True)
            server.wait()
        else:
            window.wait()
    except KeyboardInterrupt:
        pass
    finally:
        PORT_FILE.unlink(missing_ok=True)
        server.terminate()
        server.wait(timeout=15)
    return 0


def run_detached(network: bool) -> int:
    """Windows : la console se ferme dès que la fenêtre de l'application est prête."""
    if running_port():
        return run(network)
    print("Ouverture d'Invest Décision…", flush=True)
    args = [str(PYTHON.with_name("pythonw.exe")), str(Path(__file__).resolve()), "--fenetre", *(["--reseau"] if network else [])]
    child = subprocess.Popen(args, cwd=ROOT, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    end = time.time() + START_TIMEOUT + 10
    while time.time() < end:
        if running_port():
            return 0
        if child.poll() is not None:
            break
        time.sleep(0.3)
    print("L'application n'a pas démarré. Dernières lignes du journal :\n")
    print("\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]) if LOG_FILE.exists() else "(vide)")
    return 1


# --------------------------------------------------------------------------- raccourci
def desktop_shortcut() -> None:
    """Icône sur le Bureau (Windows), qui lance ce fichier."""
    if not WINDOWS:
        sys.exit("Le raccourci automatique n'existe que sous Windows.")
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) "
              "'Invest Decision.lnk')); $s.TargetPath = $env:ID_BAT; $s.WorkingDirectory = $env:ID_ROOT; "
              "$s.IconLocation = $env:ID_ICO; $s.WindowStyle = 7; $s.Save()")
    env = {**os.environ, "ID_BAT": str(ROOT / "Lancer Invest Decision.bat"), "ID_ROOT": str(ROOT), "ID_ICO": str(ROOT / "assets" / "logo.ico")}
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env=env)
    print("Raccourci créé sur le Bureau.")


def main() -> int:
    if "--raccourci" in sys.argv:
        desktop_shortcut()
        return 0
    network = "--reseau" in sys.argv
    if "--fenetre" in sys.argv:
        return run(network)
    try:
        install()
    except subprocess.CalledProcessError:
        print("L'installation a échoué. Vérifiez votre connexion Internet, puis relancez.")
        return 1
    return run_detached(network) if WINDOWS else run(network)


if __name__ == "__main__":
    sys.exit(main())
