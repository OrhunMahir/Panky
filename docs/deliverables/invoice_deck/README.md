# Invoice pitch deck

The pitch as one invoice on an accountant's desk: each slide is one box of the invoice, the camera flies there, and the invoice gets damaged beat by beat. At the end Panky scans it, fills its report with the measured facts and stamps PAY!

- `panky_invoice_pitch.html`: the deck, one offline file. Open it in Chrome.
  - Pitch 1 (7 min, 10 beats): open the file as it is.
  - Finals (5 min, 8 beats): add `#finals` to the address.
  - Keys: → / Space = next, ← = back, N = speaker notes, F = fullscreen, 0–9 = jump.
- `Panky_Pitch_Invoice.pdf`: the 10 beats of Pitch 1 as a PDF (4K frames).
- `speaker_notes.md`: notes and timings for both talks, plus ready Q&A answers.
- `source/`: build files. `npm i three esbuild qrcode @fontsource/inter-tight @fontsource/ibm-plex-mono @fontsource/caveat`, then `node build.mjs` (writes `dist/panky_invoice_pitch.html`). Copy is in `src/content.js` and `src/svg.js`.

Numbers come from the team's fact sheet only; estimates carry "≈". The invoice's UID and IBAN are fictitious.
