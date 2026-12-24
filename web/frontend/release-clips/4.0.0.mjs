// Drehbücher für die Clips von Ratslotse 4.0.0, dem Neujahrs-Update — eines je
// Highlight aus kern/releases.py, dazu je eine Fassung fürs Telefon
// (`<name>-mobil`). Aufnahme: python scripts/release_clips.py web 4.0.0
// Was die Bühne (`stage`) kann, steht in scripts/release-clip.mjs, wie ein Clip
// erklärt, am Kopf von 3.0.0.mjs. Je Feature EIN Nutzen und EIN Aha:
//   sitzung — Nutzen „Eine Sitzung verstehen, ohne 40 Punkte zu lesen.“
//             Aha: der Verlauf auf einen Blick, je Punkt das Ergebnis.
//   punkt   — Nutzen „Wissen, wie etwas ausgegangen ist.“
//             Aha: Beschluss und Vorschlag untereinander, sie unterscheiden sich.
//   frage   — Nutzen „Nachfragen, ohne die Unterlagen zu lesen.“
//             Aha: kurze Antwort mit Zahl, ein Tipp auf die Quelle zeigt die Anlage.
//   thema   — Nutzen „Ein großes Thema von Anfang an verstehen.“
//             Aha: Bild, Stand, Verlauf und Haltungen auf einer Seite.
//
// Alle Szenen zeigen die echte Ratssitzung vom 21.12.2026 und die echte
// Themenseite zur Cäcilienbrücke; die KI-Antwort wird im Aufbau wirklich
// gestellt und im Clip wiedergegeben (`echteAntworten`).
//
// **Gestellt ist zweierlei**, beides damit der Clip zeigt, was man beim Release
// im Januar sieht: Der Browser steht auf dem 04.01.2027 (`datum`; aufgenommen
// wurde im Dezember, mit Schnee und Weihnachtsmütze), und „Heute“ zeigt den
// Bericht aus der Ratssitzung nicht mehr, der dort nur fünf Tage steht. Die
// Karte auf der Themenseite bleibt ohne Kacheln: Lokal fehlt der Schlüssel,
// jede Kachel trüge „API KEY REQUIRED“ (lib/basemap.ts).

const RAT = '/council/sitzung?ksinr=4715';
const punkt = (nr) => `/council/punkt?ksinr=4715&top=${encodeURIComponent(nr)}`;
const DATUM = '2027-01-04T10:00:00+01:00';
const BREIT = { width: 1280, height: 800 };

async function januar(page) {
  await page.route('**/api/council/session-report', (route) => route.fulfill({
    contentType: 'application/json', body: JSON.stringify({ found: false }),
  }));
  await page.route('**/*.basemaps.cartocdn.com/**', (route) => route.abort());
}

/** Echte Antworten aufheben und wiedergeben — wie in 3.0.0.mjs: Solange nicht
 *  `wiedergeben()` lief, geht jede Frage wirklich ans Modell. */
async function echteAntworten(page, muster) {
  const band = [];
  let abspielen = false;
  let naechste = 0;
  await page.route(muster, async (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    if (abspielen) return band[naechste] ? route.fulfill(band[naechste++]) : route.continue();
    const r = await route.fetch({ timeout: 180_000 });
    const aufnahme = { status: r.status(), headers: r.headers(), body: await r.body() };
    band.push(aufnahme);
    return route.fulfill(aufnahme);
  });
  return { wiedergeben(nr = 0) { abspielen = true; naechste = nr; }, get anzahl() { return band.length; } };
}

const geladen = (page) => page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
const mitNutzung = async (page, pause) => {
  const knopf = page.locator('button:has-text("KI nutzen, nicht merken"):visible');
  if (await knopf.count()) { await knopf.first().click(); await pause(0.8); }
};
/** Eine Karte in Lesehöhe rollen, damit Lupe und Untertitel Platz haben. */
const obenAn = async (ziel, abstand, pause) => {
  await ziel.evaluate((el, a) => window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - a, behavior: 'smooth' }), abstand);
  await pause(1.3);
};

// ---- Die Szenen; `mobil` unterscheidet nur den Weg und die Abstände ---------

async function sitzung({ page, goto, begin, click, look, pause, say, lupe, ohne }, mobil) {
  await januar(page);
  await goto('/dashboard');
  const reiter = page.locator('nav a:visible', { hasText: 'Sitzungen' }).first();
  await reiter.waitFor();
  await pause(1.0);
  await begin();
  say(mobil ? 'Unten auf „Sitzungen“' : 'Unter „Sitzungen“ stehen Rat und Ausschüsse');
  await pause(1.0);
  await click(reiter);
  const vergangen = page.locator('button:visible', { hasText: /^Vergangen$/ }).first();
  await ohne(async () => { await vergangen.waitFor(); await geladen(page); });
  await pause(0.5);
  say('„Vergangen“ zeigt die letzten Sitzungen');
  await click(vergangen);
  const rat = page.locator('main :is(a,button):visible', { hasText: /Rat/ }).filter({ hasText: /21/ }).first();
  await ohne(async () => { await rat.waitFor(); await geladen(page); });
  await pause(0.7);
  await click(rat);
  const kurs = page.locator(':text-is("Kurs der Sitzung"):visible').first();
  await ohne(async () => { await kurs.waitFor(); await geladen(page); });
  say('Der Verlauf zeigt jeden Punkt, von Beginn bis Schluss');
  if (mobil) await obenAn(kurs, 90, pause);
  await pause(2.2);
  if (!mobil) {
    say('Jede Station ist ein Punkt: worum es ging und wie es ausging');
    await look(page.locator('main a[aria-label*="Parkgebühren"]:visible').first());
    await pause(2.4);
  }
  const wichtig = page.locator(':text-is("Wichtig in dieser Sitzung"):visible').first();
  say('Darunter die wichtigsten Punkte');
  await obenAn(wichtig, mobil ? 90 : 120, pause);
  await pause(2.2);
  const essen = page.locator('main a:visible', { hasText: 'Mensen an den Grundschulen' }).first();
  say('… und die ganze Tagesordnung mit den Ergebnissen');
  await obenAn(essen, mobil ? 220 : 200, pause);
  await pause(2.8);
}

async function einPunkt({ page, goto, begin, click, pause, say, lupe, ohne }, mobil) {
  await januar(page);
  await goto(RAT);
  const karte = page.locator('main article a:visible', { hasText: 'Parkgebühren' }).first();
  await karte.waitFor();
  await obenAn(karte, mobil ? 260 : 420, pause);
  await pause(0.6);
  await begin();
  say('In jeder Sitzung führt ein Punkt auf seine eigene Seite');
  await pause(1.4);
  await click(karte);
  const ergebnis = page.locator('section[aria-labelledby="ergebnis"]:visible').first();
  await ohne(async () => { await ergebnis.waitFor(); await geladen(page); });
  await pause(0.8);
  say('Oben steht, was der Rat beschlossen hat');
  if (mobil) await obenAn(ergebnis, 110, pause);
  await lupe(ergebnis, { dauer: 4.0 });
  const vorschlag = page.locator('section[aria-labelledby="kurz"]:visible').first();
  say('Darunter, was vorher vorgeschlagen war');
  if (mobil) await obenAn(vorschlag, 110, pause);
  await lupe(vorschlag, { dauer: 3.8 });
  const tab = (name) => page.locator('[role=tab]:visible', { hasText: name }).first();
  say('„Vorgeschichte“: wo der Punkt schon beraten wurde');
  if (mobil) await obenAn(tab('Vorgeschichte'), 110, pause);
  await click(tab('Vorgeschichte'));
  await pause(2.2);
  say('„Unterlagen“: Vorlage und Anträge im Original');
  await click(tab('Unterlagen'));
  await pause(2.8);
}

async function frage({ page, goto, begin, click, type, pause, say, lupe, ohne }, mobil) {
  const text = 'Was kostet das Mittagessen künftig?';
  const nr = 'Ö 7.1';
  const feld = 'input[placeholder^="Deine Frage"]:visible, textarea[placeholder^="Deine Frage"]:visible';
  const senden = () => page.locator('button[aria-label="Frage stellen"]:visible, button[aria-label="Fragen"]:visible').first();
  const zitat = () => page.locator('[aria-label="Gespräch"] button[aria-label^="Anlage"]:visible').first();
  await januar(page);
  const band = await echteAntworten(page, '**/api/council/ask');

  // Aufbau: die Frage wirklich stellen, höchstens dreimal, und die kürzeste
  // Antwort zeigen. Alle drei sind echt; im Clip bleibt nur Zeit für eine kurze.
  const laengen = [];
  while (laengen.length < 3) {
    await goto(punkt(nr));
    await page.evaluate(() => sessionStorage.clear());
    await goto(punkt(nr));
    await mitNutzung(page, pause);
    await page.locator(feld).first().fill(text);
    await senden().click();
    await mitNutzung(page, pause);
    await zitat().waitFor({ timeout: 120_000 });
    await pause(2.5);
    const antwort = await page.locator('[aria-label="Gespräch"]:visible').first().innerText();
    laengen.push(antwort.length);
    console.error(`Antwort ${laengen.length} (${antwort.length} Zeichen): ${antwort.replace(/\s+/g, ' ')}`);
    if (antwort.length < 420) break;
  }
  if (band.anzahl !== laengen.length) throw new Error(`${band.anzahl} Antworten für ${laengen.length} Fragen`);
  band.wiedergeben(laengen.indexOf(Math.min(...laengen)));

  await page.evaluate(() => sessionStorage.clear());
  await goto(RAT);
  const karte = page.locator('main a:visible', { hasText: 'Mensen an den Grundschulen' }).first();
  await karte.waitFor();
  await obenAn(karte, mobil ? 260 : 300, pause);
  await pause(0.6);
  await begin();
  say('Öffne einen Punkt, der dich interessiert');
  await pause(1.2);
  await click(karte);
  await ohne(async () => { await page.locator(feld).first().waitFor(); await geladen(page); });
  await pause(0.7);
  say('Frag gleich hier, was du wissen willst');
  if (mobil) await obenAn(page.locator('#frag-den-rat:visible').first(), 110, pause);
  await type(page.locator(feld).first(), text);
  await pause(0.4);
  await click(senden());
  await ohne(() => zitat().waitFor({ timeout: 60_000 }));
  await pause(1.2);
  const antwort = zitat().locator('xpath=ancestor::*[self::p or self::div][1]');
  say('Die Antwort kommt aus den Unterlagen dieses Punkts');
  if (mobil) await obenAn(page.locator('[aria-label="Gespräch"]:visible').first(), 110, pause);
  await lupe(antwort, { dauer: 4.2 });
  say('Der Buchstabe führt zur Stelle, auf die sie sich stützt');
  await click(zitat());
  await pause(3.0);
}

async function thema({ page, goto, begin, click, look, pause, say, lupe, ohne }, mobil) {
  await januar(page);
  await goto('/dashboard');
  const menue = (name) => page.locator('nav :is(a,button):visible', { hasText: name }).first();
  await menue(mobil ? 'Mehr' : 'Suche').waitFor();
  await pause(1.0);
  await begin();
  say(mobil ? 'Unten auf „Mehr“, dann auf „Suche“' : 'Links auf „Suche“');
  await pause(1.0);
  if (mobil) { await click(menue('Mehr')); await pause(0.9); }
  await click(mobil ? page.locator('a:visible', { hasText: /^Suche/ }).first() : menue('Suche'));
  const reihe = page.locator('section[aria-labelledby="grosse-themen"]:visible').first();
  const kachel = reihe.locator('a[href*="thema?slug=caecilienbruecke"]').first();
  await ohne(async () => { await kachel.waitFor(); await geladen(page); });
  await pause(0.7);
  say('„Große Themen“ stehen da, bevor du etwas eingibst');
  if (mobil) await obenAn(reihe, 180, pause);
  await pause(2.4);
  say('Zum Beispiel die Cäcilienbrücke');
  await click(kachel);
  const titel = page.locator('main h1:visible').first();
  await ohne(async () => {
    await page.locator('[aria-label*="Schritten erreicht"]:visible').first().waitFor();
    await geladen(page);
  });
  await pause(1.0);
  say('Oben: was entsteht, wie weit es ist und wann es fertig sein soll');
  const stufen = page.locator('[aria-label*="Schritten erreicht"]:visible').first();
  if (mobil) await obenAn(titel, 90, pause);
  await lupe([titel, stufen, page.locator('main :text("voraussichtlich 2029"):visible').first()], { dauer: 4.0 });
  const sprung = (name) => page.locator('nav[aria-label="Auf dieser Seite"] a:visible', { hasText: name }).first();
  say('„Verlauf“: was bisher geschah');
  await click(sprung('Verlauf'));
  await pause(3.4);
  say('„Haltungen“: wer wofür stand');
  await page.locator('#haltungen').evaluate((el) => window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 80, behavior: 'smooth' }));
  await pause(3.6);
}

// ---- Die Drehbücher ----------------------------------------------------------

export default {
  sitzung: {
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=sessions', RAT],
    viewport: BREIT,
    titel: 'Die ganze Sitzung auf einen Blick',
    untertitel: 'Verlauf, wichtige Punkte und Ergebnisse',
    weg: ['Seitenleiste', 'Sitzungen', 'eine Sitzung'],
    app: ['Sitzungen', 'eine Sitzung'],
    farbe: 'primary',
    lotti: 'standbild-winkt.png',
    titelbild_lotti: 'standbild-zeigt-links.png',
    titelbild: 10,
    run: (stage) => sitzung(stage, false),
  },
  'sitzung-mobil': {
    mobil: true,
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=sessions', RAT],
    titel: 'Die ganze Sitzung auf einen Blick',
    untertitel: 'Verlauf, wichtige Punkte und Ergebnisse',
    weg: ['Sitzungen', 'eine Sitzung'],
    app: ['Sitzungen', 'eine Sitzung'],
    farbe: 'primary',
    lotti: 'standbild-winkt.png',
    run: (stage) => sitzung(stage, true),
  },
  punkt: {
    datum: DATUM,
    vorwaermen: [RAT, punkt('Ö 12.1')],
    viewport: BREIT,
    titel: 'Jeder Punkt hat seine eigene Seite',
    untertitel: 'Beschluss, Vorschlag und Unterlagen',
    weg: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'primary',
    lotti: 'standbild-liest.png',
    titelbild_lotti: 'standbild-hebt-hand.png',
    titelbild: 4,
    run: (stage) => einPunkt(stage, false),
  },
  'punkt-mobil': {
    mobil: true,
    datum: DATUM,
    vorwaermen: [RAT, punkt('Ö 12.1')],
    titel: 'Jeder Punkt hat seine eigene Seite',
    untertitel: 'Beschluss, Vorschlag und Unterlagen',
    weg: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'primary',
    lotti: 'standbild-liest.png',
    run: (stage) => einPunkt(stage, true),
  },
  frage: {
    datum: DATUM,
    vorwaermen: [RAT, punkt('Ö 7.1')],
    viewport: BREIT,
    titel: 'Frag den Rat direkt am Punkt',
    untertitel: 'Antworten aus den Unterlagen',
    weg: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'signal',
    lotti: 'standbild-erklaert.png',
    titelbild_lotti: 'standbild-hat-idee.png',
    run: (stage) => frage(stage, false),
  },
  'frage-mobil': {
    mobil: true,
    datum: DATUM,
    vorwaermen: [RAT, punkt('Ö 7.1')],
    titel: 'Frag den Rat direkt am Punkt',
    untertitel: 'Antworten aus den Unterlagen',
    weg: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'signal',
    lotti: 'standbild-erklaert.png',
    run: (stage) => frage(stage, true),
  },
  thema: {
    // Ohne `app`: Die gestalteten Themenseiten gibt es nur im Browser.
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=decisions', '/council/thema?slug=caecilienbruecke'],
    viewport: BREIT,
    titel: 'Neun große Themen',
    untertitel: 'Was entsteht, was geschah, wer wofür stand',
    weg: ['Seitenleiste', 'Suche', 'Große Themen'],
    farbe: 'gruen',
    lotti: 'standbild-staunt.png',
    titelbild_lotti: 'standbild-freut-sich.png',
    titelbild: 9,
    run: (stage) => thema(stage, false),
  },
  'thema-mobil': {
    mobil: true,
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=decisions', '/council/thema?slug=caecilienbruecke'],
    titel: 'Neun große Themen',
    untertitel: 'Was entsteht, was geschah, wer wofür stand',
    weg: ['Mehr', 'Suche', 'Große Themen'],
    farbe: 'gruen',
    lotti: 'standbild-staunt.png',
    run: (stage) => thema(stage, true),
  },
};
