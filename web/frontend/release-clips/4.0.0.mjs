// Drehbücher für die Clips von Ratslotse 4.0.0, dem Neujahrs-Update — eines je
// Highlight aus kern/releases.py, dazu je eine Fassung fürs Telefon
// (`<name>-mobil`). Aufnahme: python scripts/release_clips.py web 4.0.0
// Was die Bühne (`stage`) kann, steht in scripts/release-clip.mjs, wie ein Clip
// erklärt, am Kopf von 3.0.0.mjs. Je Feature EIN Nutzen und EIN Aha:
//   analyse — Nutzen „Sehen, wer im Rat sitzt und was ihn beschäftigt.“
//             Aha: ein eigenes Wort eintippen, und die Säulen zeigen seine Jahre.
//   thema   — Nutzen „Ein großes Thema von Anfang an verstehen.“
//             Aha: Bild, Stand, Verlauf und Haltungen auf einer Seite.
//   sitzung — Nutzen „Vor der Sitzung wissen, worum es geht.“
//             Aha: vom Verlauf zum Punkt, dort fragen, die Antwort nennt ihre Quelle.
//             (Bis 27.12.2026 drei Clips: Sitzung, Punkt und Frage. Für Tim ist
//             das ein Feature.)
//
// Alle Szenen zeigen echte Daten: die Analyse vom Dezember 2026, die Themenseite
// zur Cäcilienbrücke, die Ratssitzung vom 21.12.2026. Die KI-Antwort wird im
// Aufbau wirklich gestellt und im Clip wiedergegeben (`echteAntworten`).
//
// **Gestellt ist die Zeit.** „sitzung“ zeigt die Ratssitzung drei Tage vorher:
// als Vorbereitung, und weil im Januar noch keine Tagesordnung draußen ist.
// Browser und Backend stehen auf dem 18.12.2026, aus der Kopie der Datenbank ist
// entfernt, was erst danach kam (Ergebnisse aus der Übertragung, Bericht, sieben
// späte Unterlagen). Lotti trägt Schal statt Weihnachtsmütze. „analyse“ und
// „thema“ stehen im Browser auf dem 04.01.2027. Die Karte auf der Themenseite
// bleibt ohne Kacheln: Lokal fehlt der Schlüssel, jede Kachel trüge „API KEY
// REQUIRED“ (lib/basemap.ts).

import http from 'node:http';

const RAT = '/council/sitzung?ksinr=4715';
const punkt = (nr) => `/council/punkt?ksinr=4715&top=${encodeURIComponent(nr)}`;
const DATUM = '2027-01-04T10:00:00+01:00';
const VORHER = '2026-12-18T10:00:00+01:00';
const BREIT = { width: 1280, height: 800 };

async function januar(page) {
  await page.route('**/api/council/session-report', (route) => route.fulfill({
    contentType: 'application/json', body: JSON.stringify({ found: false }),
  }));
  await page.route('**/*.basemaps.cartocdn.com/**', (route) => route.abort());
}

/** Three days before the meeting — without Christmas: the clips run in January. */
async function vorher(page) {
  await page.addInitScript(() => localStorage.setItem('ratslotse:weihnachtsdeko-aus', '1'));
  await page.route('**/lotti/**/weihnachten/**', async (route) => {
    route.fulfill({ response: await route.fetch({ url: route.request().url().replace('/weihnachten/', '/winter/') }) });
  });
}

/** Echte Antworten aufheben und wiedergeben: Solange nicht `wiedergeben()`
 *  lief, geht jede Frage wirklich ans Modell. Played back in the pace they came
 *  in: until 28.12.2026 the whole answer was there at once, and the clip looked
 *  as if nobody ever had to wait (Tim). `route.fulfill` cannot stream, so the
 *  request goes to a small server that writes the pieces at their old times. */
async function echteAntworten(page, muster) {
  const band = [];
  let abspielen = null;
  const server = http.createServer(async (_, antwort) => {
    const { status, kopf, stuecke } = band[abspielen];
    antwort.writeHead(status, kopf);
    const los = Date.now();
    for (const { nach, daten } of stuecke) {
      await new Promise((r) => { setTimeout(r, Math.max(0, nach - (Date.now() - los))); });
      antwort.write(daten);
    }
    antwort.end();
  });
  await new Promise((r) => { server.listen(0, '127.0.0.1', r); });
  server.unref();
  await page.route(muster, async (route) => {
    const frage = route.request();
    if (frage.method() !== 'POST') return route.continue();
    if (abspielen !== null) return route.continue({ url: `http://127.0.0.1:${server.address().port}/` });
    const kopf = Object.fromEntries(Object.entries(await frage.allHeaders())
      .filter(([k]) => !/^(:|host$|connection$|content-length$|accept-encoding$)/.test(k)));
    const los = Date.now();
    const r = await fetch(frage.url(), { method: 'POST', headers: { ...kopf, 'accept-encoding': 'identity' }, body: frage.postData() });
    const stuecke = [];
    for await (const daten of r.body) stuecke.push({ nach: Date.now() - los, daten: Buffer.from(daten) });
    band.push({ status: r.status, kopf: { 'content-type': r.headers.get('content-type') }, stuecke });
    console.error(`Antwort in ${((Date.now() - los) / 1000).toFixed(1)} s, ${stuecke.length} Stücke`);
    return route.fulfill({ status: r.status, headers: band.at(-1).kopf, body: Buffer.concat(stuecke.map((x) => x.daten)) });
  });
  return { wiedergeben(nr = 0) { abspielen = nr; }, get anzahl() { return band.length; } };
}

const geladen = (page) => page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
const mitNutzung = async (page, pause) => {
  const knopf = page.locator('button:has-text("KI nutzen, nicht merken"):visible');
  if (await knopf.count()) { await knopf.first().click(); await pause(0.8); }
};
/** Until the text has stopped growing for a second: the answer is all there.
 *  Returns the seconds it stood still (`raffe`). */
const steht = (ziel) => ziel.evaluate((el) => new Promise((fertig) => {
  let laenge = -1, seit = 0;
  const uhr = setInterval(() => {
    if (el.innerText.length !== laenge) { laenge = el.innerText.length; seit = Date.now(); }
    else if (Date.now() - seit > 1000) { clearInterval(uhr); fertig((Date.now() - seit) / 1000); }
  }, 100);
}));
/** Eine Karte in Lesehöhe rollen, damit Lupe und Untertitel Platz haben. */
const obenAn = async (ziel, abstand, pause) => {
  await ziel.evaluate((el, a) => window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - a, behavior: 'smooth' }), abstand);
  await pause(0.8);
};

/** Am Telefon stehen die Reiter der Analyse oben: weich zurück. */
const nachOben = async (page, pause) => {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'smooth' }));
  await pause(0.7);
};

// ---- Die Szenen; `mobil` unterscheidet nur den Weg und die Abstände ---------

async function analyse({ page, goto, begin, click, look, type, pause, say, bei, lupe, ohne, opener, cover }, mobil) {
  await januar(page);
  await goto('/dashboard');
  const menue = (name) => page.locator('nav :is(a,button):visible', { hasText: name }).first();
  // Am Schreibtisch stehen die Unterseiten in der Seitenleiste, am Telefon über der Seite.
  const seite = (name) => page.locator(mobil ? 'main button:visible' : 'nav a:visible', { hasText: name }).first();
  await menue(mobil ? 'Mehr' : 'Analyse').waitFor();
  await pause(1.0);
  await begin();
  say(mobil ? 'Unten „Mehr“, dann „Analyse“' : 'Links auf „Analyse“');
  await pause(0.4);
  if (mobil) { await click(menue('Mehr')); await pause(0.8); }
  await click(mobil ? page.locator('a:visible', { hasText: /^Analyse/ }).first() : menue('Analyse'), { stumm: mobil });
  const buehne = page.locator('section[aria-labelledby="bewegung"]:visible').first();
  await ohne(async () => { await buehne.waitFor(); await geladen(page); });
  await pause(0.5);
  say('Was gerade öfter Thema ist');
  await obenAn(buehne, mobil ? 80 : 24, pause);
  await click(buehne.locator('button', { hasText: 'Klinikum' }).first());
  await pause(1.9);
  const wort = page.locator('input[aria-label="Wort eingeben"]:visible').first();
  say('Oder ein eigenes Wort suchen');
  await obenAn(wort, mobil ? 170 : 130, pause);
  await type(wort, 'Fahrrad');
  await click(page.locator('button[aria-label="Wort zählen"]:visible').first());
  await pause(2.2);
  say('Wer wie viele Sitze hat');
  if (mobil) await nachOben(page, pause);
  await click(seite('Parteien'), { stumm: true });
  // Der Bogen mit allen Sitzen, nicht eine einzelne Partei.
  const bogen = page.locator('main svg[aria-label^="Sitze:"]:visible').first();
  await ohne(async () => { await bogen.waitFor(); await geladen(page); });
  await pause(0.3);
  cover();
  if (mobil) { await obenAn(bogen, 140, pause); await bei(bogen); await opener(bogen); } else await look(bogen);
  await pause(1.6);
  const streit = page.locator('main button[aria-expanded]:visible', { hasText: 'Tempo 30 im ganzen Stadtgebiet' }).first();
  say('Programme im Vergleich');
  await obenAn(streit, mobil ? 200 : 260, pause);
  await lupe(streit, { dauer: 2.6 });
  say('Ratsmitglieder sortieren');
  if (mobil) await nachOben(page, pause);
  await click(seite('Personen'), { stumm: true });
  const ordnung = (name) => page.locator('main button:visible', { hasText: name }).first();
  await ohne(async () => { await ordnung('Ausschuss').waitFor(); await geladen(page); });
  await pause(1.6);
  await click(ordnung('Ausschuss'), { seite: mobil ? 'unten' : 'rechts' });
  say('Wer im Ausschuss sitzt');
  // Fünfzehn runde Tische, ein Punkt je Mitglied; ein Klick zeigt, wer dort sitzt.
  const tisch = page.locator('main button:visible', { hasText: /^Verkehr/ }).first();
  await ohne(async () => { await tisch.waitFor(); await geladen(page); });
  await obenAn(ordnung('Ausschuss'), mobil ? 100 : 40, pause);
  // Am Telefon passen nur drei Tische ins Bild; dort beginnt der Sitzbogen.
  if (!mobil) await opener(page.locator('main button:visible', { hasText: /^Kultur/ }).first());
  await pause(0.6);
  await click(tisch, { seite: 'oben' });
  await pause(2.4);
}

async function sitzung({ page, goto, begin, click, look, type, pause, say, bei, lupe, ohne, raffe, opener, cover }, mobil) {
  const text = 'Was kostet das Mittagessen künftig?';
  const nr = 'Ö 7.1';
  const feld = 'input[placeholder^="Deine Frage"]:visible, textarea[placeholder^="Deine Frage"]:visible';
  const senden = () => page.locator('button[aria-label="Frage stellen"]:visible, button[aria-label="Fragen"]:visible').first();
  // On the phone the field is one line that opens with a tap.
  const zeile = () => page.locator('button:visible', { hasText: 'Frag den Rat dazu' }).first();
  const zitat = () => page.locator('[aria-label="Gespräch"] button[aria-label^="Anlage"]:visible').first();
  await vorher(page);
  const band = await echteAntworten(page, '**/api/council/ask');

  // Aufbau: die Frage wirklich stellen, höchstens dreimal, und die kürzeste
  // Antwort zeigen. Alle drei sind echt; im Clip bleibt nur Zeit für eine kurze.
  const laengen = [];
  while (laengen.length < 3) {
    await goto(punkt(nr));
    await page.evaluate(() => sessionStorage.clear());
    await goto(punkt(nr));
    await mitNutzung(page, pause);
    if (mobil) await zeile().click();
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

  await goto('/dashboard');
  const reiter = page.locator('nav a:visible', { hasText: 'Sitzungen' }).first();
  await reiter.waitFor();
  await pause(1.0);
  await begin();
  say(mobil ? 'Unten auf „Sitzungen“' : 'Links auf „Sitzungen“');
  await pause(0.4);
  await click(reiter);
  const rat = page.locator(`main a[href*="ksinr=4715"]:visible`, { hasText: 'Zur Sitzung' }).first();
  await ohne(async () => { await rat.waitFor(); await geladen(page); });
  await pause(0.4);
  say('Die nächste Ratssitzung');
  // Weit genug oben: Auf der nächsten Seite steht der Zeiger sonst auf einem
  // Punkt des Verlaufs, und dessen Hinweis verdeckt ihn.
  await obenAn(rat, mobil ? 260 : 330, pause);
  await click(rat);
  const kurs = page.locator(':text-is("Kurs der Sitzung"):visible').first();
  await ohne(async () => { await kurs.waitFor(); await geladen(page); });
  say('Alle Punkte der Reihe nach');
  const verlauf = page.locator('main [aria-label*="Mensen"]:visible').first();
  const ganz = kurs.locator('xpath=../..');
  if (mobil) { await obenAn(kurs, 90, pause); await bei(ganz); await opener(ganz); }
  else {
    // Erst baut sich der Verlauf auf, dann zeigt der Zeiger auf einen Punkt daraus.
    await pause(1.4);
    await bei(ganz);
    await opener(ganz);
    cover();
    await pause(0.9);
    await look(verlauf, { rahmen: false });
  }
  await pause(1.8);
  const karte = page.locator('main a:visible', { hasText: 'Mensen an den Grundschulen' }).first();
  say('Einen Punkt öffnen');
  await obenAn(karte, mobil ? 260 : 300, pause);
  await click(karte);
  const kurz = page.locator('section[aria-labelledby="kurz"]:visible').first();
  await ohne(async () => { await kurz.waitFor(); await (mobil ? zeile() : page.locator(feld).first()).waitFor(); await geladen(page); });
  await pause(0.4);
  say('Worum es geht');
  if (mobil) await obenAn(kurz, 110, pause);
  await lupe(kurz, { dauer: 3.0 });
  say('Frag direkt hier nach');
  if (mobil) { await obenAn(zeile(), 170, pause); await click(zeile()); await pause(0.5); }
  await type(page.locator(feld).first(), text);
  await pause(0.3);
  await click(senden(), { stumm: true });
  await raffe(async () => {
    await zitat().waitFor({ timeout: 90_000 });
    return steht(page.locator('[aria-label="Gespräch"]:visible').first());
  }, { auf: 2.4, an: page.locator('section:has(#frag-den-rat):visible').first() });
  await pause(0.8);
  const antwort = zitat().locator('xpath=ancestor::*[self::p or self::div][1]');
  say('Antwort mit Quelle');
  if (mobil) await obenAn(page.locator('[aria-label="Gespräch"]:visible').first(), 110, pause);
  await lupe(antwort, { dauer: 4.0 });
  await click(zitat(), { stumm: true });
  await pause(2.4);
}

async function thema({ page, goto, begin, click, look, pause, say, bei, lupe, ohne, opener, cover, slide }, mobil) {
  await januar(page);
  await goto('/dashboard');
  const menue = (name) => page.locator('nav :is(a,button):visible', { hasText: name }).first();
  await menue(mobil ? 'Mehr' : 'Suche').waitFor();
  await pause(1.0);
  await begin();
  say(mobil ? 'Unten „Mehr“, dann „Suche“' : 'Links auf „Suche“');
  await pause(0.4);
  if (mobil) { await click(menue('Mehr')); await pause(0.9); }
  await click(mobil ? page.locator('a:visible', { hasText: /^Suche/ }).first() : menue('Suche'), { stumm: mobil });
  const reihe = page.locator('section[aria-labelledby="grosse-themen"]:visible').first();
  const kachel = reihe.locator('a[href*="thema?slug=caecilienbruecke"]').first();
  await ohne(async () => { await kachel.waitFor(); await geladen(page); });
  await pause(0.7);
  say('Neun große Themen');
  if (mobil) await obenAn(reihe, 180, pause);
  await bei(reihe, { vor: true });
  await pause(0.6);
  // Einmal durch die ganze Reihe: Ohne das sah man fünf von neun, am Telefon zwei.
  const band = reihe.locator('[role="list"]').first();
  await slide(band, { to: 1, dauer: mobil ? 5.0 : 3.6 });
  await pause(0.5);
  say('Zum Beispiel: Cäcilienbrücke');
  await slide(band, { to: 0, dauer: 1.1 });
  await click(kachel, { seite: 'unten' });
  const titel = page.locator('main h1:visible').first();
  await ohne(async () => {
    await page.locator('[aria-label*="Schritten erreicht"]:visible').first().waitFor();
    await geladen(page);
    // The photo fades in; without it the cover shows an empty head.
    await page.waitForFunction(() => [...document.querySelectorAll('main img')]
      .filter((i) => i.src.includes('/api/') && i.getClientRects().length && i.getBoundingClientRect().top < innerHeight)
      .every((i) => i.complete && i.naturalWidth));
    await pause(0.8);
  });
  cover();
  await opener(page.locator('main img:visible').first());
  await pause(1.3);
  say('Wie weit der Bau ist');
  const stufen = page.locator('[aria-label*="Schritten erreicht"]:visible').first();
  if (mobil) await obenAn(titel, 90, pause);
  await lupe([titel, stufen, page.locator('main :text("voraussichtlich 2029"):visible').first()], { dauer: 4.0 });
  const sprung = (name) => page.locator('nav[aria-label="Auf dieser Seite"] a:visible', { hasText: name }).first();
  say('Was bisher geschah');
  // Die Sprungleiste liegt am Schreibtisch am unteren Rand, unter dem Untertitel.
  if (!mobil) await obenAn(sprung('Verlauf'), 430, pause);
  await click(sprung('Verlauf'), { stumm: true });
  await pause(0.4);
  await bei(page.locator('#verlauf :is(h2,h3):visible').first(), { seite: mobil ? 'oben' : 'rechts' });
  await pause(2.6);
  say('Was die Fraktionen wollten');
  await page.locator('#haltungen').evaluate((el) => window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - 80, behavior: 'smooth' }));
  await pause(1.0);
  await bei(page.locator('#haltungen :is(h2,h3):visible').first(), { seite: mobil ? 'oben' : 'rechts' });
  await pause(2.6);
}

// ---- Die Drehbücher ----------------------------------------------------------

export default {
  analyse: {
    // Ohne `app`: Trends, Parteien und Personen sind bisher nur im Browser neu.
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=analysis', '/council?tab=analysis&sub=parties', '/council?tab=analysis&sub=personen'],
    viewport: BREIT,
    titel: 'Wer im Rat sitzt und was ihn beschäftigt',
    untertitel: 'Trends, Parteien und Personen',
    weg: ['Seitenleiste', 'Analyse'],
    farbe: 'primary',
    lotti: 'standbild-hat-idee.png',
    titelbild_lotti: 'standbild-zeigt-links.png',
    run: (stage) => analyse(stage, false),
  },
  'analyse-mobil': {
    mobil: true,
    datum: DATUM,
    vorwaermen: ['/dashboard', '/council?tab=analysis', '/council?tab=analysis&sub=parties', '/council?tab=analysis&sub=personen'],
    titel: 'Wer im Rat sitzt und was ihn beschäftigt',
    untertitel: 'Trends, Parteien und Personen',
    weg: ['Mehr', 'Analyse'],
    farbe: 'primary',
    lotti: 'standbild-hat-idee.png',
    run: (stage) => analyse(stage, true),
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
  sitzung: {
    datum: VORHER,
    vorwaermen: ['/dashboard', '/council?tab=sessions', RAT, punkt('Ö 7.1')],
    viewport: BREIT,
    titel: 'Vor der Sitzung wissen, worum es geht',
    untertitel: 'Verlauf, Unterlagen und Antworten',
    weg: ['Seitenleiste', 'Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'signal',
    lotti: 'standbild-winkt.png',
    titelbild_lotti: 'standbild-erklaert.png',
    run: (stage) => sitzung(stage, false),
  },
  'sitzung-mobil': {
    mobil: true,
    datum: VORHER,
    vorwaermen: ['/dashboard', '/council?tab=sessions', RAT, punkt('Ö 7.1')],
    titel: 'Vor der Sitzung wissen, worum es geht',
    untertitel: 'Verlauf, Unterlagen und Antworten',
    weg: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    app: ['Sitzungen', 'eine Sitzung', 'ein Punkt'],
    farbe: 'signal',
    lotti: 'standbild-winkt.png',
    run: (stage) => sitzung(stage, true),
  },
};
