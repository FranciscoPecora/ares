# Access checks, 2026-11-24

Re-run the live part with `make checks`.

| Source | Result | Consequence |
|---|---|---|
| TED Search API v3 | Works, no key. Server-reported limits: 250 per page, 15,000 for page x limit (page-number mode). Iteration mode also works; its cap was not tested. An unpaced burst of about 14 requests got HTTP 429. | Windows by date, 1.5 s pacing |
| TED daily packages | Work (`/packages/daily/YYYYNNNNN`, tar.gz). One sample day: 17.8 MB | Fallback, about 13 GB for the whole scope if that day is typical |
| Spain, PLACSP | Atom feed and monthly ZIP both work at `contrataciondelsectorpublico.gob.es`. Its FNMT root is **not in the macOS trust store**, so curl and Safari-style verification fail. It is in Mozilla's bundle (certifi), so Python works with full verification | Use httpx. Never disable verification |
| Portugal, BASE API | Answers "The Token is required" | Not usable without asking for a token |
| Portugal, dados.gov.pt | Open bulk files, 2012 to 2026, updated 2026-11-22. Licence field: `other-pd` | **Use this instead of the BASE API** |
| EU Funding and Tenders | Search API answers by POST with the portal's public `SEDIA` key. 317 EDF-filtered topic records returned; the programme ID filter came from prior knowledge and was not checked against an official list. Undocumented, may change | Separate grants table |
| NSPA, NCIA | Not checked (stretch) | |

Terms of use were not reviewed for any source in this pass, except the licence field above.

## TED counts (server-side, published from 2024-01-01, taken 2026-11-24)

| Query | Notices |
|---|---|
| All | 2,486,848 |
| CPV 35, any code | 36,903 |
| CPV 506 | 5,795 |
| CPV 734 | 736 |
| CPV 7522 | 277 |
| Legal basis 2009/81/EC | 16,211 |
| of those, no CPV 35 code | 12,048 (end date 2026-11-20, so slightly low) |
| Main activity = defence | 60,587 (same end date) |

## CPV verification

Against the EU Publications Office SPARQL endpoint (9,454 codes). All four families are as the
plan says. Two caveats:

- Division 35 is "Security, fire-fighting, police and defence equipment", so much of it is civil.
- The plan's families miss explicitly military codes: 50840000 (repair of weapons and weapon
  systems), 51550000, 72231000, the 806 family, 452162xx, 90523100 and others. They are
  collected as `cpv_extra`, not seed. 73420000 and 73430000 have generic labels.

## Corrections to the build plan

1. January 2024 is not all eForms. Legacy notices lack descriptions and procedure IDs.
2. The full corpus is about 2.49 million notices, which the 20,000-nearest expansion must embed.
   At 250 per page that is about 10,000 requests, hours of fetching, and a long bge-m3 run.
