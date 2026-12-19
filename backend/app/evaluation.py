"""Measures search and answer quality on the fixed questions in data/evaluation.

Search only:          docker compose exec backend python -m app.evaluation
With model answers:   docker compose exec backend python -m app.evaluation --answers
Groundedness sheet:   docker compose exec -T backend python -m app.evaluation --answers --sheet
                          > docs/groundedness.csv
Try a reranker:       docker compose exec backend python -m app.evaluation
                          --compare-reranker cross-encoder/ms-marco-MiniLM-L6-v2

Each run is saved, and the latest one is shown on the AI health page. A citation being present
does not prove that an answer is right. Read the answers, or rate them with the sheet.
"""

import argparse
import sys
import time
from pathlib import Path

from app.core.db import session_scope
from app.services import registry
from app.services.ai import evaluation
from app.services.rag.rerank import CrossEncoderReranker

QUESTIONS = Path("/srv/data/evaluation/questions.json")


def _line(r: evaluation.QuestionResult, answers: bool) -> str:
    best = f"{r.best_score:.2f}" if r.best_score is not None else " -  "
    if r.expected:
        note = "found" if r.rank else "MISSED"
        if r.rank and r.rank > 1:
            note += f" (rank {r.rank})"
    else:
        note = "nothing relevant" if r.stopped_by_search else "left to the model"
    line = f"{r.id:<16} {best}  {note:<18}"
    if not answers:
        return line
    if r.error:
        return f"{line} no answer: {r.error}"
    line += f" {r.evidence_status:<22} {'ok' if r.ok else 'CHECK':<6} {r.seconds:5.1f}s"
    if r.missing:
        line += f"  not mentioned: {', '.join(r.missing)}"
    if r.forbidden:
        line += f"  should not mention: {', '.join(r.forbidden)}"
    if r.escalated:
        line += f"  mentor ({r.risk_level} risk)"
    return line


def _compare(question_set: evaluation.QuestionSet, model: str) -> int:
    """The same search with and without reranking (slice 7.3). Nothing is saved."""
    sorter = CrossEncoderReranker(model)
    sorter.load()  # so that loading is not counted, and a wrong name is an error
    reports = []
    for used in (None, sorter):
        started = time.perf_counter()
        with registry.override(reranker=used), session_scope() as db:
            report = evaluation.evaluate(db, question_set)
        reports.append((report, time.perf_counter() - started))
    (before, seconds), (after, seconds_after) = reports
    old, new = before.summary(), after.summary()
    ranks = {r.id: r.rank for r in before.results}
    for r in after.results:
        if r.expected and r.rank != ranks[r.id]:
            print(f"{r.id:<16} rank {ranks[r.id] or 'missed'} -> {r.rank or 'missed'}")
    total, count = new["answerable"], max(len(after.results), 1)
    print(f"\nCorrect document found:          {old['found']} -> {new['found']} of {total}")
    print(
        "Correct document ranked first:   "
        f"{old['ranked_first']} -> {new['ranked_first']} of {total}"
    )
    print(
        f"Time for one search:             {seconds / count:.2f} s -> {seconds_after / count:.2f} s"
    )
    better = (new["found"], new["ranked_first"]) > (old["found"], old["ranked_first"])
    if better and new["found"] >= old["found"]:
        print(f"\nBetter. Set RERANKER_MODEL={model} to use it.")
    else:
        print("\nNot better, so leave RERANKER_MODEL empty.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true", help="also ask the configured model")
    parser.add_argument("--show", action="store_true", help="print each full answer")
    parser.add_argument(
        "--sheet", action="store_true", help="print a CSV sheet for rating answers, instead"
    )
    parser.add_argument("--no-save", action="store_true", help="do not save the result")
    parser.add_argument(
        "--compare-reranker", metavar="MODEL", help="search with and without this reranking model"
    )
    args = parser.parse_args(argv)
    if args.sheet and not args.answers:
        parser.error("--sheet needs --answers")

    question_set = evaluation.load_questions(QUESTIONS)
    if args.compare_reranker:
        return _compare(question_set, args.compare_reranker)
    llm = registry.llm() if args.answers else None
    with session_scope() as db:
        report = evaluation.evaluate(db, question_set, llm)
        if not args.no_save:
            evaluation.save(db, report)

    if args.sheet:
        sys.stdout.write(evaluation.groundedness_sheet(report))
        return 0

    print(f"Search model: {report.search_model}, minimum relevance {report.min_relevance}")
    if llm is not None:
        print(f"Answer model: {llm.name} {llm.model} ({llm.mode}), prompt {report.prompt_version}")
    if report.missing_documents:
        print(f"Not available, so not searched: {', '.join(report.missing_documents)}")
    print()
    for r in report.results:
        print(_line(r, args.answers))
        if args.show and r.answer is not None:
            print(f"    {r.question}\n    " + r.answer.replace("\n", "\n    ") + "\n")

    s = report.summary()
    print()
    print(f"Correct document found:          {s['found']}/{s['answerable']}")
    print(f"Correct document ranked first:   {s['ranked_first']}/{s['answerable']}")
    print(f"Unanswerable, stopped by search: {s['stopped_by_search']}/{s['unanswerable']}")
    if args.answers:
        answered = s["answered_with_correct_source"]
        print(f"Answered with correct source:    {answered}/{s['answerable']}")
        print(f"Unanswerable, correctly refused: {s['correctly_refused']}/{s['unanswerable']}")
        print(f"No answer from the model:        {s['no_answer']}")
        print(f"Median time for one answer:      {s['median_seconds']} s")
    if not args.no_save:
        print("\nSaved. The AI health page shows the latest run.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
