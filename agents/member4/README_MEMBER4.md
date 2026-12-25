# Pipeline runner and LabelWriter

Run `python -m agents.member4.demo_member4` from the project root for the six local recipes. See the root README for the UI, evaluation and optional Gemini setup.

```python
from agents.member4.pipeline_runner import KitchenAllergenPipeline

result = KitchenAllergenPipeline().run("Ingredients: 10 g soy sauce")
print(result["stages"])
if result["status"] == "COMPLETED":
    print(result["label"]["allergen_statement"])
else:
    print(result["halt_reason"])
```

The Normalizer returns a validation envelope. Only its record can reach the Researcher. The Reviewer consumes the research rows in ingredient order. The runner checks both status and verdict, problems, flags, contact data and declaration consistency before invoking the Writer.
