Total: 24
tea-curious: 8
daily-drinkers: 8
gift-buyers: 8

## Field shape check on the 8 new rows (prediction, before any code)

Rules: email looks like an email, group is one of tea-curious /
daily-drinkers / gift-buyers, joined_on is a real date, consent is not empty.

Accepts 4: Maria, Sara, Tom, Ines.
Rejects 4: Omar, Lena, Kofi, Hana.

- Maria Lopez: accept. Every field fits.
- Omar Farooq: reject. Email is empty.
- Lena Weber: reject. Consent is empty.
- Kofi Mensah: reject. "Gift Buyers" is not one of the three names (exact match).
- Hana Sato: reject. "21/10/2026" is not a YYYY-MM-DD date.
- Sara Ali: accept. sara.ali@gmail.com looks like an email; shape does not care about the domain.
- Tom Lee: accept. 2027-01-15 is a real date; shape does not know it is in the future.
- Ines Costa: accept. Every field fits.

Assumptions: group names match exactly (case matters), and a real date
means the YYYY-MM-DD form the rest of the data uses.
