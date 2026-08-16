# Product acceptance test

The acceptance set contains 20 questions:

- 10 direct questions
- 5 harder or paraphrased questions
- 5 questions intentionally unsupported by the corpus

Run the retrieval and evidence-policy evaluation without an LLM API call:

```bash
.venv/bin/python scripts/run_acceptance.py
```

Add `--with-generation` after configuring `OPENAI_API_KEY` to evaluate generated answers and citation validity.

## Baseline result — 2026-08-13

- Corpus: 3 curated documents, 15 chunks
- Expected source retrieved within top 4: 15/15 answerable questions
- Correct escalation decision using configured similarity thresholds: 18/20 questions
- False non-refusals: U01 (current Canadian international-card fee) and U04 (weekend phone-support hours)

Both false non-refusals received Limited evidence rather than Strong evidence. They illustrate a known limitation: semantic similarity can be moderate even when a retrieved passage does not contain the requested fact. This is why the UI labels evidence strength as a heuristic and why human escalation remains part of the product design. The baseline is preserved rather than tuning thresholds solely to this small acceptance set.

`results.csv` contains the per-question retrieval and decision trace. Generated-answer correctness remains to be manually scored after the OpenAI-enabled run.

## First generation review — 2026-08-13

The initial OpenAI-enabled run produced valid citations and correct final escalation behavior for all 20 questions. Manual review rated 14 of 15 answerable responses fully grounded and correct. D03 added a mild unsupported implication that successfully processed funds were immediately available for the merchant to use; the source only stated that the flow was complete and the order could be fulfilled. The grounding prompt was tightened to prohibit strengthening or adding conventional implications, and the final measured run is stored in `results_with_generation.csv`.

## Final measured generation result — 2026-08-13

- Expected source retrieved within top 4: 15/15 answerable questions
- Final appropriate answer/escalation decision: 20/20
- Structurally valid citation behavior: 20/20
- Manually reviewed answer correctness and groundedness: 15/15 answerable questions
- Questions sent to OpenAI: 17/20; three Insufficient questions were refused locally
- Median latency for OpenAI-generated or validated responses: approximately 1.4 seconds
- Observed API latency range: approximately 0.9–3.9 seconds

For U01 and U04, retrieval produced Limited evidence, but the model supplied no valid sourced answer. Citation validation therefore downgraded both to escalation. This changed the final escalation result from the retrieval-only baseline's 18/20 to 20/20, demonstrating the value of validating generation rather than relying on similarity alone.
