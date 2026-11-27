# Relevance labelling guideline, v2 (frozen before any gold notice is opened)

Label what is **bought**, using title, lots, description and buyer. CPV codes, legal basis and
route are hidden on purpose: the headline compares your label with the CPV code, so seeing the
code would contaminate it.

| Key | Label | Test |
|---|---|---|
| 1 | defence_core | Military end use is stated or obvious, or there is no realistic civil use |
| 2 | dual_use | Equipment or an operational service for a **named** defence or state-security user, of a type also sold to civilians |
| 3 | not_defence | Everything else, including generic goods any organisation buys, even when the buyer is military |
| 0 | cannot_tell | Text is too thin to decide. Excluded, counted, reported |

## Ordered questions

1. No realistic civil use (ammunition, missiles, armoured vehicles, weapon repair, military
   jammers)? **core**
2. Is the item specified for military operations, forces, platforms or military training
   (warship refit, military radio, uniforms for soldiers, training ranges)? **core**
3. Is it a **generic** good or service that any office or organisation buys? Food, cleaning,
   pest control, sanitation, office IT and computers, software licences, furniture, ordinary
   building repair and refurbishment, passenger transport, utilities, medical consumables.
   **not**, whoever the buyer is. (A defence buyer alone is never enough.)
4. Is it equipment or an operational service for a **named** defence or state-security user
   (armed forces, defence ministry, national police, border guard, coast guard, intelligence,
   customs enforcement), of a type also sold to civilians? Vehicles, aircraft, boats and their
   repair, drones, night vision, body armour, radios, surveillance, power generators at a
   military site, simulators, guarding. **dual_use**
5. Otherwise **not_defence**.

## Who counts as "security"

Only the state's security and defence forces listed in question 4. Fire brigades, rescue
services, municipal police, hospitals, airports, ports and companies protecting their own sites
are civil, even when the words "security", "protection" or "assault" appear.

## Hard cases

| Case | Label | Reason |
|---|---|---|
| Ministry buys food, cleaning, pest control, office IT, ordinary computers | not | Q3, generic |
| Barracks roof, heating or office refurbishment; renovation of base office or teaching buildings | not | Q3, generic works |
| Ammunition depot, hardened shelter, military runway, training range or training-area complex | core | Military function |
| Fire engines, fire-brigade vehicles, breathing sets, firefighter clothing | not | Civil protection |
| Hospital, airport or port alarms, CCTV, anti-abduction systems | not | Civil site security |
| Municipal police uniforms, batons | not | SPEC section 3 |
| National police or border guard body armour, drones | dual | Named security user, civil-type product |
| Police firearms and ammunition | dual | Weapon, but not military use |
| Hunting or sports ammunition | not | Civil |
| Military uniforms, combat boots, tailoring of uniforms and kit for units | core | Specified for forces |
| Armed guarding of a barracks | dual | Named defence site, civil service market |
| Guarding of a town hall | not | Civil |
| Civil-type trucks, tankers, cars for operational use by forces, or their repair | dual | Named military user, civil-type vehicle |
| Repair of tanks; calibration of military jammers | core | No civil use |
| Flight simulators or trainers for a defence ministry | dual | Named military user, civil-type equipment |
| Medical dressings, bandages for the forces | not | Q3, generic consumable |
| University drone research, no security use named | not | Use must be named |

Police firearms are an explicit exception to question 1. Label the notice by its main purchase;
with mixed lots, any lot that is core makes it core.

Use the TED link if the English is unclear, but do not read its CPV section. No AI label
suggestions on gold notices. Practice notices never enter the gold set.

## Changes from v1 (after the 30 practice notices)

- Added question 3 (generic goods are not_defence whatever the buyer), because practice labels
  marked office computers and barracks repairs as dual_use.
- Defined "security" as the state's forces only, because hospital and airport security systems
  and fire vehicles were marked dual_use.
- Added hard cases: tailoring for units (core), military jammers (core), civil-type vehicles
  for forces (dual), simulators (dual), medical consumables (not), training-area complexes
  (core) versus ordinary base buildings (not).
