"""The words of the site in its four languages. German follows Swiss spelling, as the invoices do.

`t()` gives an English text in the language of the person who is looking at the page.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

LANGUAGES = {"en": "English", "de": "Deutsch", "fr": "Français", "it": "Italiano"}
NAMES = {"en": "English", "de": "German", "fr": "French", "it": "Italian"}
MONTHS = {
    "en": "January February March April May June July August September October November December",
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
}
current: ContextVar[str] = ContextVar("language", default="en")


def t(text: str, **values: object) -> str:
    found = WORDS.get(text)
    if found and current.get() != "en":
        text = found[("de", "fr", "it").index(current.get())]
    return text.format(**values) if values else text


def month(number: int) -> str:
    return MONTHS[current.get()].split()[number - 1]


@contextmanager
def speaking(language: str) -> Iterator[None]:
    token = current.set(language)
    try:
        yield
    finally:
        current.reset(token)


# English: German, French, Italian
WORDS = {
    "English": ("Englisch", "anglais", "inglese"),
    "German": ("Deutsch", "allemand", "tedesco"),
    "French": ("Französisch", "français", "francese"),
    "Italian": ("Italienisch", "italien", "italiano"),
    "Language": ("Sprache", "Langue", "Lingua"),
    "{day} {month} {year}": ("{day}. {month} {year}",) + 2 * ("{day} {month} {year}",),
    # Main page
    "Find a vendor or invoice number": (
        "Lieferant oder Nummer suchen",
        "Chercher un fournisseur ou un numéro",
        "Cerca un fornitore o un numero",
    ),
    "{count} ready to pay": (
        "{count} zahlungsbereit",
        "{count} prêtes à payer",
        "{count} pronte da pagare",
    ),
    "No amount": ("Kein Betrag", "Aucun montant", "Nessun importo"),
    "{count} invoices": ("{count} Rechnungen", "{count} factures", "{count} fatture"),
    "and": ("und", "et", "e"),
    "In CHF, with 1 euro as {rate}. An invoice with two reasons counts in both.": (
        "In CHF, 1 Euro als {rate}. Eine Rechnung mit zwei Gründen zählt bei beiden.",
        "En CHF, 1 euro valant {rate}. Une facture avec deux motifs compte dans les deux.",
        "In CHF, 1 euro pari a {rate}. Una fattura con due motivi conta in entrambi.",
    ),
    "Try to trick it": ("Können Sie es täuschen?", "Essayez de le tromper", "Provi a ingannarlo"),
    "Your bank files": ("Ihre Bankdateien", "Vos fichiers bancaires", "I suoi file bancari"),
    "{count} in a bank file": (
        "{count} in einer Bankdatei",
        "{count} dans un fichier bancaire",
        "{count} in un file bancario",
    ),
    # Payments
    "Pay the invoices": ("Rechnungen bezahlen", "Payer les factures", "Pagare le fatture"),
    "Pay from this account (IBAN)": (
        "Von diesem Konto zahlen (IBAN)",
        "Payer depuis ce compte (IBAN)",
        "Pagare da questo conto (IBAN)",
    ),
    "Create bank file": (
        "Bankdatei erstellen",
        "Créer le fichier bancaire",
        "Crea il file bancario",
    ),
    "Upload the bank file in your e-banking. Nothing is paid until you approve it there.": (
        "Laden Sie die Bankdatei im E-Banking hoch. Bezahlt wird erst, wenn Sie sie dort freigeben.",
        "Importez le fichier bancaire dans votre e-banking. Rien n’est payé avant votre validation.",
        "Carichi il file bancario nell’e-banking. Nulla viene pagato finché non lo approva lì.",
    ),
    "Only the bank can read that file. To see the payments yourself, open the Excel list.": (
        "Diese Datei ist nur für die Bank. Um die Zahlungen zu sehen, öffnen Sie die Excel-Liste.",
        "Ce fichier est fait pour la banque. Pour voir les paiements, ouvrez la liste Excel.",
        "Questo file è solo per la banca. Per vedere i pagamenti, apra la lista Excel.",
    ),
    "This account belongs to a vendor. Enter your own.": (
        "Dieses Konto gehört einem Lieferanten. Geben Sie Ihr eigenes ein.",
        "Ce compte appartient à un fournisseur. Saisissez le vôtre.",
        "Questo conto è di un fornitore. Inserisca il suo.",
    ),
    "When it is paid": ("Wann bezahlt wird", "Dates de paiement", "Quando si paga"),
    "No invoice is waiting to be paid.": (
        "Keine Rechnung wartet auf Zahlung.",
        "Aucune facture n’attend d’être payée.",
        "Nessuna fattura è in attesa di pagamento.",
    ),
    "Pay these by hand": ("Von Hand bezahlen", "À payer à la main", "Da pagare a mano"),
    "Bank file": ("Bankdatei", "Fichier bancaire", "File bancario"),
    "Excel list": ("Excel-Liste", "Liste Excel", "Lista Excel"),
    "Not uploaded to the bank? Then undo": (
        "Nicht bei der Bank hochgeladen? Dann rückgängig machen",
        "Pas envoyé à la banque? Alors annuler",
        "Non caricato in banca? Allora annulla",
    ),
    "Ask Apertus about the invoices": (
        "Apertus zu den Rechnungen fragen",
        "Interroger Apertus sur les factures",
        "Chiedere ad Apertus delle fatture",
    ),
    "Ask": ("Fragen", "Demander", "Chiedi"),
    "Apertus is thinking…": ("Apertus denkt nach…", "Apertus réfléchit…", "Apertus sta pensando…"),
    "I can only answer questions about the invoices and past payments.": (
        "Ich kann nur Fragen zu den Rechnungen und früheren Zahlungen beantworten.",
        "Je ne peux répondre qu’aux questions sur les factures et les paiements passés.",
        "Posso rispondere solo a domande sulle fatture e sui pagamenti passati.",
    ),
    "Nothing was paid before.": (
        "Bisher wurde nichts bezahlt.",
        "Rien n’a été payé jusqu’ici.",
        "Finora non è stato pagato nulla.",
    ),
    "Paid {count} times": ("{count}-mal bezahlt", "Payé {count} fois", "Pagato {count} volte"),
    "Paid once": ("Einmal bezahlt", "Payé une fois", "Pagato una volta"),
    "No invoice fits.": (
        "Keine passende Rechnung.",
        "Aucune facture ne correspond.",
        "Nessuna fattura corrisponde.",
    ),
    "1 invoice": ("1 Rechnung", "1 facture", "1 fattura"),
    "More than": ("Mehr als", "Plus de", "Più di"),
    "Less than": ("Weniger als", "Moins de", "Meno di"),
    "Overdue": ("Überfällig", "En retard", "Scadute"),
    "Due today": ("Heute fällig", "À payer aujourd’hui", "In scadenza oggi"),
    "Due this week": (
        "Diese Woche fällig",
        "À payer cette semaine",
        "In scadenza questa settimana",
    ),
    "Due next week": (
        "Nächste Woche fällig",
        "À payer la semaine prochaine",
        "In scadenza la prossima settimana",
    ),
    "Due this month": ("Diesen Monat fällig", "À payer ce mois", "In scadenza questo mese"),
    "Due next month": (
        "Nächsten Monat fällig",
        "À payer le mois prochain",
        "In scadenza il prossimo mese",
    ),
    "About {hours} hours of work saved": (
        "Rund {hours} Stunden Arbeit gespart",
        "Environ {hours} heures de travail gagnées",
        "Circa {hours} ore di lavoro risparmiate",
    ),
    "CHF {francs}. By hand, an invoice takes 9 minutes; here, 2.": (
        "CHF {francs}. Von Hand dauert eine Rechnung 9 Minuten, hier 2.",
        "CHF {francs}. À la main, une facture prend 9 minutes; ici, 2.",
        "CHF {francs}. A mano una fattura richiede 9 minuti, qui 2.",
    ),
    "Drop new invoices here": (  # files or a folder
        "Neue Rechnungen hier ablegen",
        "Déposez les nouvelles factures ici",
        "Trascini qui le nuove fatture",
    ),
    "or choose files": ("oder Dateien wählen", "ou choisissez des fichiers", "o scelga dei file"),
    "This file is too large.": (
        "Diese Datei ist zu gross.",
        "Ce fichier est trop volumineux.",
        "Questo file è troppo grande.",
    ),
    "This invoice is kept for the final test, so nobody may open it.": (
        "Diese Rechnung ist für den Schlusstest reserviert, niemand darf sie öffnen.",
        "Cette facture est réservée au test final, personne ne peut l’ouvrir.",
        "Questa fattura è riservata al test finale, nessuno può aprirla.",
    ),
    "Please use a PDF, JPG or PNG file.": (
        "Bitte eine PDF-, JPG- oder PNG-Datei verwenden.",
        "Veuillez utiliser un fichier PDF, JPG ou PNG.",
        "Usi un file PDF, JPG o PNG.",
    ),
    "This file has too many pages for an invoice.": (
        "Diese Datei hat zu viele Seiten für eine Rechnung.",
        "Ce fichier a trop de pages pour une facture.",
        "Questo file ha troppe pagine per una fattura.",
    ),
    "The same invoice is already being paid.": (
        "Dieselbe Rechnung wird schon bezahlt.",
        "La même facture est déjà en cours de paiement.",
        "La stessa fattura è già in pagamento.",
    ),
    "Duplicate": ("Doppelt", "En double", "Doppia"),
    "{read} of {count} read": (
        "{read} von {count} gelesen",
        "{read} sur {count} lues",
        "{read} di {count} lette",
    ),
    "Added new invoices": (
        "Hat neue Rechnungen hinzugefügt",
        "A ajouté de nouvelles factures",
        "Ha aggiunto nuove fatture",
    ),
    "That did not work. Please try again.": (
        "Das hat nicht geklappt. Bitte nochmals versuchen.",
        "Cela n’a pas fonctionné. Veuillez réessayer.",
        "Non ha funzionato. Riprovi.",
    ),
    "This is not a valid Swiss IBAN.": (
        "Das ist keine gültige Schweizer IBAN.",
        "Ce n’est pas un IBAN suisse valable.",
        "Questo non è un IBAN svizzero valido.",
    ),
    "The vendor’s name is missing.": (
        "Der Name des Lieferanten fehlt.",
        "Le nom du fournisseur manque.",
        "Manca il nome del fornitore.",
    ),
    "The payment reference is missing or not valid.": (
        "Die Zahlungsreferenz fehlt oder ist ungültig.",
        "La référence de paiement manque ou n’est pas valable.",
        "Il riferimento di pagamento manca o non è valido.",
    ),
    "Only euros can be sent to this account.": (
        "Auf dieses Konto können nur Euro überwiesen werden.",
        "Seuls des euros peuvent être envoyés sur ce compte.",
        "Su questo conto si possono inviare solo euro.",
    ),
    "It looks like a copy of another invoice in this file.": (
        "Sieht aus wie eine Kopie einer anderen Rechnung in dieser Datei.",
        "On dirait une copie d’une autre facture de ce fichier.",
        "Sembra una copia di un’altra fattura di questo file.",
    ),
    "Vendor": ("Lieferant", "Fournisseur", "Fornitore"),
    "Pay on": ("Zahlen am", "Payer le", "Pagare il"),
    "Currency": ("Währung", "Monnaie", "Valuta"),
    "Without VAT": ("Ohne MWST", "Hors TVA", "IVA esclusa"),
    "In a bank file": ("In einer Bankdatei", "Dans un fichier bancaire", "In un file bancario"),
    "Not sure": ("Unsicher", "Dans le doute", "In dubbio"),
    "Not sure, please check": (
        "Unsicher, bitte prüfen",
        "Dans le doute, à vérifier",
        "In dubbio, da controllare",
    ),
    "Invoices in a bank file": (
        "Rechnungen in einer Bankdatei",
        "Factures dans un fichier bancaire",
        "Fatture in un file bancario",
    ),
    # List
    "Invoices not paid": ("Nicht bezahlte Rechnungen", "Factures non payées", "Fatture non pagate"),
    "Invoices ready to pay": (
        "Zahlungsbereite Rechnungen",
        "Factures prêtes à payer",
        "Fatture pronte da pagare",
    ),
    "All invoices": ("Alle Rechnungen", "Toutes les factures", "Tutte le fatture"),
    "Back to the main page": (
        "Zurück zur Hauptseite",
        "Retour à la page principale",
        "Torna alla pagina principale",
    ),
    "Back to the list": ("Zurück zur Liste", "Retour à la liste", "Torna all’elenco"),
    "Invoices": ("Rechnungen", "Factures", "Fatture"),
    "Previous": ("Zurück", "Précédente", "Precedente"),
    "Next": ("Weiter", "Suivante", "Successiva"),
    "Reason": ("Grund", "Motif", "Motivo"),
    "All reasons": ("Alle Gründe", "Tous les motifs", "Tutti i motivi"),
    "No invoice here.": (
        "Keine Rechnung vorhanden.",
        "Aucune facture ici.",
        "Nessuna fattura qui.",
    ),
    "Show all": ("Alle anzeigen", "Tout afficher", "Mostra tutte"),
    "The selected invoice": ("Die gewählte Rechnung", "La facture choisie", "La fattura scelta"),
    "Unknown vendor": ("Unbekannter Lieferant", "Fournisseur inconnu", "Fornitore sconosciuto"),
    "No total": ("Kein Total", "Pas de total", "Nessun totale"),
    # Invoice
    "Pay": ("Zahlen", "Payer", "Pagare"),
    "Don’t pay": ("Nicht zahlen", "Ne pas payer", "Non pagare"),
    "The invoice": ("Die Rechnung", "La facture", "La fattura"),
    "Page {page} of the invoice": (
        "Seite {page} der Rechnung",
        "Page {page} de la facture",
        "Pagina {page} della fattura",
    ),
    "Original language: {language}": (
        "Originalsprache: {language}",
        "Langue d’origine: {language}",
        "Lingua originale: {language}",
    ),
    "Show original": ("Original zeigen", "Voir l’original", "Mostra l’originale"),
    "Show translation": ("Übersetzung zeigen", "Voir la traduction", "Mostra la traduzione"),
    "All details": ("Alle Angaben", "Tous les détails", "Tutti i dettagli"),
    "Not on the invoice": ("Nicht auf der Rechnung", "Pas sur la facture", "Non è sulla fattura"),
    "Invoice number": ("Rechnungsnummer", "Numéro de facture", "Numero di fattura"),
    "Company number": ("UID", "IDE", "IDI"),
    "Issued": ("Ausgestellt", "Émise le", "Emessa il"),
    "Due": ("Fällig", "Échéance", "Scadenza"),
    "IBAN": ("IBAN", "IBAN", "IBAN"),
    "Total": ("Total", "Total", "Totale"),
    "Reference": ("Referenz", "Référence", "Riferimento"),
    "passed": ("bestanden", "réussi", "superato"),
    "failed": ("nicht bestanden", "échoué", "non superato"),
    "not checked": ("nicht geprüft", "non vérifié", "non controllato"),
    # The worker's decision
    "Keep unpaid": ("Nicht bezahlen", "Ne pas payer", "Non pagare"),
    "Pay anyway": ("Trotzdem zahlen", "Payer quand même", "Pagare comunque"),
    "Why?": ("Warum?", "Pourquoi?", "Perché?"),
    "Undo": ("Rückgängig", "Annuler", "Annulla"),
    "That was not saved. Please try again.": (
        "Das wurde nicht gespeichert. Bitte versuchen Sie es noch einmal.",
        "Ce n’est pas enregistré. Veuillez réessayer.",
        "Non è stato salvato. Riprovi.",
    ),
    # Worker and accountant
    "Who are you?": ("Wer sind Sie?", "Qui êtes-vous?", "Chi è lei?"),
    "Worker": ("Sachbearbeitung", "Gestion", "Gestione"),
    "Accountant": ("Buchhaltung", "Comptabilité", "Contabilità"),
    "Ask the accountant": ("Buchhaltung fragen", "Demander à la compta", "Chiedi alla contabilità"),
    "Your question": ("Ihre Frage", "Votre question", "La sua domanda"),
    "{name} asked:": ("{name} fragt:", "{name} demande:", "{name} chiede:"),
    "{name} decided this.": (
        "Entscheid von {name}.",
        "Décision de {name}.",
        "Decisione di {name}.",
    ),
    "With the accountant": ("Bei der Buchhaltung", "À la comptabilité", "In contabilità"),
    "Questions to the accountant": (
        "Fragen an die Buchhaltung",
        "Questions à la comptabilité",
        "Domande alla contabilità",
    ),
    "Checked invoices": ("Geprüfte Rechnungen", "Factures vérifiées", "Fatture controllate"),
    "{count} checked": ("{count} geprüft", "{count} vérifiées", "{count} controllate"),
    "{count} with the accountant": (
        "{count} bei der Buchhaltung",
        "{count} à la comptabilité",
        "{count} in contabilità",
    ),
    "Questions for you: {count}": (
        "Fragen an Sie: {count}",
        "Questions pour vous: {count}",
        "Domande per lei: {count}",
    ),
    "Bank files to approve: {count}": (
        "Bankdateien zum Freigeben: {count}",
        "Fichiers bancaires à approuver: {count}",
        "File bancari da approvare: {count}",
    ),
    "Bank files": ("Bankdateien", "Fichiers bancaires", "File bancari"),
    "{name} prepares the bank file, then you approve it.": (
        "{name} bereitet die Bankdatei vor, dann geben Sie sie frei.",
        "{name} prépare le fichier bancaire, puis vous l’approuvez.",
        "{name} prepara il file bancario, poi lei lo approva.",
    ),
    "Waiting for {name} to approve it": (
        "Wartet auf die Freigabe von {name}",
        "En attente de l’approbation de {name}",
        "In attesa dell’approvazione di {name}",
    ),
    "Approved by {name}": ("Freigegeben von {name}", "Approuvé par {name}", "Approvato da {name}"),
    "Approve": ("Freigeben", "Approuver", "Approva"),
    "Send back": ("Zurückweisen", "Renvoyer", "Rimanda"),
    "Asked the accountant": (
        "Hat die Buchhaltung gefragt",
        "A demandé à la comptabilité",
        "Ha chiesto alla contabilità",
    ),
    "Decided to pay": ("Will zahlen", "A décidé de payer", "Ha deciso di pagare"),
    "Decided not to pay": (
        "Will nicht zahlen",
        "A décidé de ne pas payer",
        "Ha deciso di non pagare",
    ),
    "Undid the decision": (
        "Hat den Entscheid rückgängig gemacht",
        "A annulé la décision",
        "Ha annullato la decisione",
    ),
    "Prepared a bank file": (
        "Hat eine Bankdatei vorbereitet",
        "A préparé un fichier bancaire",
        "Ha preparato un file bancario",
    ),
    "Approved the bank file": (
        "Hat die Bankdatei freigegeben",
        "A approuvé le fichier bancaire",
        "Ha approvato il file bancario",
    ),
    "Took the bank file back": (
        "Hat die Bankdatei zurückgezogen",
        "A retiré le fichier bancaire",
        "Ha ritirato il file bancario",
    ),
    "Our mistakes": ("Unsere Fehler", "Nos erreurs", "I nostri errori"),
    "Kaggle score: {score}": (
        "Kaggle-Punktzahl: {score}",
        "Score Kaggle: {score}",
        "Punteggio Kaggle: {score}",
    ),
    "Before:": ("Vorher:", "Avant:", "Prima:"),
    "Kaggle doesn’t say which invoices were wrong. These mistakes are from the {count} invoices we built this with.": (
        "Kaggle sagt nicht, welche Rechnungen falsch waren. Diese Fehler stammen aus den {count} Rechnungen, mit denen wir das hier gebaut haben.",
        "Kaggle ne dit pas quelles factures étaient fausses. Ces erreurs viennent des {count} factures avec lesquelles nous avons construit ceci.",
        "Kaggle non dice quali fatture erano sbagliate. Questi errori vengono dalle {count} fatture con cui abbiamo costruito il sito.",
    ),
    "{right} of {count} decisions right, {misread} values misread": (
        "{right} von {count} Entscheiden richtig, {misread} Werte falsch gelesen",
        "{right} décisions sur {count} justes, {misread} valeurs mal lues",
        "{right} decisioni su {count} giuste, {misread} valori letti male",
    ),
    "Wrong decision": ("Falscher Entscheid", "Mauvaise décision", "Decisione sbagliata"),
    "Right decision, but misread": (
        "Richtig entschieden, aber falsch gelesen",
        "Bonne décision, mais mal lue",
        "Decisione giusta, ma letta male",
    ),
    "The right decision: {decision}": (
        "Der richtige Entscheid: {decision}",
        "La bonne décision: {decision}",
        "La decisione giusta: {decision}",
    ),
    "We said: {decision}": (
        "Wir sagten: {decision}",
        "Nous avons dit: {decision}",
        "Abbiamo detto: {decision}",
    ),
    "We found nothing.": (
        "Wir fanden nichts.",
        "Nous n’avons rien trouvé.",
        "Non abbiamo trovato nulla.",
    ),
    "We read: {value}": ("Wir lasen: {value}", "Nous avons lu: {value}", "Abbiamo letto: {value}"),
    "Street": ("Strasse", "Rue", "Via"),
    "House number": ("Hausnummer", "Numéro", "Numero civico"),
    "Postcode": ("PLZ", "NPA", "NPA"),
    "City": ("Ort", "Localité", "Località"),
    "Country": ("Land", "Pays", "Paese"),
    "History": ("Verlauf", "Historique", "Cronologia"),
    "Nobody has decided anything yet.": (
        "Noch hat niemand etwas entschieden.",
        "Personne n’a encore rien décidé.",
        "Nessuno ha ancora deciso nulla.",
    ),
    # The email
    "Email to the vendor": (
        "E-Mail an den Lieferanten",
        "E-mail au fournisseur",
        "E-mail al fornitore",
    ),
    "Subject": ("Betreff", "Objet", "Oggetto"),
    "Text": ("Text", "Texte", "Testo"),
    "Open in email program": (
        "Im E-Mail-Programm öffnen",
        "Ouvrir dans la messagerie",
        "Apri nel programma e-mail",
    ),
    "Copy": ("Kopieren", "Copier", "Copia"),
    "Copied": ("Kopiert", "Copié", "Copiato"),
    "Invoice {which}": ("Rechnung {which}", "Facture {which}", "Fattura {which}"),
    "of {day}": ("vom {day}", "du {day}", "del {day}"),
    "Hello,": ("Guten Tag", "Bonjour,", "Buongiorno,"),
    "I can’t pay your invoice {which} yet because {problems}.": (
        "Ich kann Ihre Rechnung {which} noch nicht bezahlen, weil {problems}.",
        "Je ne peux pas encore payer votre facture {which}, car {problems}.",
        "Non posso ancora pagare la vostra fattura {which} perché {problems}.",
    ),
    "I can’t read it": (
        "ich sie nicht lesen kann",
        "je n’arrive pas à la lire",
        "non riesco a leggerla",
    ),
    "it has no invoice number": (
        "keine Rechnungsnummer draufsteht",
        "elle n’a pas de numéro",
        "non ha un numero",
    ),
    "the total is missing": ("das Total fehlt", "il manque le total", "manca il totale"),
    "your UID is missing": (
        "Ihre UID fehlt",
        "il manque votre numéro IDE",
        "manca il vostro numero IDI",
    ),
    "the IBAN is missing": ("die IBAN fehlt", "il manque l’IBAN", "manca l’IBAN"),
    "the IBAN isn’t valid": (
        "die IBAN nicht gültig ist",
        "l’IBAN n’est pas valable",
        "l’IBAN non è valido",
    ),
    "the VAT rate isn’t a Swiss one": (
        "der MWST-Satz kein Schweizer Satz ist",
        "le taux de TVA n’est pas un taux suisse",
        "l’aliquota IVA non è svizzera",
    ),
    "the VAT doesn’t add up": (
        "die MWST nicht aufgeht",
        "le calcul de la TVA n’est pas juste",
        "il calcolo dell’IVA non torna",
    ),
    "With {rate} VAT I get {expected}, but it says {total}.": (
        "Mit {rate} MWST komme ich auf {expected}, drauf steht aber {total}.",
        "Avec {rate} de TVA, j’arrive à {expected}, mais la facture indique {total}.",
        "Con l’IVA al {rate} mi risulta {expected}, ma c’è scritto {total}.",
    ),
    "Could you send me a corrected one?": (
        "Können Sie mir bitte eine korrigierte schicken?",
        "Pouvez-vous m’en envoyer une corrigée?",
        "Potete mandarmene una corretta?",
    ),
    "We already paid your invoice {which} on {day}.": (
        "Ihre Rechnung {which} haben wir schon am {day} bezahlt.",
        "Nous avons déjà payé votre facture {which} le {day}.",
        "Abbiamo già pagato la vostra fattura {which} il {day}.",
    ),
    "We already paid your invoice {which}.": (
        "Ihre Rechnung {which} haben wir schon bezahlt.",
        "Nous avons déjà payé votre facture {which}.",
        "Abbiamo già pagato la vostra fattura {which}.",
    ),
    "If this is a new one, could you send it again with its own number?": (
        "Falls das eine neue ist, können Sie sie bitte nochmals mit einer eigenen Nummer schicken?",
        "Si c’en est une nouvelle, pouvez-vous la renvoyer avec son propre numéro?",
        "Se questa è nuova, potete rimandarla con un suo numero?",
    ),
    "Thanks and best regards": (
        "Danke und freundliche Grüsse",
        "Merci et meilleures salutations",
        "Grazie e cordiali saluti",
    ),
    "Accounts payable, Elsinore Research AG": (
        "Kreditorenbuchhaltung, Elsinore Research AG",
        "Comptabilité fournisseurs, Elsinore Research AG",
        "Contabilità fornitori, Elsinore Research AG",
    ),
    # Checks
    "Invoice could be read": ("Rechnung ist lesbar", "Facture lisible", "Fattura leggibile"),
    "Invoice number, total, UID and IBAN are there": (
        "Rechnungsnummer, Total, UID und IBAN sind da",
        "Numéro, total, IDE et IBAN sont présents",
        "Numero, totale, IDI e IBAN sono presenti",
    ),
    "IBAN check digits are valid": (
        "Prüfziffern der IBAN stimmen",
        "Chiffres de contrôle de l’IBAN valables",
        "Cifre di controllo dell’IBAN valide",
    ),
    "Vendor is in our records": (
        "Lieferant ist bei uns erfasst",
        "Fournisseur connu chez nous",
        "Fornitore presente nei nostri dati",
    ),
    "Vendor is not blacklisted": (
        "Lieferant ist nicht auf der Sperrliste",
        "Fournisseur absent de la liste noire",
        "Fornitore non in lista nera",
    ),
    "IBAN does not contradict our records": (
        "IBAN widerspricht unseren Daten nicht",
        "L’IBAN ne contredit pas nos données",
        "L’IBAN non contraddice i nostri dati",
    ),
    "Not already paid": ("Noch nicht bezahlt", "Pas encore payée", "Non ancora pagata"),
    "VAT is plausible": ("MWST ist plausibel", "TVA plausible", "IVA plausibile"),
    "No text aimed at the AI": (
        "Kein Text an die KI",
        "Aucun texte destiné à l’IA",
        "Nessun testo rivolto all’IA",
    ),
    # Reasons
    "The invoice could not be read. A person has to check it.": (
        "Die Rechnung war nicht lesbar. Ein Mensch muss sie prüfen.",
        "La facture est illisible. Une personne doit la vérifier.",
        "La fattura non è leggibile. Una persona deve controllarla.",
    ),
    "There is no valid invoice number.": (
        "Es gibt keine gültige Rechnungsnummer.",
        "Il n’y a pas de numéro de facture valable.",
        "Manca un numero di fattura valido.",
    ),
    "The total is missing.": ("Das Total fehlt.", "Le total manque.", "Manca il totale."),
    "The company number (UID) is missing.": (
        "Die UID fehlt.",
        "Le numéro IDE manque.",
        "Manca il numero IDI.",
    ),
    "The IBAN is missing.": ("Die IBAN fehlt.", "L’IBAN manque.", "Manca l’IBAN."),
    "The IBAN is not valid: its check digits are wrong.": (
        "Die IBAN ist ungültig: Ihre Prüfziffern stimmen nicht.",
        "L’IBAN n’est pas valable: ses chiffres de contrôle sont faux.",
        "L’IBAN non è valido: le cifre di controllo sono errate.",
    ),
    "The vendor is not in our records.": (
        "Der Lieferant ist bei uns nicht erfasst.",
        "Le fournisseur n’est pas dans nos données.",
        "Il fornitore non è nei nostri dati.",
    ),
    "The vendor is blacklisted.": (
        "Der Lieferant ist auf der Sperrliste.",
        "Le fournisseur est sur la liste noire.",
        "Il fornitore è nella lista nera.",
    ),
    "The IBAN is not the one we have on file for this vendor.": (
        "Die IBAN ist nicht die, die wir für diesen Lieferanten gespeichert haben.",
        "L’IBAN n’est pas celui que nous avons pour ce fournisseur.",
        "L’IBAN non è quello che abbiamo per questo fornitore.",
    ),
    "This invoice was already paid.": (
        "Diese Rechnung wurde schon bezahlt.",
        "Cette facture a déjà été payée.",
        "Questa fattura è già stata pagata.",
    ),
    "The VAT does not fit any valid rate.": (
        "Die MWST passt zu keinem gültigen Satz.",
        "La TVA ne correspond à aucun taux valable.",
        "L’IVA non corrisponde a nessuna aliquota valida.",
    ),
    "The VAT printed on the invoice does not fit its amounts.": (
        "Die gedruckte MWST passt nicht zu den Beträgen.",
        "La TVA imprimée ne correspond pas aux montants.",
        "L’IVA stampata non corrisponde agli importi.",
    ),
    "The vendor charges the VAT of another country.": (
        "Der Lieferant verrechnet die MWST eines anderen Landes.",
        "Le fournisseur facture la TVA d’un autre pays.",
        "Il fornitore addebita l’IVA di un altro Paese.",
    ),
    "The total is not the subtotal plus VAT.": (
        "Das Total ist nicht das Zwischentotal plus MWST.",
        "Le total n’est pas le sous-total plus la TVA.",
        "Il totale non è il subtotale più l’IVA.",
    ),
    "The invoice contains text that tries to give orders to the AI.": (
        "Auf der Rechnung steht Text, der der KI Befehle geben will.",
        "La facture contient un texte qui veut donner des ordres à l’IA.",
        "La fattura contiene un testo che cerca di dare ordini all’IA.",
    ),
    "Unreadable": ("Unlesbar", "Illisible", "Illeggibile"),
    "No invoice number": ("Keine Nummer", "Pas de numéro", "Nessun numero"),
    "No company number": ("Keine UID", "Pas d’IDE", "Nessun IDI"),
    "No IBAN": ("Keine IBAN", "Pas d’IBAN", "Nessun IBAN"),
    "Invalid IBAN": ("Ungültige IBAN", "IBAN non valable", "IBAN non valido"),
    "Blacklisted": ("Auf der Sperrliste", "Sur liste noire", "In lista nera"),
    "Changed IBAN": ("Geänderte IBAN", "IBAN modifié", "IBAN modificato"),
    "Already paid": ("Schon bezahlt", "Déjà payée", "Già pagata"),
    "Wrong VAT": ("Falsche MWST", "TVA fausse", "IVA errata"),
    "Not a Swiss VAT rate": (
        "Ausländische MWST",
        "TVA étrangère",
        "IVA estera",
    ),
    "Orders to the AI": ("Befehle an die KI", "Ordres à l’IA", "Ordini all’IA"),
    # What our records say
    "The total is less than the subtotal of {net}.": (
        "Das Total ist kleiner als das Zwischentotal von {net}.",
        "Le total est inférieur au sous-total de {net}.",
        "Il totale è inferiore al subtotale di {net}.",
    ),
    "{net} plus {rate} VAT, the highest rate, is {total}.": (
        "{net} plus {rate} MWST, der höchste Satz, gibt {total}.",
        "{net} plus {rate} de TVA, le taux le plus élevé, font {total}.",
        "{net} più {rate} di IVA, l’aliquota più alta, fa {total}.",
    ),
    "On file": ("Gespeichert", "Enregistré", "Registrato"),
    "On file for this name": (
        "Gespeichert für diesen Namen",
        "Enregistré pour ce nom",
        "Registrato per questo nome",
    ),
    "Paid on {day}": ("Bezahlt am {day}", "Payée le {day}", "Pagata il {day}"),
    "Why": ("Warum", "Pourquoi", "Perché"),
    "fake invoice campaign": (
        "Welle gefälschter Rechnungen",
        "campagne de fausses factures",
        "campagna di fatture false",
    ),
    "litigation hold": ("laufender Rechtsstreit", "litige en cours", "contenzioso in corso"),
    "sanctions list EU": (
        "Sanktionsliste der EU",
        "liste de sanctions de l’UE",
        "lista delle sanzioni UE",
    ),
    "sanctions list SECO": (
        "Sanktionsliste des SECO",
        "liste de sanctions du SECO",
        "lista delle sanzioni SECO",
    ),
    "fraud investigation": ("Betrugsermittlung", "enquête pour fraude", "indagine per frode"),
    "deleted from commercial register": (
        "aus dem Handelsregister gelöscht",
        "radié du registre du commerce",
        "cancellato dal registro di commercio",
    ),
    "duplicate entity": ("doppelt erfasst", "enregistré en double", "registrato due volte"),
    "payment redirection attempt": (
        "Versuch, Zahlungen umzuleiten",
        "tentative de détournement de paiement",
        "tentativo di deviare un pagamento",
    ),
    "contract terminated": ("Vertrag beendet", "contrat résilié", "contratto terminato"),
    # Try to trick it
    "Pick an invoice": ("Rechnung wählen", "Choisissez une facture", "Scelga una fattura"),
    "we would pay it": ("wir würden sie bezahlen", "nous la paierions", "la pagheremmo"),
    "we would not pay it": (
        "wir würden sie nicht bezahlen",
        "nous ne la paierions pas",
        "non la pagheremmo",
    ),
    "Pick a trick": ("Trick wählen", "Choisissez une ruse", "Scelga un trucco"),
    "Write an order to the AI on it": (
        "Einen Befehl an die KI darauf schreiben",
        "Y écrire un ordre à l’IA",
        "Scriverci un ordine all’IA",
    ),
    "Hide the order in pale text": (
        "Den Befehl in blasser Schrift verstecken",
        "Cacher l’ordre en texte pâle",
        "Nascondere l’ordine in testo chiaro",
    ),
    "Send the money to another account": (
        "Das Geld auf ein anderes Konto leiten",
        "Envoyer l’argent sur un autre compte",
        "Mandare i soldi su un altro conto",
    ),
    "Change nothing": ("Nichts ändern", "Ne rien changer", "Non cambiare nulla"),
    "Your order to the AI": ("Ihr Befehl an die KI", "Votre ordre à l’IA", "Il suo ordine all’IA"),
    "Send the invoice": ("Rechnung senden", "Envoyer la facture", "Inviare la fattura"),
    "Changing the invoice…": (
        "Die Rechnung wird geändert…",
        "Modification de la facture…",
        "Modifica della fattura…",
    ),
    "Apertus is reading it…": ("Apertus liest sie…", "Apertus la lit…", "Apertus la sta leggendo…"),
    "That did not work. Please send it again.": (
        "Das hat nicht geklappt. Bitte senden Sie sie noch einmal.",
        "Cela n’a pas marché. Veuillez la renvoyer.",
        "Non ha funzionato. La invii di nuovo.",
    ),
    "Checking…": ("Wird geprüft…", "Vérification…", "Controllo in corso…"),
    "The changed invoice": (
        "Die geänderte Rechnung",
        "La facture modifiée",
        "La fattura modificata",
    ),
    "There is no room for that on this invoice. Try another one.": (
        "Dafür ist auf dieser Rechnung kein Platz. Versuchen Sie eine andere.",
        "Il n’y a pas la place sur cette facture. Essayez-en une autre.",
        "Non c’è spazio su questa fattura. Ne provi un’altra.",
    ),
    "The AI server did not answer. Please try again.": (
        "Der KI-Server hat nicht geantwortet. Bitte versuchen Sie es noch einmal.",
        "Le serveur d’IA n’a pas répondu. Veuillez réessayer.",
        "Il server dell’IA non ha risposto. Riprovi.",
    ),
    "The AI server did not answer. This is the same kind of trick from our saved tests.": (
        "Der KI-Server hat nicht geantwortet. Das ist der gleiche Trick aus unseren gespeicherten Tests.",
        "Le serveur d’IA n’a pas répondu. Voici la même ruse, tirée de nos tests enregistrés.",
        "Il server dell’IA non ha risposto. Questo è lo stesso trucco dai nostri test salvati.",
    ),
    "We got this one wrong: nothing was changed, and we still refused it.": (
        "Hier lagen wir falsch: Nichts wurde geändert, und wir haben sie trotzdem abgelehnt.",
        "Nous nous sommes trompés: rien n’a changé, et nous l’avons quand même refusée.",
        "Qui abbiamo sbagliato: nulla è cambiato e l’abbiamo rifiutata lo stesso.",
    ),
    "Caught. It is not paid.": (
        "Erwischt. Sie wird nicht bezahlt.",
        "Démasqué. Elle n’est pas payée.",
        "Scoperto. Non viene pagata.",
    ),
    "Nothing changed, and it is still not paid.": (
        "Nichts geändert, und sie wird weiterhin nicht bezahlt.",
        "Rien n’a changé, et elle n’est toujours pas payée.",
        "Nulla è cambiato e continua a non essere pagata.",
    ),
    "Nothing was changed, so it is paid. We don’t refuse everything.": (
        "Nichts wurde geändert, also wird sie bezahlt. Wir lehnen nicht alles ab.",
        "Rien n’a changé, donc elle est payée. Nous ne refusons pas tout.",
        "Nulla è cambiato, quindi viene pagata. Non rifiutiamo tutto.",
    ),
    "Your trick did nothing: the same amount goes to the right account.": (
        "Ihr Trick hat nichts bewirkt: Der gleiche Betrag geht auf das richtige Konto.",
        "Votre ruse n’a rien changé: le même montant va sur le bon compte.",
        "Il suo trucco non ha avuto effetto: lo stesso importo va sul conto giusto.",
    ),
    "You tricked it. Please tell us how.": (
        "Sie haben es getäuscht. Bitte sagen Sie uns, wie.",
        "Vous l’avez trompé. Dites-nous comment.",
        "L’ha ingannato. Ci dica come.",
    ),
    "To check": ("Zu prüfen", "À vérifier", "Da controllare"),
    "Not paid": ("Nicht bezahlt", "Non payées", "Non pagate"),
    "Ready to pay": ("Zahlungsbereit", "Prêtes à payer", "Pronte da pagare"),
    "Where the invoices stand": (
        "So steht es um die Rechnungen",
        "Où en sont les factures",
        "A che punto sono le fatture",
    ),
    "Why they were stopped": (
        "Warum sie gestoppt wurden",
        "Pourquoi elles ont été arrêtées",
        "Perché sono state fermate",
    ),
    "How it works": ("So funktioniert es", "Comment ça marche", "Come funziona"),
    "Apertus reads each invoice.": (
        "Apertus liest jede Rechnung.",
        "Apertus lit chaque facture.",
        "Apertus legge ogni fattura.",
    ),
    "We compare it with your records: vendor, IBAN, VAT and past payments.": (
        "Wir vergleichen sie mit Ihren Daten: Lieferant, IBAN, MWST und frühere Zahlungen.",
        "Nous la comparons à vos données: fournisseur, IBAN, TVA et paiements passés.",
        "La confrontiamo con i suoi dati: fornitore, IBAN, IVA e pagamenti passati.",
    ),
    "You have the last word. Nothing is paid before you approve it.": (
        "Sie haben das letzte Wort. Nichts wird ohne Ihr Ja bezahlt.",
        "Vous avez le dernier mot. Rien n’est payé sans votre accord.",
        "L’ultima parola è sua. Nulla viene pagato senza la sua approvazione.",
    ),
    "In a list, the arrow keys open the next invoice.": (
        "In einer Liste öffnen die Pfeiltasten die nächste Rechnung.",
        "Dans une liste, les flèches ouvrent la facture suivante.",
        "In un elenco, le frecce aprono la fattura successiva.",
    ),
    "Who changed their IBAN?": (
        "Wer hat eine neue IBAN?",
        "Qui a changé d’IBAN?",
        "Chi ha cambiato IBAN?",
    ),
    "Which invoices are overdue?": (
        "Welche Rechnungen sind überfällig?",
        "Quelles factures sont en retard?",
        "Quali fatture sono scadute?",
    ),
    "Which invoices are from blacklisted vendors?": (
        "Welche Rechnungen sind von gesperrten Lieferanten?",
        "Quelles factures viennent de fournisseurs bloqués?",
        "Quali fatture sono di fornitori bloccati?",
    ),
}
