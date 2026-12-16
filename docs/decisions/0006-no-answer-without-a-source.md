# 6. Show no AI answer without a valid source

Accepted.

**Situation.** A language model can give a wrong answer that sounds right, and can invent sources.

**Decision.** The backend checks every answer. Sources that were not supplied to the model are removed. If no valid source is left, the answer is not shown, and the user reads "insufficient evidence". If the search finds nothing relevant, the model is not asked at all.

**Why.** For a junior, a wrong answer that looks certain is worse than no answer, because a mentor is one click away.

**What follows.**

- Sometimes a correct answer is withheld because the model did not name its source.
- A valid source shows where the answer comes from. It does not prove that the answer is right. The interface therefore always asks the reader to check important guidance.
- The limit for "relevant" is set with fixed test questions. See [evaluation.md](../evaluation.md).
