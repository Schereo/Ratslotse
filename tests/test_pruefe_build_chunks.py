"""Der Wächter gegen einen in sich unstimmigen Next-Build (``scripts/pruefe_build_chunks.py``)
und der Bau neben dem laufenden Server in beiden Deploys.

Hintergrund 15.09.2026: Prod lieferte ``/wahlabend`` als weiße Seite, weil
die vorgerenderte HTML ein Skript verlangte, das der Build nicht geschrieben
hatte — der Name kam aus dem alten Webpack-Cache. Deploy und Rauchprobe waren
grün. 08.11.2026 auf dev: dieselbe Ursache im CSS, die Schriftklassen am
``<html>`` standen in keinem verlinkten Stylesheet, alles in Times. Am selben
Tag fiel auf, dass jede Seite während des Deploys ungestaltet kam: Der Build
schrieb in das Verzeichnis, aus dem der alte Server auslieferte.

Diese Tests halten fest, dass der Wächter beide Fälle erkennt und einen
stimmigen Build in Ruhe lässt, und dass jeder Deploy neben dem laufenden
Server baut, prüft und erst unmittelbar vor dem Neustart umschaltet.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))

from scripts.pruefe_build_chunks import (  # noqa: E402
    blind_spots,
    html_font_classes,
    missing_files,
    undefined_font_classes,
)


def _build(tmp_path: Path, html: str, dateien: dict[str, str] | list[str]) -> Path:
    nxt = tmp_path / ".next"
    (nxt / "server" / "app" / "wahlabend").mkdir(parents=True)
    (nxt / "server" / "app" / "wahlabend.html").write_text(html, encoding="utf-8")
    if isinstance(dateien, list):
        dateien = {d: "//" for d in dateien}
    for d, inhalt in dateien.items():
        ziel = nxt / "static" / d
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(inhalt, encoding="utf-8")
    return nxt


HTML = ('<link rel="stylesheet" href="/_next/static/css/fb8ffdbd.css"/>'
        '<script src="/_next/static/chunks/app/wahlabend/page-7e835db6.js" async=""></script>'
        '<script src="/_next/static/chunks/main-app-1a2b.js"></script>')


def test_ein_stimmiger_build_hat_keine_befunde(tmp_path):
    nxt = _build(tmp_path, HTML, ["css/fb8ffdbd.css", "chunks/app/wahlabend/page-7e835db6.js", "chunks/main-app-1a2b.js"])
    assert missing_files(nxt) == []


def test_der_fall_vom_15_09_wird_erkannt(tmp_path):
    """Die Seite verlangt page-7e835db6, auf der Platte liegt page-8069d7d4."""
    nxt = _build(tmp_path, HTML, ["css/fb8ffdbd.css", "chunks/app/wahlabend/page-8069d7d4.js", "chunks/main-app-1a2b.js"])
    aus = missing_files(nxt)
    assert [v for _, v in aus] == ["/_next/static/chunks/app/wahlabend/page-7e835db6.js"]
    assert aus[0][0].name == "wahlabend.html"


def test_ein_fehlendes_stylesheet_zaehlt_auch(tmp_path):
    nxt = _build(tmp_path, HTML, ["chunks/app/wahlabend/page-7e835db6.js", "chunks/main-app-1a2b.js"])
    assert [v for _, v in missing_files(nxt)] == ["/_next/static/css/fb8ffdbd.css"]


# Dynamische Routen: Next schreibt den Verweis URL-kodiert, die Datei heißt
# im Klartext. Am 08.11.2026 hielt das den Dev-Deploy an (21 Phantom-Befunde).
DYNAMISCH_HTML = ('<script src="/_next/static/chunks/app/kommunalwahl/liste/%5Bliste%5D/page-7e4ed721.js"'
                  ' async=""></script>')


def test_ein_kodierter_verweis_findet_seine_datei(tmp_path):
    nxt = _build(tmp_path, DYNAMISCH_HTML, ["chunks/app/kommunalwahl/liste/[liste]/page-7e4ed721.js"])
    assert missing_files(nxt) == []


def test_ein_kodierter_verweis_ohne_datei_bleibt_ein_befund(tmp_path):
    nxt = _build(tmp_path, DYNAMISCH_HTML, ["chunks/app/kommunalwahl/liste/[liste]/page-0fff7c93.js"])
    assert [v for _, v in missing_files(nxt)] == [
        "/_next/static/chunks/app/kommunalwahl/liste/%5Bliste%5D/page-7e4ed721.js"]


# --- Schriftklassen (08.11.2026) -------------------------------------------

#: So sah das ``<html>`` auf dev aus — und so steht es in einem heutigen Build.
SCHRIFT_HTML = ('<!DOCTYPE html><html lang="de" class="__variable_d8ebd1 __variable_1243c3">'
                '<head><link rel="stylesheet" href="/_next/static/css/fb8ffdbdcb03c98b.css"'
                ' data-precedence="next"/></head><body class="min-h-screen"></body></html>')
NEU_CSS = (".__variable_d8ebd1{--font-inter:'__Inter_d8ebd1','__Inter_Fallback_d8ebd1'}"
           ".__variable_1243c3{--font-display:'__Bricolage_Grotesque_1243c3'}")
ALT_CSS = (".__variable_f367f3{--font-inter:'__Inter_f367f3'}"
           ".__variable_a4bae9{--font-display:'__Bricolage_Grotesque_a4bae9'}")


def test_schriftklassen_vom_html_tag():
    assert html_font_classes(SCHRIFT_HTML) == ["__variable_d8ebd1", "__variable_1243c3"]
    # Nur das <html>: Klassen weiter unten im Dokument zählen nicht.
    assert html_font_classes('<html lang="de"><body class="__variable_abc"></body></html>') == []
    assert html_font_classes("<html class='dark __variable_ab12'>") == ["__variable_ab12"]


def test_stimmige_schriftklassen_haben_keine_befunde(tmp_path):
    nxt = _build(tmp_path, SCHRIFT_HTML, {"css/fb8ffdbdcb03c98b.css": NEU_CSS})
    assert undefined_font_classes(nxt) == []
    assert missing_files(nxt) == []


def test_der_fall_vom_08_11_wird_erkannt(tmp_path):
    """Das CSS liegt da (die erste Prüfung ist zufrieden), definiert aber die
    Schriftklassen des VORIGEN Builds."""
    nxt = _build(tmp_path, SCHRIFT_HTML, {"css/fb8ffdbdcb03c98b.css": ALT_CSS})
    assert missing_files(nxt) == []
    aus = undefined_font_classes(nxt)
    assert [k for _, k in aus] == ["__variable_d8ebd1", "__variable_1243c3"]
    assert {s.name for s, _ in aus} == {"wahlabend.html"}


def test_nur_das_verlinkte_css_zaehlt(tmp_path):
    """Die Definition in einem Stylesheet, das die Seite nicht lädt, rettet sie nicht."""
    nxt = _build(tmp_path, SCHRIFT_HTML, {"css/fb8ffdbdcb03c98b.css": ALT_CSS, "css/anderes.css": NEU_CSS})
    assert [k for _, k in undefined_font_classes(nxt)] == ["__variable_d8ebd1", "__variable_1243c3"]


def test_ein_praefix_ist_keine_definition(tmp_path):
    """``.__variable_d8ebd1x`` definiert ``__variable_d8ebd1`` nicht."""
    css = ".__variable_d8ebd1x{--a:1}.__variable_1243c3{--b:2}"
    nxt = _build(tmp_path, SCHRIFT_HTML, {"css/fb8ffdbdcb03c98b.css": css})
    assert [k for _, k in undefined_font_classes(nxt)] == ["__variable_d8ebd1"]


def test_die_definition_darf_in_einem_von_mehreren_stylesheets_stehen(tmp_path):
    html = SCHRIFT_HTML.replace(
        "</head>", '<link rel="stylesheet" href="/_next/static/css/zwei.css"/></head>')
    nxt = _build(tmp_path, html, {
        "css/fb8ffdbdcb03c98b.css": ".__variable_d8ebd1{--a:1}",
        "css/zwei.css": ".x{}.__variable_1243c3{--b:2}",
    })
    assert undefined_font_classes(nxt) == []


def test_das_skript_meldet_den_fall_mit_exit_1(tmp_path):
    nxt = _build(tmp_path, SCHRIFT_HTML, {"css/fb8ffdbdcb03c98b.css": ALT_CSS})
    lauf = subprocess.run([sys.executable, str(WURZEL / "scripts" / "pruefe_build_chunks.py"), str(nxt)],
                          capture_output=True, text=True)
    assert lauf.returncode == 1
    assert ".__variable_d8ebd1" in lauf.stdout and "Times" in lauf.stdout


# --- Turbopack (seit Next 16) ----------------------------------------------

#: So schreibt Turbopack, Namen aus einem echten Build: Stylesheets neben den
#: Skripten unter ``chunks/``, die Schriftklassen als ``<hash>_variable``.
TURBO_HTML = ('<!DOCTYPE html><html lang="de" class="ec5Qua_variable T8-8DW_variable"><head>'
              '<link rel="stylesheet" href="/_next/static/chunks/17ptpyplti6wu.css" data-precedence="next"/>'
              '<script src="/_next/static/chunks/turbopack-2u1d16houkiyo.js" async=""></script>'
              '</head><body class="min-h-screen"></body></html>')
TURBO_CSS = ('.ec5Qua_variable{--font-inter:"Inter", "Inter Fallback"}'
             '.T8-8DW_variable{--font-display:"Bricolage Grotesque", "Bricolage Grotesque Fallback"}')
TURBO_DATEIEN = {"chunks/17ptpyplti6wu.css": TURBO_CSS, "chunks/turbopack-2u1d16houkiyo.js": "//"}


def test_ein_stimmiger_turbopack_build_hat_keine_befunde(tmp_path):
    nxt = _build(tmp_path, TURBO_HTML, TURBO_DATEIEN)
    assert missing_files(nxt) == []
    assert undefined_font_classes(nxt) == []
    assert blind_spots(nxt) == []


def test_turbopack_schriftklassen_werden_erkannt():
    """Ohne das hielte der Wächter die Schriftprüfung nach dem Sprung auf
    Next 16 für bestanden, weil er keine Klasse mehr fände, die er prüfen
    könnte."""
    assert html_font_classes(TURBO_HTML) == ["ec5Qua_variable", "T8-8DW_variable"]


def test_ein_fehlendes_stylesheet_unter_chunks_zaehlt(tmp_path):
    """Turbopack legt Stylesheets unter ``chunks/`` — das alte Muster sah dort
    nur Skripte."""
    nxt = _build(tmp_path, TURBO_HTML, ["chunks/turbopack-2u1d16houkiyo.js"])
    assert [v for _, v in missing_files(nxt)] == ["/_next/static/chunks/17ptpyplti6wu.css"]


def test_veraltete_turbopack_schriftklassen_werden_erkannt(tmp_path):
    alt = TURBO_CSS.replace("ec5Qua", "Zz9Alt").replace("T8-8DW", "Qq1-Alt")
    nxt = _build(tmp_path, TURBO_HTML, {**TURBO_DATEIEN, "chunks/17ptpyplti6wu.css": alt})
    assert missing_files(nxt) == []
    assert [k for _, k in undefined_font_classes(nxt)] == ["ec5Qua_variable", "T8-8DW_variable"]


def test_ein_waechter_der_nichts_erkennt_ist_nicht_gruen(tmp_path):
    """Benennt Next seine Dateien und Klassen noch einmal um, passen die Muster
    auf nichts mehr — und jede Prüfung bestünde leer. Genau so wäre der Sprung
    auf Turbopack durchgegangen."""
    html = ('<!DOCTYPE html><html lang="de" class="schrift-a schrift-b"><head>'
            '<link rel="stylesheet" href="/_next/assets/neu/abc.css"/></head><body></body></html>')
    nxt = _build(tmp_path, html, {})
    assert missing_files(nxt) == [] and undefined_font_classes(nxt) == []
    assert len(blind_spots(nxt)) == 2
    lauf = subprocess.run([sys.executable, str(WURZEL / "scripts" / "pruefe_build_chunks.py"), str(nxt)],
                          capture_output=True, text=True)
    assert lauf.returncode == 1
    assert "WÄCHTER BLIND" in lauf.stdout


def test_ein_stimmiger_build_meldet_exit_0(tmp_path):
    nxt = _build(tmp_path, TURBO_HTML, TURBO_DATEIEN)
    lauf = subprocess.run([sys.executable, str(WURZEL / "scripts" / "pruefe_build_chunks.py"), str(nxt)],
                          capture_output=True, text=True)
    assert lauf.returncode == 0, lauf.stdout


# --- Bauen neben dem laufenden Server --------------------------------------

#: Workflow → die Zeile, die den geprüften Build in Betrieb nimmt. Prod tauscht
#: ihn hinter der Wartungsbarriere gegen das Build-Verzeichnis der aktiven
#: Units und startet neu; dev übergibt ihn seit 12/2026 an Blau/Grün
#: (deploy/blaugruen/README.md), das ihn der neuen Farbe gibt. Prod tut das
#: ebenfalls, wenn sich kein Schema geändert hat (BLAUGRUEN).
BLAUGRUEN = ".venv/bin/python scripts/blaugruen.py deploy --build web/frontend/.next-build"
DEPLOYS = {
    "deploy.yml": 'mv web/frontend/.next-build "web/frontend/$next_dir"',
    "deploy-dev.yml": BLAUGRUEN,
}
UMSCHALTEN = DEPLOYS["deploy.yml"]
#: Wo der Build noch auf der VM entsteht, neben dem laufenden Server. dev baut
#: seit 12/2026 im Runner und packt auf der VM nur aus
#: (test_dev_baut_im_runner_und_packt_auf_der_vm_aus).
AUF_DER_VM = ["deploy.yml"]
#: Die Zeile, mit der Prod das Frontend neu startet (sudoers: je Unit einzeln).
NEUSTART_PROD = 'sudo /bin/systemctl restart "$web_unit"'


def _befehle(name: str) -> list[str]:
    """Die Befehlszeilen eines Workflows, ohne Kommentare und Leerzeilen."""
    text = (WURZEL / ".github" / "workflows" / name).read_text(encoding="utf-8")
    return [z.strip() for z in text.splitlines() if z.strip() and not z.strip().startswith("#")]


def _zeile(befehle: list[str], teil: str, genau: bool = False) -> int:
    treffer = [i for i, z in enumerate(befehle) if (z == teil if genau else teil in z)]
    assert len(treffer) == 1, f"{teil!r}: {len(treffer)} Treffer statt genau einem"
    return treffer[0]


def _frontend_build(befehle: list[str]) -> tuple[int, list[str]]:
    """Zeile und ganzer Befehl des Frontend-Builds. deploy.yml baut vorher
    auch die Technik-Doku mit ``npm run build`` — der Frontend-Build ist der,
    der den Kartenschlüssel einkompiliert."""
    for i, z in enumerate(befehle):
        if not z.endswith("npm run build"):
            continue
        befehl = [z]
        j = i - 1
        while j >= 0 and befehle[j].endswith("\\"):
            befehl.insert(0, befehle[j])
            j -= 1
        if any("NEXT_PUBLIC_CARTO_API_KEY=" in t for t in befehl):
            return i, befehl
    raise AssertionError("kein Frontend-Build (npm run build mit NEXT_PUBLIC_CARTO_API_KEY) gefunden")


@pytest.mark.parametrize("name", AUF_DER_VM)
def test_der_build_entsteht_neben_dem_laufenden_server(name):
    """``npm run build`` mit ``NEXT_DIST_DIR=.next-build`` — nie in ``.next``,
    aus dem der alte ``next start`` gerade ausliefert. Und leer begonnen: kein
    Webpack-Cache aus dem vorigen Lauf."""
    b = _befehle(name)
    build, befehl = _frontend_build(b)
    assert any(z.startswith("NEXT_DIST_DIR=.next-build") for z in befehl), befehl
    assert _zeile(b, "rm -rf .next-build", genau=True) < build - len(befehl) + 1
    # Der Cache des Builds wandert nicht ins ausgelieferte Verzeichnis.
    assert build < _zeile(b, "rm -rf .next-build/cache/webpack", genau=True)


#: Räumt die erzeugten Typen des laufenden Builds weg (im Ordner web/frontend).
ALTE_TYPEN = "rm -rf .next/types .next/dev/types"


def _tsconfig_prueft_den_laufenden_build() -> bool:
    tsconfig = json.loads((WURZEL / "web" / "frontend" / "tsconfig.json").read_text(encoding="utf-8"))
    return ".next/types/**/*.ts" in tsconfig["include"]


@pytest.mark.parametrize("name", AUF_DER_VM)
def test_die_typen_des_laufenden_builds_sind_vor_dem_build_weg(name):
    """Die tsconfig schließt ``.next/types`` ein. Der Build nach
    ``.next-build`` prüft damit auch die Routen-Typen des Builds, der gerade
    ausliefert — und scheitert an ihnen, sobald sie nicht zum neuen Stand
    passen: eine gelöschte Route, ein anderes Next (22.11.2026 auf dev,
    „Cannot find module 'next/types.js'")."""
    b = _befehle(name)
    build, befehl = _frontend_build(b)
    weg = [i for i, z in enumerate(b) if z == ALTE_TYPEN]
    assert weg and weg[0] < build - len(befehl) + 1, (
        f"{name}: vor dem Frontend-Build fehlt die Zeile `{ALTE_TYPEN}` — ohne sie "
        "bricht der Deploy ab, sobald eine Route wegfällt oder umzieht."
    )


def test_das_wegraeumen_der_alten_typen_hat_noch_einen_grund():
    """Die Gegenrichtung: Prüft die tsconfig ``.next/types`` nicht mehr mit,
    kann die Zeile aus beiden Workflows und dieser Test dazu weg."""
    assert _tsconfig_prueft_den_laufenden_build(), (
        f"web/frontend/tsconfig.json schließt .next/types nicht mehr ein: `{ALTE_TYPEN}` "
        "in deploy.yml ist überflüssig geworden."
    )


@pytest.mark.parametrize("name,umschalten", DEPLOYS.items())
def test_der_waechter_prueft_den_neuen_build_vor_dem_umschalten(name, umschalten):
    b = _befehle(name)
    build, _ = _frontend_build(b)
    waechter = _zeile(b, "scripts/pruefe_build_chunks.py web/frontend/.next-build")
    assert build < waechter < _zeile(b, umschalten, genau=True)


def test_umgeschaltet_wird_unmittelbar_vor_dem_neustart():
    """Prod: Zwischen Umschalten und Neustart liefert der alte Prozess aus dem
    NEUEN Verzeichnis aus. Das darf nur so lange dauern wie ein Zeilenwechsel:
    kein Befehl dazwischen, und das Wegräumen des alten Builds danach."""
    b = _befehle("deploy.yml")
    umschalten = _zeile(b, UMSCHALTEN)
    assert b[umschalten + 1] == NEUSTART_PROD
    assert b[umschalten - 1] == ('if [ -d "web/frontend/$next_dir" ]; then '
                                 'mv "web/frontend/$next_dir" web/frontend/.next-alt; fi')
    assert b[umschalten - 2] == "rm -rf web/frontend/.next-alt"
    assert b[umschalten + 2] == "rm -rf web/frontend/.next-alt"


def _dev_jobs() -> dict:
    workflow = yaml.safe_load((WURZEL / ".github" / "workflows" / "deploy-dev.yml").read_text(encoding="utf-8"))
    return workflow["jobs"]


def test_dev_baut_im_runner_und_packt_auf_der_vm_aus():
    """Seit 12/2026 baut der dev-Deploy das Frontend im Runner: ``next build``
    brauchte auf der VM in der Spitze rund 6 GB. Die VM bekommt den Build als
    Paket, packt ihn nach ``.next-build`` aus und prüft, dass er zum Commit
    gehört, auf dem sie gerade steht — erst dann übernimmt ihn Blau/Grün."""
    jobs = _dev_jobs()
    bauen = [s for s in jobs["build"]["steps"] if "npm run build" in s.get("run", "")]
    ssh = [s for s in jobs["deploy"]["steps"] if s.get("uses") == "./.github/actions/ssh"]
    assert len(bauen) == 1 and len(ssh) == 1
    with_ = ssh[0]["with"]
    skript = [z.strip() for z in with_["script"].splitlines() if z.strip() and not z.strip().startswith("#")]
    assert not [z for z in skript if "npm run build" in z or "next build" in z], (
        "deploy-dev.yml baut wieder auf der VM.")
    # Gebaut am Pfad der VM: Der Build trägt den Projektpfad in sich.
    assert 'app="/home/$VPS_USER/app"' in bauen[0]["run"]
    # Das Paket, das der Runner packt, ist das, das hinübergeht und ausgepackt wird.
    assert "$GITHUB_WORKSPACE/frontend-build.tgz" in bauen[0]["run"]
    assert with_["source"] == "frontend-build.tgz"
    assert skript[0] == "set -e"
    assert skript[1] == f"build_paket=~/{with_['target']}/frontend-build.tgz"
    auspacken = _zeile(skript, 'tar -xzf "$build_paket" -C web/frontend/.next-build', genau=True)
    assert skript[auspacken - 2:auspacken] == ["rm -rf web/frontend/.next-build", "mkdir web/frontend/.next-build"]
    commit = _zeile(skript, "web/frontend/.next-build/.commit")
    assert "${{ github.sha }}" in skript[commit]
    reset = _zeile(skript, "git reset --hard ${{ github.sha }}", genau=True)
    module = _zeile(skript, "scripts/install_frontend_modules.py web/frontend")
    assert reset < module < auspacken < commit < _zeile(skript, BLAUGRUEN, genau=True)


def test_dev_baut_ohne_den_deploy_schluessel():
    """Der Build führt fremden Code aus (npm-Install-Skripte, ``next build``).
    Im selben Job wie die SSH-Action könnte er deren ``run.sh`` umschreiben
    und bekäme so den Deploy-Schlüssel. Also: Build ohne Deploy-Secrets, und
    der Deploy-Job checkt nur ``.github/actions`` aus, baut nichts und prüft
    das Paket gegen die Prüfsumme des Build-Jobs."""
    jobs = _dev_jobs()
    build = yaml.safe_dump(jobs["build"])
    for geheim in ("SSH_PRIVATE_KEY", "VPS_KNOWN_HOSTS", "VPS_DEV_HOST", "VPS_PROXY", "./.github/actions/ssh"):
        assert geheim not in build, f"Der Build-Job sieht {geheim}."
    deploy = jobs["deploy"]
    assert deploy["needs"] == "build"
    checkouts = [s for s in deploy["steps"] if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert [c["with"].get("sparse-checkout") for c in checkouts] == [".github/actions"]
    # Das Artefakt kommt in ein eigenes Verzeichnis und VOR dem Checkout: Ins
    # Arbeitsverzeichnis entpackt, könnte es die SSH-Action ersetzen.
    downloads = [s for s in deploy["steps"] if str(s.get("uses", "")).startswith("actions/download-artifact@")]
    assert len(downloads) == 1
    assert downloads[0]["with"]["path"].startswith("${{ runner.temp }}/")
    assert deploy["steps"].index(downloads[0]) < deploy["steps"].index(checkouts[0])
    laeufe = " ".join(s.get("run", "") for s in deploy["steps"])
    assert "npm" not in laeufe and "node" not in laeufe
    pruefen = [s for s in deploy["steps"] if "sha256sum -c" in s.get("run", "")]
    ssh = [s for s in deploy["steps"] if s.get("uses") == "./.github/actions/ssh"]
    assert len(pruefen) == 1 and deploy["steps"].index(pruefen[0]) < deploy["steps"].index(ssh[0])
    assert pruefen[0]["env"]["SHA256"] == "${{ needs.build.outputs.sha256 }}"


def test_dev_startet_nichts_mehr_neu():
    """Seit Blau/Grün (12/2026) startet der dev-Deploy keinen Dienst neu: Die
    neue Farbe kommt neben der alten hoch, und die Weiche schaltet um. Ein
    `systemctl restart` hier hieße wieder Ausfall, und die alten Units sind
    auf der VM maskiert."""
    assert not [z for z in _befehle("deploy-dev.yml") if "systemctl restart" in z]


def test_prod_prueft_vor_dem_api_stopp_und_schaltet_nach_der_migration_um():
    """Die Reihenfolge ist der Sinn: Der Wächter nach ``npm run build``, vor
    ``systemctl stop nwz-web-api`` — danach wäre die API schon unten. Das
    Umschalten erst nach Migration und Vorprobe: Bricht der Cutover ab, läuft
    das Frontend heil auf dem alten Build weiter."""
    b = _befehle("deploy.yml")
    build, _ = _frontend_build(b)
    waechter = _zeile(b, "pruefe_build_chunks.py")
    stopp = _zeile(b, 'systemctl stop "$api_unit"')
    migration = _zeile(b, "scripts/prepare_release_databases.py")
    umschalten = _zeile(b, UMSCHALTEN)
    assert build < waechter < stopp < migration < umschalten
    assert b[waechter + 1] == "touch web/frontend/.next-build/.geprueft"
    # Der Weg ohne Ausfall bekommt denselben geprüften Build.
    assert waechter < _zeile(b, BLAUGRUEN, genau=True)


def test_der_rsync_laesst_die_build_verzeichnisse_in_ruhe():
    """Ohne Ausschluss UND Schutzregel räumt ``--delete`` sie weg — oder
    scheitert an ihnen mit Exit 23 (06.09.2026, node_modules)."""
    text = (WURZEL / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    for verz in (".next-build", ".next-alt"):
        assert f"--exclude 'web/frontend/{verz}/'" in text
        assert f"--filter 'P /web/frontend/{verz}/'" in text


def test_frontend_restart_schaltet_nur_einen_geprueften_build_ein():
    b = _befehle("ops-wartungsbarriere.yml")
    marke = _zeile(b, "if [ -f web/frontend/.next-build/.geprueft ]; then")
    waechter = _zeile(b, "scripts/pruefe_build_chunks.py web/frontend/.next-build")
    umschalten = _zeile(b, UMSCHALTEN)
    neustart = _zeile(b, 'sudo -n /bin/systemctl restart "$web_unit"')
    assert marke < waechter < umschalten < neustart


_NODE = shutil.which("node")


@pytest.mark.skipif(_NODE is None, reason="Node fehlt")
def test_next_config_nimmt_das_bauverzeichnis_nur_beim_bauen():
    """``next start`` muss ``.next`` lesen, auch wenn ``NEXT_DIST_DIR`` in
    seiner Umgebung stünde — sonst sucht der Dienst den Build in einem
    Verzeichnis, das das Umschalten gerade weggeräumt hat."""
    skript = (
        "const m = await import(process.argv[1]);"
        "const phasen = ['phase-production-build', 'phase-production-server', 'phase-development-server'];"
        "console.log(JSON.stringify(Object.fromEntries(phasen.map(p => [p, m.default(p).distDir ?? null]))));"
    )
    config = (WURZEL / "web" / "frontend" / "next.config.mjs").as_uri()

    def lauf(env_extra: dict[str, str]) -> dict[str, str | None]:
        env = {"PATH": "/usr/bin:/bin", **env_extra}
        aus = subprocess.run([_NODE, "--input-type=module", "-e", skript, config],
                             capture_output=True, text=True, env=env, check=True)
        return json.loads(aus.stdout)

    mit = lauf({"NEXT_DIST_DIR": ".next-build"})
    assert mit == {"phase-production-build": ".next-build",
                   "phase-production-server": None,
                   "phase-development-server": ".next-dev"}
    ohne = lauf({})
    assert ohne["phase-production-build"] is None
