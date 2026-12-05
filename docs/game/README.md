# Be the clerk: the jury game

A one-invoice game for the pitch: scan the QR code, compare one invoice with Elsinore's records, stamp PAY or
DON'T PAY, and see how many invoices Panky decided in your time.

- Play: <https://julienlmu.github.io/panky-be-the-clerk/> (no login)
- QR code: [qr_game_card.png](qr_game_card.png) (with title, to print or project), [qr_game.png](qr_game.png) (plain)
- Source: [index.html](index.html), one offline file; the live copy is served from `julienlmu/panky-be-the-clerk`

![QR code to the game](qr_game.png)

Eight made-up invoices, one per rule of the clerk's handbook (changed IBAN, already paid, amounts that don't add
up, blacklisted vendor, unknown vendor) and three to pay. Panky's pace in the game is 3.6 s per invoice, about
1,000 an hour on one GPU server: our estimate from measured parts, as the game's small print says.
