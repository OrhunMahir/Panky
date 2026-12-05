# Judging session 2 (partner jury): the Panky story

For the finals jury, who will want a plain explanation of what we built, why it matters and how it is used. Five
minutes and one question. Numbers and their sources are in `docs/JUDGING_TECHNICAL.md`.

## The problem in one breath

Every Swiss company pays supplier invoices. Someone opens each PDF, types the IBAN, the amount and the reference
into the accounting system, checks that the supplier is real, that the invoice was not paid already and that the
bank account is the one on file. It takes about nine minutes and costs about CHF 9 per invoice. It is boring, it
is error-prone, and it is exactly where invoice fraud happens: "our bank details have changed".

In this challenge the clerk who knew the rules has left. Only 400 past decisions and a partial company database
remain. Panky had to learn the rules from those decisions and apply them to new invoices in four languages, clean
PDFs, scans and phone photos.

## What Panky does

Panky is an invoice inbox. For every invoice it gives back:
1. the fields a payment needs, exactly as printed, and
2. **pay** or **not pay**, with a reason a person can read: "not pay: the IBAN differs from the one on file",
   "pay: known supplier, account on file, not paid before, VAT adds up".

The clerk approves the clean invoices in one click and spends their time only on the refused ones, where the
reason is already written down.

## How it works, in one picture

**Several readers, one judge, and rules a person can audit.**

- Four independent readers look at each page: three text-recognition passes and an open vision model that
  transcribes the page. Each one makes different mistakes.
- **Apertus**, the Swiss open language model, reads each transcription and fills in every field.
- **Plain code decides**, not the AI: it checks the bank account's check digits, looks the supplier up in the
  company's records, checks the paid history, the blacklist and the VAT arithmetic, and only pays when the
  readers agree.

Because the decision is code, an invoice cannot talk the system into paying: we planted hidden instructions in
tampered invoices and all 24 attacks were refused. When a page cannot be read, Panky refuses rather than pays.

## How well it works

- On the competition's public leaderboard Panky scores **1.00000**: every field and every decision right on the
  scored invoices.
- We measured honestly: rules were tuned on 300 invoices, confirmed on 100 kept aside, and stress-tested on
  damaged copies, with every run logged with its code version. On all 400 labelled invoices the decisions of the
  three text-recognition readers are all right.
- Every result can be rebuilt from the repository with one command, without any AI server, byte for byte.

## Why it matters

- **Time:** about CHF 130,000–148,000 a year of clerk time for a company with 20,000 invoices (estimate).
- **Fraud:** the most common invoice fraud, a changed bank account, is caught on every invoice, including at 5 pm
  on a Friday.
- **Trust:** every decision comes with its reason, so the manager who signs the payment run and the auditor can
  see why.
- **Sovereignty:** everything is open and can run inside the company or on Swiss infrastructure. Supplier bank
  details never have to leave the building. That is something a US cloud API cannot offer a Swiss hospital,
  bank or public office.

## Can it run for real?

- **Speed:** about 45 seconds per invoice measured on one laptop, about half a minute with the steps in parallel;
  **1,000 invoices per hour** with one server of two GPUs (estimate from measured parts). A single laptop handles
  a few hundred per hour, enough for a company with 80 invoices a day.
- **Cost:** about one to two cents of compute per invoice, against about CHF 9 by hand.
- **Lighter version:** without the vision model it needs one GPU less and still scores 0.99792. A small company
  can run the small Apertus model on a single office GPU or a nightly batch.

## Who buys it

- Swiss SMEs with an accounts-payable team.
- Fiduciaries (Treuhand) who book invoices for many small clients and carry the risk of paying a fake one.
- Accounting software vendors (Abacus, Bexio, SAP partners) who want a "read and check" step in their inbox.
- Public bodies and regulated firms that must keep data in Switzerland.

Price idea: CHF 0.50–1.00 per invoice, or a yearly licence for on-premise use. The customer keeps more than 85% of
the saving.

## What comes next

- Send only the unclear invoices to a person (when the readers disagree), auto-approve the rest.
- Read e-invoices (QR-bill, eBill, Peppol) directly, with no recognition step at all.
- Learn from every correction the clerk makes, so a smaller model can take over and everything fits on one GPU.
- Write the approved payments straight into the bank file (ISO 20022) or the accounting system.

## Likely question and a short answer

- *"Isn't the vision model doing Apertus' job?"* No. It only copies the text of the page, like a scanner's text
  recognition. Apertus reads that text and gives every field; code makes every decision. The organisers allowed
  it, and without it we still score 0.99792.
- *"What happens with a supplier it has never seen?"* It refuses and says why ("unknown supplier"); in a product
  that opens an onboarding task. Paying an unknown supplier automatically is the fraud we want to stop.
- *"What if it is wrong?"* It is built to fail safe: when unsure it refuses and a person looks. A wrong refusal costs
  a phone call; a wrong payment costs money.
