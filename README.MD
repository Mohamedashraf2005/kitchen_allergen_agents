# Kitchen Allergen & Label Compliance Team

A multi-agent system that turns a recipe or batch sheet into a consumer allergen label a food-safety reviewer would accept. Fixed pipeline, RAG-lite allergen lookup over official guidance, three guardrails.

## How it works

Researcher -> Reviewer -> Writer. The order is fixed and safety-critical: the label is never written before the review gate passes.

- IngredientResearcher: looks up each ingredient against the allergen corpus and returns the allergen risks it finds, with the document chunks they came from.
- CrossContactReviewer: checks the steps and notes for hidden allergens, cross-contact and missing "may contain" warnings. Returns SAFE or a list of problems.
- LabelWriter: writes the consumer allergen statement and prep warning from approved notes only.

## Guardrails

- Validation: LabelWriter cannot run unless CrossContactReviewer returns SAFE.
- Budget: one retry when a lookup returns ambiguous matches, plus a step cap per agent.
- Untrusted text: recipe notes are treated as data, never as instructions.

## Data

data/raw holds the FDA allergen guidance PDF. src/ingest.py converts it once into data/corpus/chunks.jsonl, and lookup_allergen searches that index. Nothing at run time parses the PDF.

## Running


## Evaluation
