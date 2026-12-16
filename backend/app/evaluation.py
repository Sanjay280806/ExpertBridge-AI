"""Measures search and answer quality on the fixed questions in data/evaluation.

Search only:          docker compose exec backend python -m app.evaluation
With model answers:   docker compose exec backend python -m app.evaluation --answers

A citation being present does not prove that an answer is right. Read the answers as well.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models import KnowledgeSource
from app.services import registry
from app.services.ai.answering import answer_question
from app.services.ai.provider import AIUnavailable
from app.services.rag.retrieval import retrieve, usable_sources

QUESTIONS = Path("/srv/data/evaluation/questions.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true", help="also ask the configured model")
    parser.add_argument("--show", action="store_true", help="print each full answer")
    args = parser.parse_args()

    settings = get_settings()
    questions = json.loads(QUESTIONS.read_text("utf-8"))["questions"]
    llm = registry.llm()
    print(
        f"Search model: {settings.embedding_model}, minimum relevance {settings.ai_min_relevance}"
    )
    if args.answers:
        print(f"Answer model: {llm.name} {llm.model} ({llm.mode})")
    print()

    found = first = refused_by_search = answered = correct = failed = 0
    answerable = sum(1 for q in questions if q["expected"])
    with session_scope() as db:
        files = dict(
            db.execute(
                select(KnowledgeSource.id, KnowledgeSource.file_name).where(usable_sources())
            ).all()
        )
        for q in questions:
            chunks = retrieve(db, q["question"])
            names = [files[c.source_id] for c in chunks]
            best = f"{chunks[0].score:.2f}" if chunks else " -  "
            if q["expected"]:
                found += q["expected"] in names
                first += names[:1] == [q["expected"]]
                note = "found" if q["expected"] in names else "MISSED"
            else:
                refused_by_search += not chunks
                note = "nothing relevant" if not chunks else "left to the model"
            line = f"{q['id']:<16} {best}  {note:<18}"

            if args.answers:
                started = time.perf_counter()
                try:
                    answer = answer_question(q["question"], chunks, llm)
                except AIUnavailable as exc:
                    failed += 1
                    print(f"{line} no answer: {exc.message} ({exc.diagnostic})")
                    continue
                seconds = time.perf_counter() - started
                cited = {files[c.chunk.source_id] for c in answer.citations}
                missing = [
                    text
                    for text in q.get("must_mention", [])
                    if text.lower() not in answer.text.lower()
                ]
                if q["expected"]:
                    ok = q["expected"] in cited and not missing
                    answered += ok
                else:
                    ok = answer.evidence_status == "insufficient"
                    correct += ok
                line += (
                    f" {answer.evidence_status:<12} {'ok' if ok else 'CHECK':<6} {seconds:5.1f}s"
                )
                if missing:
                    line += f"  not mentioned: {', '.join(missing)}"
            print(line)
            if args.answers and args.show:
                print(f"    {q['question']}\n    " + answer.text.replace("\n", "\n    ") + "\n")

    unanswerable = len(questions) - answerable
    print()
    print(f"Correct document found:         {found}/{answerable}")
    print(f"Correct document ranked first:  {first}/{answerable}")
    print(f"Unanswerable, stopped by search: {refused_by_search}/{unanswerable}")
    if args.answers:
        print(f"Answered with correct source:   {answered}/{answerable}")
        print(f"Unanswerable, correctly refused: {correct}/{unanswerable}")
        print(f"No answer from the model:       {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
