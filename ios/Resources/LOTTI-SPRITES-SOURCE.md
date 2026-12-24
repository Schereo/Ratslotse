# Lotti-Spriteanimationen

Die Sprite-Sheets in `Assets.xcassets/LottiSprite*.imageset` stammen aus
dem Ratslotse-Social-Repository:

- Quelle: `ratslotse-social/assets/lotti/`
- Metadaten: `ratslotse-social/assets/lotti/lotti.json`
- Modell-Fingerabdruck: `2026-09-04 (1ra2kqk)`, Bilder aus Blender (22.12.2026)
- Kachelgröße der iOS-Fassung: 384 × 384 Pixel

Die Bilder rendert seit 12/2026 Blender (`studio/sprites-blender.mjs`), auf die
Blätter setzt sie `studio/sprites.mjs --bilder … --png` (384 px je Kachel; die
Gruppen heißen kern / zustaende / haltung / gesten / zeigen / symbole /
werkzeug). Sie werden
anschließend durch `ios/scripts/make_lotti_ios_sprites.swift` in ein kleines
Sheet pro Animation zerlegt. Dadurch bleibt eine groß dargestellte Lotti
scharf, ohne dass iOS für eine einzelne Regung den gesamten Atlas dekodieren
muss. Animationsbereiche, Bildraten, Schleifen und Haltebilder werden in
`LottiSpriteView.swift` aus den gemeinsamen Metadaten abgebildet.

Regeneration aus einem lokalen Checkout beider Repositories:

```sh
cd /pfad/zu/ratslotse-social
export BLENDER_PATH=…/Blender
node studio/sprites-blender.mjs
node studio/sprites.mjs --bilder studio/build/blaetter --png

cd /pfad/zu/kommunalwahl-scraper
swift ios/scripts/make_lotti_ios_sprites.swift \
  /pfad/zu/ratslotse-social/studio/build/web \
  ios/Resources/Assets.xcassets
```

## Die Standbilder `Lotti3D*`

Je Bild eine Szene aus `ratslotse-social/studio/szenen/`, gerendert mit
`node studio/portraet.mjs <szene> --proben 64 --breite 1080 --ohne-brauen --nach <bild>.png`:

| Asset | Szene |
|---|---|
| `Lotti3DWave` | `winkt` |
| `Lotti3DQuestions` | `fragen` |
| `Lotti3DReading` | `lesen` |
| `Lotti3DExplain` | `erklaeren` |
| `Lotti3DCelebrate` | `pose-jubel` |
| `Lotti3DChildren` | `ausschuss-jugend` |
