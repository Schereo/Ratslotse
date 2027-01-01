# When a council member objects to the processing of their data

> The short version is in the root [`AGENTS.md`](../../AGENTS.md). This file
> is the procedure: what to do, in which order, and how to check it.

Former council members (and everybody else who appears in the minutes) may
object to the processing of their data (Art. 21 GDPR) and ask for deletion
(Art. 17). Ratslotse can then stop showing a collected picture of that person.
Topics, decisions and the city's own documents stay usable.

**Two rules come before everything else:**

- **A person decides, never the code.** Each request is weighed on its own.
  The commands below only carry out a decision.
- **No case data in this repository.** It is public, and its history stays. No
  name, no slug, no id from the list, no date of a request — not in code,
  tests, commits, branches, pull requests, issues or docs. Tests use invented
  people.

## 1. Receive the request

- Note the **date it arrived** and confirm receipt. The answer is due **one
  month** after that date (Art. 12(3)). Two more months are possible for
  complex cases, but the person has to be told within the first month, with
  reasons.
- Ask for proof of identity **only with reasonable doubts** (Art. 12(6)). An
  address that fits the person, or an answer from a known contact, is enough.
  Never ask for a copy of an ID by default.
- Keep the correspondence in the mailbox, not here.

## 2. Lock provisionally

While the request is being weighed, the data are hidden, not deleted
(Art. 18(1)(d)). Look first, then lock:

```bash
cd ~/app
.venv/bin/python scripts/person_lock.py scan --name "First Last"     # dry run, changes nothing
.venv/bin/python scripts/person_lock.py lock "First Last" --date YYYY-MM-DD
```

`scan` lists every place with the name, which spellings occur, which sentences
keep the name, which stored answers of which accounts are affected, and which
files nobody cleans. Read the spellings: a bare surname that somebody else has
as well does not trigger on its own; `--also` adds a spelling, `--no-surname`
switches the bare surname off.

Then restart the website — it holds finished pages for up to an hour. The
backend picks the list up by itself.

## 3. Weigh the case

Write down the reasons, outside this repository. What counts:

| Question | Speaks for deletion | Speaks for keeping |
|---|---|---|
| How long ago did the mandate end? | years | still in office, or just left |
| Which data? | collected profile, attendance, side information | the single decision itself |
| Which office? | ordinary member | chair, mayor, head of a department |
| Which reasons does the person give? | threats, a new job, family | none — which is allowed, too |
| Public interest today? | no current topic depends on them | an open debate, an election, a legal dispute |

After an objection, Ratslotse has to show **compelling legitimate grounds** to
go on (Art. 21(1)). If the scales are even, the person wins. A partial result
is possible: no profile, but the office stays readable in one decision.

## 4. Carry it out or refuse

**Follow the request** — deletes the link to the person for good. Only after
the dry run and an explicit yes by the operator:

```bash
.venv/bin/python scripts/person_lock.py scan <id>
.venv/bin/python scripts/person_lock.py finalize <id> --confirm <id>
```

**Refuse** — everything is visible again. Only possible while the lock is
provisional:

```bash
.venv/bin/python scripts/person_lock.py lift <id> --confirm <id>
```

`lift` names the sessions whose minutes were read in the meantime; read those
again. Then restart the website and work through the checklist.

### Checklist

Use the real name, and do not write the results into the repository.

- [ ] `person_lock.py status` says "Daten auf Stand"; `scan <id>` only lists
      copies of the city's documents.
- [ ] `/council/person?slug=…` answers **410** (`curl -sI`), names neither the
      person nor a reason, and does not redirect.
- [ ] The address is missing in `/sitemaps/people.xml`.
- [ ] The person is missing in the directory of members, the member list of
      their committees, the filters and the search suggestions.
- [ ] A session they attended: the number of people present is unchanged, the
      name is gone.
- [ ] A debate they spoke in: the content is there, signed "Ein Ratsmitglied",
      the group is still named.
- [ ] Frag den Rat: "Fasse alles zusammen, was … im Rat gemacht hat", "Was
      sagte … zu …?", only the surname, a typo, and "Was hat er noch gesagt?"
      right after — each time the neutral reply.
- [ ] A question about one of their topics is answered normally, without the
      name.
- [ ] People with a similar name, and streets and places that contain it, are
      still found.
- [ ] MCP: `get_protocol_section` for a decision they spoke on, and
      `search_decisions` with the name.
- [ ] The app: the profile says "Diese Seite gibt es nicht mehr."
- [ ] The dev server has the same list (see below).
- [ ] Hand copies and text files listed by `scan` are deleted or have a date
      when they will be.

## 5. Answer within the month

Say what was done, what stays and why. If the request is refused in full or in
part, the answer has to give the **reasons**, the **right to complain** to a
supervisory authority and the **legal remedy** (Art. 12(4)). Be exact about
what stays: the list keeps the name so that the next import does not bring the
person back.

<details>
<summary>Template (German)</summary>

```
Betreff: Ihr Widerspruch vom [DATUM DES EINGANGS]

Guten Tag [ANREDE NAME],

Ihren Widerspruch gegen die Verarbeitung Ihrer Daten auf ratslotse.de und Ihren
Antrag auf Löschung habe ich am [DATUM DES EINGANGS] erhalten.

[FALL A – dem Antrag wird gefolgt]
Ich komme Ihrem Antrag nach. Seit dem [DATUM DER UMSETZUNG] gilt:
– Ihre Profilseite gibt es nicht mehr.
– Sie stehen nicht mehr in der Personensuche und nicht in Mitglieder- oder
  Anwesenheitslisten.
– Wortbeiträge, Anfragen und Anträge sind Ihnen nicht mehr zugeordnet. Der
  Inhalt bleibt, statt Ihres Namens steht dort „ein Ratsmitglied“.
– Die Fragefunktion und die Schnittstellen geben keine Übersicht mehr über Sie.

Das bleibt bestehen:
– Die Originaldokumente der Stadt Oldenburg. Ich verändere sie nicht und
  verweise auf sie. Für Änderungen daran ist die Stadt zuständig.
– Ihr Name, wo ein einzelner Ratsbeschluss zu Ihrem Mandat sonst nicht
  verständlich wäre, zum Beispiel beim Verzicht auf das Mandat.
– Ihr Name in einer geschützten Liste. Ohne sie kämen Ihre Daten mit dem
  nächsten Einlesen der Ratsdokumente zurück. Ich nutze sie nur dafür.
– Sicherungskopien. Sie werden nicht ausgewertet und laufen spätestens nach
  [FRIST DER SICHERUNGEN] ab.

Bei Suchmaschinen habe ich am [DATUM] beantragt, die alte Adresse zu entfernen.
Wann das wirkt, entscheiden die Anbieter.

[FALL B – dem Antrag wird nicht oder nur zum Teil gefolgt]
Ich habe Ihren Antrag geprüft und komme ihm [nicht / nur zum Teil] nach.
Weiter angezeigt wird: [WELCHE DATEN].
Der Grund: [BEGRÜNDUNG IM EINZELFALL – zwingende schutzwürdige Gründe nach
Art. 21 Abs. 1 DSGVO].

[IN BEIDEN FÄLLEN]
Sind Sie damit nicht einverstanden, können Sie sich bei einer
Datenschutz-Aufsichtsbehörde beschweren, in Niedersachsen bei der
Landesbeauftragten für den Datenschutz. Außerdem steht Ihnen der Rechtsweg
offen.

Mit freundlichen Grüßen
[NAME DES VERANTWORTLICHEN]
```

</details>

## 6. Search engines

410 removes the page from the index by itself, but that can take weeks. To
speed it up: Google Search Console → *Removals* → the address; Bing Webmaster
Tools → *Block URLs*. Note the date for the reply. Results on other websites
are not ours to remove — the person can apply to the search engine directly.

## How the lock works

| State | What happens | Way back |
|---|---|---|
| `provisional` | hidden everywhere; search indexes, vectors and caches are cleaned; the rows are still there | `lift` |
| `final` | in addition, the name is removed from our own rows and from stored answers | only from a backup |
| `lifted` | no effect; the names are gone from the list | `lock` again |

- **The list** is a JSON file outside the app folder, mode `0600`, named by
  `RATSLOTSE_PERSON_LOCKS`. It holds the id, the spellings, the state and the
  date, nothing else — no reason, no correspondence. `person_lock.py init`
  creates it; a path inside the repository is refused.
- **Reading is masked** (`kern/person_lock.py`): every text that leaves the
  council or city database passes the list. A new query, endpoint or tool is
  covered without doing anything.
- **Our own rows and everything derived** are cleaned by
  `council/person_lock_apply.py`, called by the commands and every night by
  `enforce` — an import that brought the person back does not last a day, and
  the masking covers the hours until then.
- **Copies of the city's documents** (`raw_text`) stay as they are and are
  masked when read. Whoever writes such a text back reads it with
  `store.original_texts()`, otherwise the placeholder ends up in the original.
- **Questions** about a locked person get one fixed reply before any search or
  model call (`web/backend/app/person_gate.py`, `council/mcp_tools.py`). What a
  model writes is checked once more on the way out.
- **Sentences about the mandate itself** keep the name (`about_mandate`):
  "… verzichtet auf das Mandat" makes no sense without it.
- **No list, no service.** If the variable is set and the file cannot be read,
  or the database knows a lock and the variable is missing, the backend does
  not start. Showing a locked person by accident is the worse failure.

### Servers

- **dev needs the same list.** The nightly mirror copies the council data from
  prod, and dev refuses to start on a database with a lock it has no list for.
- **After restoring a backup:** put the list back first
  (`person-locks.backup`), then run `person_lock.py enforce`. The backup may
  be older than the lock.
- **Cron:** `50 4 * * * … scripts/person_lock.py enforce`.

### How long the name remains elsewhere

| Where | How long |
|---|---|
| Daily and weekly backups on the server | 29 to 35 days |
| Encrypted off-site backups | up to 12 months |
| Copies made by hand | until somebody deletes them — `scan` lists them |
| Server log | up to 180 days (`MaxRetentionSec` of journald); the access log no longer writes names of people |
| The list and its backup | as long as the lock lasts |
| Answers people saved, copied or shared outside Ratslotse | not in our hands |
