# Evaluation results

Written for developers who change search, prompts or the AI model. Run the checks below before and after each such change, and add the result here.

The questions are in [data/evaluation/questions.json](../data/evaluation/questions.json): 11 questions that the five demo documents answer, and 6 that they do not.

```bash
docker compose exec backend python -m app.evaluation                    # search only
docker compose exec backend python -m app.evaluation --answers --show   # also asks the AI model
```

## Search

16 December 2026, `multi-qa-MiniLM-L6-cos-v1`, five demo documents, minimum relevance 0.35.

| Measure | Result |
|---|---|
| Correct document found | 11 of 11 |
| Correct document ranked first | 11 of 11 |
| Lowest score for a question with an answer | 0.46 |
| Questions without an answer, stopped by the search | 5 of 6 |

The sixth question, "How do I roll back a production deployment?", scores 0.37, because the Git document covers a related subject. There the AI model itself must say that the evidence is insufficient.

**How we chose 0.35.** It lies below every question with an answer and above most questions without one. A higher value would also stop the sixth question, but could block real questions that are worded differently. Once the search drops a passage, nothing can bring it back, while the model still checks what is let through.

**What this does not prove.** The set is small, the same questions were used to choose the limit, and the documents are short and tidy. Slice 2.1 adds more questions, and Phase 2 adds real file formats.

## AI model

MODEL_PLACEHOLDER
