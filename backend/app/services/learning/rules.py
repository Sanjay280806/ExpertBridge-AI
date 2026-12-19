"""Skill levels, quiz scoring and the recommendation rules (spec §7.11).

Plain rules that anyone can read and check, not a model. They use only what the person said about
themselves and their quiz results, never their conversations. Every recommendation says why.
"""

import uuid
from dataclasses import dataclass, field

LEVELS = {
    1: "New to it",
    2: "Beginner",
    3: "Working knowledge",
    4: "Confident",
    5: "Expert",
}

# A passed quiz shows the person can work at the level the module teaches up to.
DIFFICULTY_LEVEL = {"beginner": 3, "intermediate": 4, "advanced": 5}
DIFFICULTY_ORDER = {"beginner": 0, "intermediate": 1, "advanced": 2}

PASS_PERCENT = 70


def level_text(level: int) -> str:
    return f"{LEVELS[level]} ({level})"


# --- Quizzes -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Marked:
    question_id: uuid.UUID
    chosen: int | None
    correct: bool


@dataclass(frozen=True)
class QuizResult:
    score: int
    total: int
    marked: list[Marked]

    @property
    def percent(self) -> int:
        return round(100 * self.score / self.total) if self.total else 0

    @property
    def passed(self) -> bool:
        return self.total > 0 and self.percent >= PASS_PERCENT


def score_quiz(correct_options: dict[uuid.UUID, int], answers: dict[uuid.UUID, int]) -> QuizResult:
    """Scored on the server only. A question without an answer counts as wrong."""
    marked = [
        Marked(question, answers.get(question), answers.get(question) == correct)
        for question, correct in correct_options.items()
    ]
    return QuizResult(sum(item.correct for item in marked), len(marked), marked)


def passes(percent: int) -> bool:
    return percent >= PASS_PERCENT


# --- Recommendations ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SkillState:
    skill_id: uuid.UUID
    name: str
    target: int
    self_assessed: int | None
    # From passed quizzes only.
    assessed: int | None
    # The latest quiz in a module of this skill, when it was not passed later.
    failed_quiz: tuple[str, int] | None = None
    # Chosen by the person as a skill to develop (slice 5.3).
    goal: bool = False
    # The name of a category the person is interested in that holds this skill (slice 5.3).
    interest: str | None = None

    @property
    def current(self) -> int | None:
        """A passed quiz is stronger evidence than a self-assessment, and is never lowered by it."""
        if self.assessed is not None:
            return max(self.assessed, self.self_assessed or 0)
        return self.self_assessed


@dataclass(frozen=True)
class ModuleOption:
    module_id: uuid.UUID
    title: str
    skill_id: uuid.UUID
    difficulty: str
    completed: bool = False
    enrolled: bool = False
    # Modules to complete before this one (slice 7.5).
    prerequisites: tuple[uuid.UUID, ...] = ()


@dataclass(frozen=True)
class Endorsement:
    """A module that someone who supports the person recommended (slice 5.6)."""

    module_id: uuid.UUID
    # Who, as the person knows them: "Your mentor Meera Iyer".
    by: str


# A recommendation from a mentor comes before the person's own gaps: someone who knows their work
# chose it.
ENDORSED_GAP = 10


@dataclass(frozen=True)
class Recommendation:
    module_id: uuid.UUID
    skill_id: uuid.UUID
    reasons: list[str] = field(default_factory=list)
    gap: int = 0

    @property
    def reason(self) -> str:
        return " ".join(self.reasons)


def recommend(
    skills: list[SkillState],
    modules: list[ModuleOption],
    endorsements: list[Endorsement] | None = None,
) -> list[Recommendation]:
    """The rules, for each skill:

    1. The level is the quiz result if there is one, otherwise the self-assessment. A skill that is
       not rated counts as level 0.
    2. A skill is used when its level is below the target, its last quiz was not passed, the
       person chose it as a skill to develop, or it is not rated and is in a category the person is
       interested in. Other skills are not used.
    3. For such a skill, recommend the easiest published module of that skill that the person has
       not completed and that teaches above their level. Without such a module, nothing is
       recommended.

    4. A module recommended by a mentor (slice 5.6) is recommended too, unless it is completed,
       with that as the first reason. It comes before every gap.
    5. If the module builds on one that is not completed (slice 7.5), that one is recommended
       instead, and the reason says so. A mentor's own choice stays, with the same advice.

    The biggest gaps come first, then by skill name. A skill to develop counts as a gap of at least
    one, so it comes before an interest, which counts as no gap.
    """
    found: list[Recommendation] = []
    for skill in skills:
        level = skill.current
        base = level or 0
        below = level is not None and level < skill.target
        interested = level is None and skill.interest is not None
        if not (below or skill.failed_quiz or skill.goal or interested):
            continue
        options = sorted(
            (
                module
                for module in modules
                if module.skill_id == skill.skill_id
                and not module.completed
                and DIFFICULTY_LEVEL[module.difficulty] > base
            ),
            key=lambda module: (DIFFICULTY_ORDER[module.difficulty], module.title),
        )
        if not options:
            continue
        module = options[0]
        reasons = []
        if level is not None and skill.assessed is not None and level == skill.assessed:
            reasons.append(f"Your quizzes show {skill.name} at {level_text(level)}.")
        elif level is not None:
            reasons.append(f"You rated {skill.name} as {level_text(level)}.")
        if skill.goal:
            reasons.append(f"You chose {skill.name} as a skill to develop.")
        elif interested:
            reasons.append(f"You are interested in {skill.interest}, which includes {skill.name}.")
        if below:
            reasons.append(f"The target is {level_text(skill.target)}.")
        if skill.failed_quiz:
            title, percent = skill.failed_quiz
            reasons.append(
                f"Your last quiz in {title} scored {percent}%, below the {PASS_PERCENT}% pass mark."
            )
        reasons.append(
            f"{module.title} teaches {skill.name} at {module.difficulty} level, "
            f"up to {level_text(DIFFICULTY_LEVEL[module.difficulty])}."
        )
        gap = max(skill.target - base, 1) if below or skill.goal else 0
        gap += 1 if skill.failed_quiz else 0
        found.append(Recommendation(module.module_id, skill.skill_id, reasons, gap))
    chosen = {item.module_id for item in endorsements or []}
    found = _endorsed(found, skills, modules, endorsements or [])
    found = _prerequisites_first(found, modules, chosen)
    by_name = {skill.skill_id: skill.name for skill in skills}
    return sorted(found, key=lambda item: (-item.gap, by_name.get(item.skill_id, "")))


def _prerequisites_first(
    found: list[Recommendation], modules: list[ModuleOption], keep: set[uuid.UUID]
) -> list[Recommendation]:
    """Goes back to the first module that can be started now. Two modules may build on the same
    one: it is then recommended once, with the reasons of both."""
    by_id = {module.module_id: module for module in modules}

    def first_open(module: ModuleOption, seen: frozenset[uuid.UUID]) -> ModuleOption:
        for before in module.prerequisites:
            earlier = by_id.get(before)
            if earlier is not None and not earlier.completed and before not in seen:
                return first_open(earlier, seen | {before})
        return module

    result: dict[uuid.UUID, Recommendation] = {}
    for item in found:
        module = by_id[item.module_id]
        first = first_open(module, frozenset({module.module_id}))
        if first is not module:
            reason = f"Complete {first.title} first: {module.title} builds on it."
            target = module if module.module_id in keep else first
            item = Recommendation(
                target.module_id, target.skill_id, [*item.reasons, reason], item.gap
            )
        same = result.get(item.module_id)
        if same is not None:
            reasons = list(dict.fromkeys([*same.reasons, *item.reasons]))
            item = Recommendation(item.module_id, item.skill_id, reasons, max(same.gap, item.gap))
        result[item.module_id] = item
    return list(result.values())


def _endorsed(
    found: list[Recommendation],
    skills: list[SkillState],
    modules: list[ModuleOption],
    endorsements: list[Endorsement],
) -> list[Recommendation]:
    """Adds the mentor's reason to a module already recommended, or the module itself."""
    by_module = {module.module_id: module for module in modules}
    by_skill = {skill.skill_id: skill for skill in skills}
    result = list(found)
    for endorsement in endorsements:
        module = by_module.get(endorsement.module_id)
        if module is None or module.completed:
            continue
        reason = f"{endorsement.by} recommended this module."
        index = next(
            (n for n, item in enumerate(result) if item.module_id == module.module_id), None
        )
        if index is not None:
            item = result[index]
            if reason not in item.reasons:
                result[index] = Recommendation(
                    item.module_id,
                    item.skill_id,
                    [reason, *item.reasons],
                    max(item.gap, 0) + ENDORSED_GAP,
                )
            continue
        reasons = [reason]
        skill = by_skill.get(module.skill_id)
        if skill is not None and skill.current is not None:
            reasons.append(f"You rated {skill.name} as {level_text(skill.current)}.")
        if skill is not None:
            reasons.append(
                f"{module.title} teaches {skill.name} at {module.difficulty} level, "
                f"up to {level_text(DIFFICULTY_LEVEL[module.difficulty])}."
            )
        result.append(Recommendation(module.module_id, module.skill_id, reasons, ENDORSED_GAP))
    return result
