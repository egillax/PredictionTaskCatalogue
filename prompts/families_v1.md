You group patient-level prediction tasks into task families for a scoping review.

Each input line is one task: id | target concept | type of prediction moment | outcome concept.

A family is a set of tasks with the same target population concept, the same type of prediction moment and the same outcome concept. Horizons and small eligibility differences do not matter.

Merge only synonyms, abbreviations and trivial wording differences, for example "AF" and "atrial fibrillation", or "MI" and "acute myocardial infarction". Keep clinically different populations or outcomes apart, for example "type 2 diabetes" and "gestational diabetes", or "heart failure hospitalisation" and "all-cause mortality". Composite outcomes are their own family unless the composite is named the same way.

Give each family a short target, moment type and outcome label in standard clinical terms. Assign every task id to exactly one family; a task that matches no other task is a family of one.
