<p align="center">
  <a href="https://ratslotse.de">
    <img src="web/frontend/public/lotti/standbild-hebt-hand.png" alt="Lotti, Ratslotse's pilot gull, waving hello" width="220" height="220">
  </a>
</p>

<h1 align="center">Ratslotse</h1>

<p align="center">
  <strong>What is the city deciding — and what does it mean for you?</strong><br>
  Local politics in Oldenburg, Germany. Understandable, searchable and with sources.
</p>

<p align="center">
  <a href="https://ratslotse.de"><strong>Open Ratslotse →</strong></a>
  &nbsp; · &nbsp;
  <a href="https://ratslotse.de/docs">Documentation (German)</a>
  &nbsp; · &nbsp;
  <a href="https://ratslotse.de/changelog">What's new (German)</a>
</p>

<p align="center">
  <a href="https://github.com/Schereo/Ratslotse/actions/workflows/test.yml"><img src="https://github.com/Schereo/Ratslotse/actions/workflows/test.yml/badge.svg?branch=main" alt="Tests on main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-0764a6" alt="License: AGPL-3.0"></a>
</p>

---

Ratslotse opens up agendas, council templates and decisions from Oldenburg's
public council information system. You can follow topics, read up on decisions
and ask questions without having to work through individual minutes. Lotti, our
pilot gull, guides you through the application. The app itself is in German.

## Your way into city politics

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🔎 Research decisions</h3>
      <p>Search by keywords and topics, filter the results and read the related templates and minutes.</p>
    </td>
    <td width="50%" valign="top">
      <h3>💬 Ask questions</h3>
      <p>Get AI-assisted answers with references to the council documents. For longer questions there is an in-depth research mode.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>📅 Follow sessions</h3>
      <p>See what is coming up in the council and its committees, open agendas and follow supported council sessions live.</p>
    </td>
    <td width="50%" valign="top">
      <h3>🔔 Keep an eye on topics</h3>
      <p>Subscribe to committees and topics or bookmark templates. Notifications arrive by email or as push notifications in the app.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🗺️ See the connections</h3>
      <p>Profiles of people and parliamentary groups, topic overviews and the city map help you put decisions into context.</p>
    </td>
    <td width="50%" valign="top">
      <h3>💡 Get to know Oldenburg</h3>
      <p>Test your knowledge of the city in the quiz and discover new sides of Oldenburg's local politics.</p>
    </td>
  </tr>
</table>

Ratslotse is available as a website and as a native SwiftUI app for iPhone and
iPad. The budget section on the web is available to accounts with the
corresponding permission.

## With sources, to read up on

The basis is the publicly accessible information of the City of Oldenburg.
Ratslotse is an independent project and not an official service of the city.
AI helps with preparing, searching and explaining. Its answers can contain
mistakes; for the exact wording, the way therefore always leads to the source.
Missing or not yet published minutes limit the analysis.

## Contributing

You can report bugs, unclear texts and ideas via the
[issues](https://github.com/Schereo/Ratslotse/issues). For code and
documentation contributions, the [contributing guide](CONTRIBUTING.md) explains
the local setup, the checks and the way to a pull request.

| Start here | Contents |
| --- | --- |
| [Web application](web/README.md) | Backend, frontend and local development |
| [iOS app](ios/README.md) | SwiftUI project, tests and builds |
| [Technical documentation](https://ratslotse.de/docs/) | Architecture, data processing and operations (German) |
| [Recipes](RECIPES.md) | Recurring changes and the files they touch |
| [Project rules](AGENTS.md) | Workflow and technical requirements, as a map with links into `docs/rules/`; also reachable as `CLAUDE.md` |
| [Changelog](CHANGELOG.md) | Published changes (German) |

<details>
<summary><strong>For development: repository layout</strong></summary>

| Directory | Contents |
| --- | --- |
| `council/` | Fetching, processing and searching council data |
| `kern/` | Shared data storage, AI integration and notifications |
| `web/` | FastAPI backend and Next.js frontend |
| `ios/` | Native app for iPhone and iPad |
| `api/` | OpenAPI contract for the interface |
| `scripts/` | Development, data maintenance and operations |
| `tests/`, `eval/` | Automated tests and evaluation of AI quality |
| `kommunalwahl/` | Election programmes, candidate register and data for election night |
| `docs-site/` | Sources of the technical documentation |
| `docs/archiv/` | Historical planning documents |

</details>

The technical core is Python, SQLite with FTS5, FastAPI and Next.js. Language
models are connected via OpenRouter; the iOS app uses SwiftUI.

---

[Report a security vulnerability](SECURITY.md) ·
[Code of conduct](CODE_OF_CONDUCT.md) ·
[GNU AGPL-3.0](LICENSE)
