# Relevance labelling guideline, v1

Label what is **bought**, using title, lots, description and buyer. CPV codes, legal basis and
route are hidden on purpose: the headline compares your label with the CPV code, so seeing the
code would contaminate it.

| Key | Label | Test |
|---|---|---|
| 1 | defence_core | Military end use is stated or obvious, or there is no realistic civil use |
| 2 | dual_use | A security or defence use is named, but the same product is sold to civil users |
| 3 | not_defence | Everything else |
| 0 | cannot_tell | Text is too thin to decide. Excluded, counted, reported |

## Ordered questions

1. No realistic civil use (ammunition, missiles, armoured vehicles, weapon repair)? **core**
2. Is the item specified for military operations, forces or platforms (warship refit, military
   radio, barracks with protected storage)? **core**
3. Is a security, policing, border, intelligence or defence use **named**, with a civil-equivalent
   product (drones, night vision, body armour, secure radio, X-ray scanners)? **dual_use**
4. Otherwise **not_defence**.

## Hard cases

| Case | Label | Reason |
|---|---|---|
| Ministry buys food, cleaning, office IT, ordinary cars | not | A defence buyer alone is not enough |
| Barracks kitchen or ordinary office refurbishment | not | Generic works |
| Ammunition depot, hardened shelter, military airfield runway | core | Military function |
| Fire engines, fire-brigade breathing sets | not | Civil protection |
| Municipal police uniforms, batons | not | SPEC section 3 |
| National police or border guard body armour, drones | dual | Named security use, civil-equivalent product |
| Police firearms and ammunition | dual | Weapon, but not military use |
| Hunting or sports ammunition | not | Civil |
| Military uniforms, combat boots | core | Specified for forces |
| Armed guarding of a barracks | dual | Named defence use, civil service market |
| Guarding of a town hall | not | Civil |
| Repair of army trucks of a civil type | dual | Named military user, civil-equivalent service |
| Repair of tanks | core | No civil use |
| University drone research, no security use named | not | Use must be named |

Police firearms are an explicit exception to question 1. Label the notice by its main purchase; with mixed lots, any lot that is core makes it core.

Use the TED link for a translation if needed, but do not read its CPV section. No AI label
suggestions. After the 30 practice notices, stop: we fix unclear rules as v2, then freeze before
any gold notice is opened. Practice notices never enter the gold set.
