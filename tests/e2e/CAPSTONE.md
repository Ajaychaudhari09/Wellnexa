# End-to-end capstone verification

The full acceptance runner makes changes to the **local synthetic demo only**. It refuses a non-loopback host, a normal-mode backend, and recognizable data from an earlier run. Use a fresh disposable test database and checkout; do not reset a database you want to keep.

1. Install the dependencies and Chromium from the repository root: `npm ci` and `npx playwright install chromium`. Install Tesseract with English language data and Poppler's `pdftotext`; confirm both work from the shell. On Windows PowerShell, use the same npm commands and place the Tesseract/Poppler binary directories on PATH.
2. Follow [the local setup](../../docs/LOCAL_RUN.md) to start a fresh local demo with PostgreSQL. Use a separate Compose project or disposable PostgreSQL instance, and make sure an existing project is not already using the chosen local ports. Run `npm run dev:demo` in one terminal. Do not point it at a hosted database.
3. In a second terminal run `npm run test:e2e:capstone`. The runner defaults to frontend `http://127.0.0.1:3000` and API `http://127.0.0.1:8000`. If using separate isolated ports, set `WELLNEXA_WEB_URL` and `WELLNEXA_API_URL` to those numeric loopback URLs. In PowerShell use `$env:WELLNEXA_WEB_URL = 'http://127.0.0.1:3000'` (and likewise for the API); in Bash use `export WELLNEXA_WEB_URL=http://127.0.0.1:3000`. For an existing Chromium binary, set `WELLNEXA_CHROMIUM_EXECUTABLE` to its absolute path.

The bundled PNGs in `fixtures/` are generated synthetic examples, not patient records. The runner uses actual Chromium UI controls for writes and checks visible results after reload and against the local API. It covers all ten patient modules, a separate doctor session, lab-only sharing and revocation, and JSON/PDF exports. It writes temporary private demo exports and deletes them at completion. External requests from the test browser are blocked. It does not establish real inbox delivery, physical phone camera/Health Connect pairing, or production behavior.

### Cross-module handoffs

| Source | What the browser checks downstream |
| --- | --- |
| Profile and fitness | Saved weight reaches the profile; fitness stats and nutrition, medicine, mood and appointment data feed Overview. |
| Report OCR | Edits do not write a clinical result before confirmation. Confirmed values reach Health records, its timeline and consented Nexa; imaging notes stay private and do not become numeric labs. |
| Doctor approval and prescription | A requested visit does not produce an appointment reminder until approval. The new prescription appears in Medicines without a reload, and a patient-confirmed schedule supports dose history, stock and refill reminders. |
| Nutrition and mood | The saved label serving reaches totals and Overview. With explicit saved-record opt-in, Nexa summarizes the logged food, fitness and mood values, but never the private journal text. |
| Record sharing | Doctors see only consented lab results, can return a note to Health records, and lose access after revocation. |

The separate `cross-module-reminders.spec.ts` covers the meal, exercise and wellness reminder shortcuts through save and stop. `workspace-navigation.spec.ts` covers refreshing after a mutation and isolating reads across sign-outs and role switches.
