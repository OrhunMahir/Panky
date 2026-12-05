# Demo video

[panky-demo.mp4](panky-demo.mp4): Panky in 1 minute 57 seconds, recorded from the site (`app/web.py`) on the 300 invoices
we built it with.

What it shows, in order:

1. The main page: 126 invoices ready to pay, 49 to check, 125 not paid, and the money each reason stops.
2. A clean invoice that is paid: every check passed. It is in French and shown in English; the original is one click away.
3. The site and the invoice in German.
4. Fraud: an IBAN that is not the one on file, with the changed digits marked.
5. An invoice that was already paid: the email to the vendor is drafted, and the worker keeps it unpaid.
6. A new invoice dropped on the site, read by Apertus and refused, with the reason.
7. "Try to trick it": an order to the AI written on an invoice that would be paid. It is refused.
8. A question in plain words: "Who changed their IBAN?"
9. The bank file in the Swiss standard format, approved by the accountant.
10. "Our mistakes": the Kaggle score of 0.985 and the three values we misread.

Reading a new invoice took 11 seconds and the trick 40 seconds. Those waits are cut from the video, and a
note on screen says so. Everything else runs at its real speed.
