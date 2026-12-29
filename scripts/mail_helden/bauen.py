"""Mail-Helden bauen: 3D-Szenen → fertige E-Mail-Banner.

Jeder Anlass hat eine eigene kleine Szene am Hafen. Beschrieben sind sie als
kurze Python-Funktionen im Repo ``ratslotse-social``
(``studio/blender/zeichen_mail.py``): Figur, Dinge und Licht kommen aus
demselben Baukasten wie die Bilder der Themen, damit Lotti überall dieselbe
ist. Dieses Skript rendert sie dort, rundet die oberen Ecken und legt das
Ergebnis als ``web/frontend/public/mail/held-*.png`` ab (600×210 CSS-px,
geliefert in 2×). Die E-Mails nennen die Bilder über ``APP_BASE_URL``.

Läuft nur auf einem Rechner mit dem Studio-Checkout — die fertigen Banner sind
eingecheckt, der Server braucht dieses Skript nie.

    .venv/bin/python scripts/mail_helden/bauen.py             # nur Ecken und Farben
    .venv/bin/python scripts/mail_helden/bauen.py --rendern   # erst rendern (rund 1 min)
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent.parent
ZIEL = REPO / "web" / "frontend" / "public" / "mail"
sys.path.insert(0, str(REPO))

from kern.digest_email import HELDEN  # noqa: E402

# Der Studio-Checkout (privates Repo ratslotse-social) — nur zum Rendern nötig.
STUDIO = Path(os.environ.get("LOTTI_STUDIO", Path.home() / "Documents" / "ratslotse-social" / "studio"))
BLENDER = os.environ.get(
    "BLENDER_PATH", str(STUDIO / "build/werkzeuge/Blender.app/Contents/MacOS/Blender"))
RENDER = STUDIO / "build" / "mail"

# Banner: 600×210 CSS-px, gebaut in 2× für scharfe Retina-Darstellung.
BREITE, HOEHE = 1200, 420
ECKRADIUS = 36  # 2× der 18px-Kartenrundung der Mail-Hülle


def rendern() -> None:
    """Die Figuren als Blend-Datei ausgeben und alle Szenen in einem Lauf rendern."""
    figuren = STUDIO / "build" / "reel"
    subprocess.run(["node", str(STUDIO / "blender.mjs"), "export",
                    str(STUDIO / "szenen" / "reel-posen.json"), "--out", str(figuren)],
                   cwd=STUDIO.parent, check=True)
    subprocess.run([BLENDER, "-b", str(figuren / "reel-posen.blend"),
                    "--python", str(STUDIO / "blender" / "zeichen.py"), "--", str(RENDER),
                    "--satz", "mail", "--format", f"{BREITE}x{HOEHE}", "--proben", "96"],
                   check=True)


def _klein(bild: Image.Image) -> Image.Image:
    """256 Farben mit runden oberen Ecken — das Banner sitzt oben in der
    Mail-Karte, unten läuft die Karte weiter.

    Pillow streut die Farben nur, wenn die Palette schon feststeht, und nur
    ohne Alphakanal; sonst bekommen weiche Verläufe sichtbare Stufen. Deshalb
    erst 240 Farben wählen, dann streuen. Die übrigen 16 Plätze der Palette
    tragen die Ecken: die Himmelsfarbe von durchsichtig bis fast deckend."""
    voll = bild.convert("RGB")
    farben = voll.quantize(240, method=Image.Quantize.MAXCOVERAGE, kmeans=1)
    klein = voll.quantize(palette=farben, dither=Image.Dither.FLOYDSTEINBERG)
    # Die Maske in doppelter Größe, damit der Bogen glatt ist.
    maske = Image.new("L", (BREITE * 2, HOEHE * 2), 0)
    ImageDraw.Draw(maske).rounded_rectangle(
        (0, 0, BREITE * 2 - 1, HOEHE * 2 + 4 * ECKRADIUS), 2 * ECKRADIUS, fill=255)
    maske = maske.resize((BREITE, HOEHE), Image.Resampling.LANCZOS)
    stufen = maske.point([240 + a // 16 for a in range(256)])
    klein.paste(stufen, mask=maske.point([255 if a < 248 else 0 for a in range(256)]))
    palette = (klein.getpalette() or [])[:240 * 3]
    himmel = voll.crop((ECKRADIUS, 2, ECKRADIUS + 1, 3)).tobytes()
    klein.putpalette(palette + [0] * (240 * 3 - len(palette)) + list(himmel) * 16)
    klein.info["transparency"] = bytes([255] * 240 + [i * 16 for i in range(16)])
    return klein


def fertigstellen(name: str) -> Path:
    ZIEL.mkdir(parents=True, exist_ok=True)
    ziel = ZIEL / f"held-{name}.png"
    _klein(Image.open(RENDER / f"{name}.png")).save(ziel, optimize=True)
    return ziel


def main() -> None:
    if "--rendern" in sys.argv:
        rendern()
    fehlend = [n for n in HELDEN if not (RENDER / f"{n}.png").exists()]
    if fehlend:
        sys.exit(f"Renders fehlen ({', '.join(fehlend)}) — erst mit --rendern laufen lassen.")
    for name in HELDEN:
        ziel = fertigstellen(name)
        print(f"{name}: {ziel.stat().st_size // 1024} KiB → {ziel.relative_to(REPO)}")


if __name__ == "__main__":
    main()
