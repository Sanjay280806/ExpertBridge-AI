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

16 December 2026, Qwen4-35B-A3B (`Qwen4-35B-A3B-EXL3-v2-16GB`, 32,768 tokens of context) on the college club server with TabbyAPI. Reasoning effort `low`, prompt `assistant_v1`.

| Measure | Result |
|---|---|
| Answered, with a source from the correct document | 11 of 11 |
| Correctly refused, because the documents do not cover it | 6 of 6 |
| No answer from the model | 0 |
| Time for one answer | Usually 2 to 5 seconds. The slowest of 34 answers took 11 seconds |

For the questions without an answer, the search stops five before the model is asked. The sixth reaches the model, and the model itself says that the passages are not enough.

**What the server supports.** Answers in a fixed JSON format (`json_schema`) work. The reasoning text arrives in a separate field, which the backend ignores. Switching the reasoning off with `LOCAL_LLM_REASONING_EFFORT=off` also works.

**What this does not prove.** We compared the answers with the documents by hand, in one run. The model can word an answer differently each time, and one run cannot show rare mistakes. Slice 2.1 adds more questions.
