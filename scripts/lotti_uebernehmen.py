"""Den aktuellen Lotti-Stand aus ratslotse-social ins Frontend übernehmen.

    .venv/bin/python scripts/lotti_uebernehmen.py [pfad-zum-social-repo]

Lotti wird im Repo ratslotse-social gebaut (studio/) und hier nur benutzt.
Damit „am Modell drehen" nicht heißt „das Frontend altert still", ist die
Übernahme EIN Befehl, der beide Kopien zugleich zieht:

  assets/lotti/*          → web/frontend/public/lotti/     (Sprite-Bündel:
                            Blätter, Verzeichnis, Abspieler, Standbilder,
                            je Jahreszeit die Familie der Startseite)
                            dazu `kopf.png` für den Lotti-Knopf, hier aus dem
                            Standbild der Ruhe-Pose geschnitten
  studio/lotti-modell.js  → web/frontend/lib/lotti/modell.js   (3D-Figur)
  studio/skelett.js       → web/frontend/lib/lotti/skelett.js  (Knochenbau)

Die Modell-Dateien sind WÖRTLICHE Kopien — keine TypeScript-Ports, keine
hiesigen Anpassungen (tsconfig hat allowJs). Wer an der Figur etwas ändern
will, ändert sie im Social-Repo und ruft danach dieses Skript; ein Diff der
Kopie gegen die Quelle muss immer leer sein.

Geprüft wird der STEMPEL, nicht das Datum: `sprites.mjs` schreibt beim
Backen Modellversion + Fingerabdruck in lotti.json. Steht in der kopierten
modell.js eine andere MODELL_VERSION als im Bündel, wurde am Modell gedreht,
ohne die Blätter neu zu backen — dann liefe die 3D-Lotti der Startseite
einer anderen Figur voraus als die Sprites. Das Skript warnt und nennt den
Backen-Befehl.

Zwischenspeichern: Die Web-App lädt das Bündel unter /lotti/v/<abdruck>/,
und der Abdruck entsteht in next.config.mjs aus dem Inhalt dieses Ordners.
Nach der Übernahme ändert er sich mit dem nächsten Build von selbst, und
Browser holen alles neu. Der Dev-Server setzt keine Lebensdauer; dort
erscheint die neue Fassung auch ohne Neustart.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

HIER = Path(__file__).resolve().parent.parent
FRONTEND = HIER / "web" / "frontend"

#: Kopf im Standbild der Ruhe-Pose (768 px): links, oben, rechts, unten.
KOPF = (164, 124, 584, 544)
KOPF_PX = 192

QUELLE_VORGABE = Path.home() / "Documents" / "ratslotse-social"

# Was aus studio/ gebraucht wird — bewusst nur die zwei Dateien, die die
# Figur selbst tragen. Render-Werkzeug, Szenen und Playwright bleiben drüben.
MODELL_DATEIEN = {
    "studio/lotti-modell.js": "lib/lotti/modell.js",
    "studio/skelett.js": "lib/lotti/skelett.js",
}


def main() -> dict:
    source = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else QUELLE_VORGABE
    buendel = source / "assets" / "lotti"
    if not (buendel / "lotti.json").is_file():
        sys.exit(
            f"Kein Lotti-Bündel unter {buendel} — liegt das Social-Repo woanders?\n"
            f"Aufruf: python scripts/lotti_uebernehmen.py <pfad-zum-social-repo>"
        )

    # ── Sprite-Bündel: Zielordner ist vollständig abgeleitet, also erst leeren —
    #    eine im Studio entfernte Regung soll hier kein Standbild zurücklassen.
    #    `momente/` (Szenen der Leerzustände, lotti-moment.tsx) steht nicht im
    #    Bündel und bleibt liegen.
    ziel = FRONTEND / "public" / "lotti"
    for alt in ziel.iterdir() if ziel.exists() else ():
        if alt.name != "momente":
            shutil.rmtree(alt) if alt.is_dir() else alt.unlink()
    shutil.copytree(buendel, ziel, dirs_exist_ok=True)
    with Image.open(ziel / "standbild-ruht.png") as still:
        kopf = still.convert("RGBA").crop(KOPF).resize((KOPF_PX, KOPF_PX), Image.Resampling.LANCZOS)
    kopf.save(ziel / "kopf.png", optimize=True)
    dateien = sorted(p.name for p in ziel.iterdir())

    # ── Modell-Dateien: wörtlich kopieren.
    for von, nach in MODELL_DATEIEN.items():
        (FRONTEND / nach).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / von, FRONTEND / nach)

    # ── Stempel-Abgleich: Bündel gegen Modell.
    verzeichnis = json.loads((ziel / "lotti.json").read_text())
    stempel = verzeichnis.get("modell", "?")
    modell_js = (FRONTEND / "lib" / "lotti" / "modell.js").read_text()
    m = re.search(r"MODELL_VERSION = '([^']+)'", modell_js)
    version = m.group(1) if m else "?"
    passt = stempel.startswith(version)

    print(f"Bündel:  {len(dateien)} Dateien nach web/frontend/public/lotti/")
    print(f"Modell:  {', '.join(MODELL_DATEIEN.values())}")
    print(f"Stempel: Blätter „{stempel}“, Modell „{version}“", end=" — ")
    if passt:
        print("passt.")
    else:
        print("PASST NICHT!")
        print(
            "  Am Modell wurde gedreht, ohne die Blätter neu zu backen.\n"
            "  Im Social-Repo:  node studio/sprites-blender.mjs\n"
            "                   node studio/sprites.mjs --bilder studio/build/blaetter --nach assets/lotti --standbilder\n"
            "                   node studio/jahreszeiten-backen.mjs\n"
            "  Danach dieses Skript noch einmal."
        )
    print(f"Regungen: {len(verzeichnis.get('regungen', {}))}")
    return {"dateien": len(dateien), "stempel_passt": passt}


if __name__ == "__main__":
    main()
