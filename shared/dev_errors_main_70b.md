Dev errors in runs/ab_A.csv (300 dev invoices):

| Invoice | Format | Field | Truth | Predicted |
|---|---|---|---|---|
| doc-01923a4d70d5 | image | due_on | 2024-06-28 | 2024-06-20 |
| doc-01923a4d70d5 | image | issued_on | 2024-04-29 | 2024-04-20 |
| doc-15407651d6ed | image | payment.iban | CH8228469938636794421 | None |
| doc-1a672882f85f | image | due_on | 2026-03-27 | 2026-04-25 |
| doc-26a020f115d1 | image | number | 0014/2026 | None |
| doc-2b0360670f61 | image | due_on | 2024-07-28 | 2024-07-23 |
| doc-2b0360670f61 | image | issued_on | 2024-05-29 | 2024-05-24 |
| doc-2dd0c8d16ed9 | image | subtotal | 6804.0 | 7812.0 |
| doc-2dd0c8d16ed9 | image | disposition | not_pay | pay |
| doc-31a9e4663d56 | image | subtotal | 3673.0 | 3645.0 |
| doc-31a9e4663d56 | image | disposition | pay | not_pay |
| doc-3c7920f2fa82 | image | subtotal | 13412.7 | 13288.95 |
| doc-4b7ece7e66ab | image | issuer.name | Aciers Berset Sàrl | Aciers Berset Sârl |
| doc-50cf520a84da | image | issuer.address.city | Ecublens VD | Ecublens |
| doc-5296d84c09d2 | image | due_on | 2024-11-28 | 2011-11-19 |
| doc-5296d84c09d2 | image | issued_on | 2024-09-29 | 2024-09-09 |
| doc-78c1088ab234 | image | due_on | 2025-10-27 | 2025-10-17 |
| doc-78c1088ab234 | image | issued_on | 2025-10-17 | 2025-10-05 |
| doc-7abadb98b0d4 | image | issued_on | 2026-03-17 | 2026-03-09 |
| doc-8681129b8db2 | image | disposition | pay | not_pay |
| doc-87b1c0c7d443 | image | issuer.address.street | Rue de l'Industrie | Rue de I'Industrie |
| doc-8d9d333985d5 | image | due_on | 2025-08-28 | 2025-08-23 |
| doc-8d9d333985d5 | image | issued_on | 2025-06-29 | 2025-06-24 |
| doc-8e1447a84e30 | image | issued_on | 2025-04-01 | 2025-03-20 |
| doc-a44a035e1ca0 | image | issuer.address.street | Rue de l'Industrie | Rue de I'Industrie |
| doc-a68f10ba059e | digital | issuer.address.street | Rue de l'Industrie | Rue de I'Industrie |
| doc-aa17a1933033 | image | issuer.address.city | Urdofr | Urdorf |
| doc-b0c06da93841 | image | due_on | 2025-02-27 | None |
| doc-b27ce875afc2 | image | subtotal | 1185.8 | 1101.8 |
| doc-b27ce875afc2 | image | disposition | pay | not_pay |
| doc-ba4648a0a168 | image | due_on | 2026-02-19 | None |
| doc-bfe324cb0799 | image | due_on | 2026-06-05 | None |
| doc-bfe324cb0799 | image | subtotal | 762.5 | 744.0 |
| doc-bfe324cb0799 | image | disposition | pay | not_pay |
| doc-c4355fa09866 | image | issued_on | 2024-09-17 | 2024-09-16 |
| doc-c73c9b743a13 | image | subtotal | 49233.38 | 49017.38 |
| doc-db8125dba33d | image | number | 00028 | None |
| doc-ee62e57ead9d | image | due_on | 2026-05-28 | 2026-05-20 |
| doc-ee62e57ead9d | image | issued_on | 2026-03-29 | 2026-03-21 |
| doc-f6ba3958e24d | image | subtotal | 191107.5 | 191050.0 |
| doc-f6d6c07ae533 | image | due_on | 2026-02-10 | None |
| doc-f959d9bc4dcd | image | due_on | 2026-01-11 | None |

Wrong per field: {'due_on': 12, 'issued_on': 9, 'subtotal': 7, 'issuer.address.street': 3, 'number': 2, 'issuer.address.city': 2, 'payment.iban': 1, 'issuer.name': 1}
Wrong fields per format: {'image': 36, 'digital': 1}
Decisions: {'false pay': 1, 'false refusal': 4}
Ignored 100 predictions outside dev (holdout invoices are never listed).
