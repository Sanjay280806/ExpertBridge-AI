# Phase 5 notes: how learning, profiles and mentor discovery work inside

These notes follow every feature added in Phase 5 (slices 5.1 to 5.8) from the click to the result. For each step they name the rule and the file with the code. For earlier parts read [phase-1-notes.md](phase-1-notes.md) (foundation), [phase-2-notes.md](phase-2-notes.md) (AI and knowledge) and [phase-3-notes.md](phase-3-notes.md) (tickets and mentors). For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/learning/service.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [What Phase 5 adds on one page](#1-what-phase-5-adds-on-one-page)
2. [The recommendation rules](#2-the-recommendation-rules)
3. [The features (slices 5.1 to 5.8)](#3-the-features-slices-51-to-58)
   - [3.1 From skill gap to progress (slice 5.1)](#31-from-skill-gap-to-progress-slice-51)
   - [3.2 Profile and picture (slice 5.2)](#32-profile-and-picture-slice-52)
   - [3.3 Welcome steps at the first sign-in (slice 5.3)](#33-welcome-steps-at-the-first-sign-in-slice-53)
   - [3.4 Catalogue and learning content management (slice 5.4)](#34-catalogue-and-learning-content-management-slice-54)
   - [3.5 Quiz attempts and reviews (slice 5.5)](#35-quiz-attempts-and-reviews-slice-55)
   - [3.6 Goals, interests and modules from a mentor (slice 5.6)](#36-goals-interests-and-modules-from-a-mentor-slice-56)
   - [3.7 Progress over time, sharing and confidence checks (slice 5.7)](#37-progress-over-time-sharing-and-confidence-checks-slice-57)
   - [3.8 Find and request a mentor (slice 5.8)](#38-find-and-request-a-mentor-slice-58)
4. [Two examples, step by step](#4-two-examples-step-by-step)
5. [Database changes in Phase 5](#5-database-changes-in-phase-5)
6. [Rules that protect every feature](#6-rules-that-protect-every-feature)
7. [When something changes at the same time or is refused](#7-when-something-changes-at-the-same-time-or-is-refused)
8. [Important numbers](#8-important-numbers)
9. [Tests](#9-tests)
10. [Not in Phase 5](#10-not-in-phase-5)
11. [Find it fast](#11-find-it-fast)

## 1. What Phase 5 adds on one page

Phases 1 to 4 help with the question of today. Phase 5 helps a junior need less help tomorrow: they find a **skill gap**, close it with a **module**, see their **progress**, and find a **mentor** who supports them.

```text
First sign-in ──► Welcome steps (once): check job title, meet the mentor,
                  choose interests and skills to develop
                        │
                        ▼
Learning page ──► rate skills 1 to 5, tick skills to develop, choose interests
                        │
                        ▼
rules.recommend() compares level and target ──► module + every reason in words
   ▲                    │
   │                    ▼
   │     enrol ──► lessons ──► quiz (scored on the server)
   │                    │         ├── 70% or more: the skill level rises
   │                    │         └── below 70%: the skill stays recommended
   │                    ▼
   │     all lessons done + quiz passed ──► module completed ──► My progress
   │                                                                │
   │                                              shared only if the junior agrees
   │                                                                ▼
Find a mentor ──► request ──► accept ──► the mentor recommends or assigns modules
```

The AI model takes no part in any of this. Skill levels, quiz scores and recommendations are plain Python rules, and learning never reads private conversations.

### Words added in Phase 5

| Word | Meaning |
|---|---|
| Self-assessed level | What the person says about a skill, from 1 (New to it) to 5 (Expert) |
| Assessed level | What passed quizzes show. Only a passed quiz raises it, and nothing lowers it |
| Current level | The higher of the two levels above. Empty when the person has neither |
| Target level | The level a person should reach. 3 (Working knowledge) for every demo skill |
| Skill to develop (`is_learning_goal`) | A skill the person ticked as a goal |
| Interest (`user_interests`) | A category the person is interested in, such as "Databases and SQL" |
| Enrolment | The record that a person takes a module: `enrolled` or `completed` |
| Recommended / Assigned | The two kinds of `learning_assignments`: a suggestion, or a module to do with an optional due date |
| Share (`learning_shares`) | The junior's consent that their mentor may see their progress |
| Confidence check | An optional question, before and after, that only the person who answered can see |
| Mentor assignment | The relationship between a junior and their mentor. At most one is active per junior |

### New permissions

Four permissions were added in [core/permissions.py](../backend/app/core/permissions.py). Everything else in Phase 5 is open to every signed-in person, for their own records only.

| Permission | Who has it | What it allows |
|---|---|---|
| `learning.manage` | Admin | Write skills, modules, lessons and quizzes, and switch confidence checks on |
| `learning.assign` | Mentor, admin | Recommend or assign modules |
| `mentors.request` | Junior | Ask a mentor to become theirs |
| `mentoring.provide` | Mentor | Edit their mentor profile, and accept or decline requests |

## 2. The recommendation rules

*Plan slices 5.1, 5.3 and 5.6.*

All rules are in [services/learning/rules.py](../backend/app/services/learning/rules.py). The file does not use the database, so each rule can be read and tested alone. `recommendations` in [services/learning/service.py](../backend/app/services/learning/service.py) loads the data and calls `rules.recommend`. Nothing is stored: the list is calculated again on every request, so a change shows at once.

**Step 1: find the current level.** `SkillState.current` takes the higher of the self-assessment and the quiz result. A person who passed a quiz and later rates themselves lower keeps the quiz level.

**Step 2: decide whether the skill needs learning.** One reason is enough:

| Reason | Sentence the person reads |
|---|---|
| The level is below the target | "You rated Git as Beginner (2). The target is Working knowledge (3)." |
| The latest quiz for the skill was not passed | "Your last quiz in Git basics scored 60%, below the 70% pass mark." |
| The person ticked it as a skill to develop | "You chose Git as a skill to develop." |
| It is not rated, and it belongs to an interest | "You are interested in Git and version control, which includes Git." |

A skill that is not rated, not ticked and not in an interest is left out. The rules do not guess.

**Step 3: choose one module.** The easiest published module of that skill that the person has not completed and that teaches **above** their level. Beginner modules teach up to level 3, intermediate up to 4 and advanced up to 5 (`DIFFICULTY_LEVEL`). Without such a module, nothing is recommended. The last reason always says what the module teaches.

**Step 4: put them in order.** The biggest gap comes first, then the skill name:

| Case | Gap |
|---|---|
| Below the target, or a skill to develop | Target minus level, and at least 1 |
| Only an interest | 0 |
| The latest quiz was not passed | 1 more |
| Recommended by a mentor or admin (`ENDORSED_GAP`) | 10 more, so it comes before everything else |

**Step 5: add the mentor's word.** `_endorsed` puts "Your mentor Meera Iyer recommended this module." in front of the other reasons, or adds the module if the rules had not found it. Completed modules are left out. A module that was **assigned** has its own list, **From your mentor**, so it is not repeated here.

The home page shows the first three recommendations, the Learning page shows all of them.

## 3. The features (slices 5.1 to 5.8)

### 3.1 From skill gap to progress (slice 5.1)

*Plan slice 5.1.*

**What the user sees.** The page **Learning** lists six skills (Git, SQL, APIs, Debugging, Testing, Security basics). The person chooses a level for each, and **Recommended for you** shows modules with their reasons. A module page has lessons in Markdown and a quiz. Anyone can read a published module, but marking lessons as done and taking the quiz need **Enrol**. **My progress** shows completed modules, finished lessons, levels and attempts.

**How a module is completed:**

1. `enroll` creates one `learning_enrollments` row. Enrolling again returns the same one.
2. `complete_lesson` adds one `lesson_progress` row per lesson. Marking a lesson twice changes nothing.
3. `submit_quiz` checks that each answer belongs to this quiz (`422 INVALID_ANSWERS` otherwise), and `rules.score_quiz` counts the points. An unanswered question counts as wrong.
4. A passed quiz (70% or more) raises `assessed_level` to the level the module teaches up to. It is never lowered.
5. `_check_completion` runs after every lesson and every quiz. The module becomes `completed` when every lesson is done **and** the quiz, if there is one, was passed in any attempt. The order does not matter.

Without an enrolment, steps 2 and 3 answer `409 NOT_ENROLLED`.

| Step | File | Functions |
|---|---|---|
| Learning page | [frontend/features/learning/learning-view.tsx](../frontend/features/learning/learning-view.tsx) | `LearningView`, `Skills`, `SkillRow`, `Recommendations` |
| Module, lessons & quiz | [frontend/features/learning/module-view.tsx](../frontend/features/learning/module-view.tsx) | `ModuleView`, `EnrollButton`, `LessonCard`, `Quiz`, `QuizResultView` |
| Progress page | [frontend/features/learning/progress-view.tsx](../frontend/features/learning/progress-view.tsx) | `ProgressView` |
| Server requests | [frontend/features/learning/queries.ts](../frontend/features/learning/queries.ts) | `useAssessSkill`, `useEnroll`, `useCompleteLesson`, `useSubmitQuiz` |
| Endpoints | [api/v1/learning.py](../backend/app/api/v1/learning.py), [api/v1/profile.py](../backend/app/api/v1/profile.py) | `list_skills`, `enroll`, `complete_lesson`, `submit_quiz`, `my_progress`, `my_recommendations`, `assess_skill` |
| Records & completion | [services/learning/service.py](../backend/app/services/learning/service.py) | `assess`, `enroll`, `complete_lesson`, `submit_quiz`, `_check_completion`, `recommendations` |
| Scoring & rules | [services/learning/rules.py](../backend/app/services/learning/rules.py) | `score_quiz`, `passes`, `recommend` |
| Response shapes | [services/learning/present.py](../backend/app/services/learning/present.py) | `detail`, `recommendations`, `progress` |

### 3.2 Profile and picture (slice 5.2)

*Plan slice 5.2.*

**What the user sees.** A click on your name in the side bar opens **Your profile**. You can change your name, email, job title, experience, start date and picture. Role, department and team are shown under "Set by an administrator" and have no input field.

**How changes stay safe:**

1. `ProfileIn` in [schemas.py](../backend/app/schemas.py) accepts only the permitted fields. A request with `roles`, `team_id`, `department`, `is_active` or another managed field is refused with `422` and a clear message, so hiding the field on the page is not the only protection.
2. A new email needs the current password, and must not be in use (`409 EMAIL_TAKEN`). Demo accounts keep their email (`403 DEMO_EMAIL_FIXED`), so the sign-in details in the README stay correct.
3. `clean_avatar` reads the picture's first bytes, not its file name, and accepts only PNG and JPEG up to 1 MB. `image_size` reads the size from the header **before** the picture is decoded, because a small file can unpack to gigabytes.
4. The server draws the picture again as a new PNG of at most 512 pixels a side. This also removes hidden details, such as where a photo was taken.
5. `GET /users/me/avatar` returns only your own picture. Its address contains a version that changes with each new picture, so the browser never shows an old one.

| Step | File | Functions |
|---|---|---|
| Profile page | [frontend/features/profile/profile-view.tsx](../frontend/features/profile/profile-view.tsx) | `ProfileView`, `ProfileForm`, `Picture`, `Managed` |
| Picture or initials | [frontend/features/profile/avatar.tsx](../frontend/features/profile/avatar.tsx) | `Avatar` |
| Endpoints | [api/v1/profile.py](../backend/app/api/v1/profile.py) | `update_me`, `upload_avatar`, `get_avatar`, `remove_avatar`, `my_skills` |
| Checks & picture cleaning | [services/profile.py](../backend/app/services/profile.py) | `update`, `_check_new_email`, `clean_avatar`, `image_size`, `set_avatar` |

### 3.3 Welcome steps at the first sign-in (slice 5.3)

*Plan slice 5.3.*

**What the user sees.** A new person is led to **Welcome** from every page, once. The three steps are:

1. **About you:** role and team (read only), job title, experience, and the assigned mentor, or a line that says none is assigned yet.
2. **How help works:** the AI answers from company documents, it can be wrong, and sensitive or risky questions belong with a person.
3. **What you want to learn:** interests and skills to develop.

Everything can be skipped.

**How it works:**

1. `OnboardingGate` wraps every signed-in page. While `onboarding_completed` is false, it sends the person to `/welcome`. Afterwards `/welcome` leads home. This only sets the order of the pages: no permission depends on it.
2. `complete` in [services/onboarding.py](../backend/app/services/onboarding.py) locks the user's row, checks that each choice exists (at most 20 of each kind), saves everything in one transaction, and sets `onboarding_completed`. A second time gives `409 ONBOARDING_DONE`.
3. The choices feed the rules directly. A new person who ticks Git arrives at a home page that already recommends Git basics, before rating anything.

The demo account `junior4` (Nora Patel) shows these steps. Migration `0027` marked every account that existed before as already onboarded.

| Step | File | Functions |
|---|---|---|
| Page order | [frontend/features/onboarding/onboarding-gate.tsx](../frontend/features/onboarding/onboarding-gate.tsx), [frontend/app/(app)/layout.tsx](<../frontend/app/(app)/layout.tsx>) | `OnboardingGate`, `SignedInLayout` |
| The three steps | [frontend/features/onboarding/welcome-view.tsx](../frontend/features/onboarding/welcome-view.tsx) | `WelcomeView`, `Steps`, `AboutYou`, `HowHelpWorks`, `Choices` |
| Endpoints | [api/v1/profile.py](../backend/app/api/v1/profile.py) | `get_onboarding`, `complete_onboarding` |
| Saving the choices | [services/onboarding.py](../backend/app/services/onboarding.py) | `complete`, `mentor_of`, `_check_known` |

### 3.4 Catalogue and learning content management (slice 5.4)

*Plan slice 5.4.*

**What the user sees.** Everyone gets a module catalogue on **Learning**, with a search box and filters by skill and level. Admins also get **Learning content**: all modules with their status and how many people enrolled and completed them, a module editor, and the list of skills with their target levels.

**The life of a module:**

| Status | Who sees it |
|---|---|
| `draft` | Admins. Every new module starts here |
| `published` | Everyone. Needs at least one lesson (`409 MODULE_EMPTY`) |
| `archived` | Not in the catalogue or the recommendations any more |

A person who is already enrolled keeps access to a module that is archived or moved back to draft (`get_module`).

**Rules that protect learners ([services/learning/manage.py](../backend/app/services/learning/manage.py)):**

1. A lesson that someone has completed cannot be deleted (`409 LESSON_IN_USE`), only edited. The last lesson of a published module cannot be deleted either.
2. A quiz question has 2 to 6 different answers, and one is correct.
3. Skill names and module titles are unique (`409 NAME_TAKEN`).
4. `_reorder` changes the order in two steps, through negative positions, because each position in a module is unique in the database.
5. Admins see numbers only, never who enrolled or how they did.

Demo content is in [seed_learning.py](../backend/app/seed_learning.py): Git basics, SQL fundamentals and Unit testing (beginner), and API debugging (intermediate). Debugging and Security basics have no module yet.

| Step | File | Functions |
|---|---|---|
| Catalogue | [frontend/features/learning/learning-view.tsx](../frontend/features/learning/learning-view.tsx) | `Catalogue` |
| Admin list & skills | [frontend/features/learning-admin/modules-admin-view.tsx](../frontend/features/learning-admin/modules-admin-view.tsx) | `ModulesAdminView`, `Modules`, `NewModule`, `Skills`, `NewSkill` |
| Module editor | [frontend/features/learning-admin/module-editor.tsx](../frontend/features/learning-admin/module-editor.tsx) | `ModuleEditor`, `Publishing`, `Details`, `Lessons`, `Questions` |
| Forms | [frontend/features/learning-admin/forms.tsx](../frontend/features/learning-admin/forms.tsx) | `ModuleForm`, `LessonForm`, `QuestionForm` |
| Endpoints | [api/v1/learning_manage.py](../backend/app/api/v1/learning_manage.py) | `create_module`, `update_module`, `add_lesson`, `order_lessons`, `add_question` |
| Search & rules | [services/learning/service.py](../backend/app/services/learning/service.py), [services/learning/manage.py](../backend/app/services/learning/manage.py) | `list_modules`, `update_module`, `delete_lesson`, `_check_question`, `_reorder` |

### 3.5 Quiz attempts and reviews (slice 5.5)

*Plan slice 5.5.*

**What the user sees.** Every attempt is kept and numbered ("Attempt 2"), with the best score on the module page. **See answers** opens an attempt and shows each question, every option, your answer, the correct one and the explanation. A quiz can be repeated as often as you like.

**How the answers stay secret until you submit:**

1. The module page is built from `QuizQuestionOut`, which has only the question and its options. `correct_option` and `explanation` do not exist in that shape, so they cannot be found in the browser's network tab.
2. They leave the server in two places for learners: the result of a submitted quiz, and the review of your own past attempt. Admins see them in the editor.
3. `submit_quiz` stores a copy of each question, option, choice, correct answer and explanation in `quiz_attempts.review_json`. If an admin edits the quiz later, your old attempt still shows what you saw.
4. `get_attempt` looks for the attempt ID **and** your user ID. Someone else's attempt is a `404`.

Attempts from before this slice have no copy. They show their score and say that the answers were not kept.

| Step | File | Functions |
|---|---|---|
| Attempt page | [frontend/features/learning/attempt-view.tsx](../frontend/features/learning/attempt-view.tsx) | `AttemptView` |
| Attempt list & answers | [frontend/features/learning/parts.tsx](../frontend/features/learning/parts.tsx) | `AttemptRows`, `QuestionResults` |
| Endpoint | [api/v1/learning.py](../backend/app/api/v1/learning.py) | `get_attempt` |
| Copy & numbering | [services/learning/service.py](../backend/app/services/learning/service.py) | `submit_quiz`, `attempts`, `get_attempt` |
| Shapes with and without answers | [schemas.py](../backend/app/schemas.py) | `QuizQuestionOut`, `QuizQuestionResult`, `QuizReviewOut` |

### 3.6 Goals, interests and modules from a mentor (slice 5.6)

*Plan slice 5.6.*

**What the user sees.**

- **Juniors** tick "I want to develop Git" beside a skill and change their interests at any time. The recommendations change at once. **My progress** lists every rating they gave.
- **Mentors and admins** have **Assign learning**: choose a person, a module, **Recommend** or **Assign** (with an optional due date), and write why. They see what they sent and can withdraw it.
- **The learner** gets a notification, and sees the module with the reason under **From your mentor** and on the home page under **Your learning**.

**How it works ([services/learning/assignments.py](../backend/app/services/learning/assignments.py)):**

1. `_learner` decides on every request. A mentor may act only for juniors with an **active** mentor assignment to them (`403 NOT_YOUR_MENTEE`). An admin may act for any active person. Nobody can assign to themselves.
2. Only published modules can be sent, and a due date cannot be in the past.
3. A person has at most one open entry per module, checked by a database index (`409 ALREADY_ASSIGNED`).
4. Withdrawing sets `withdrawn_at`. The row is kept.
5. Sending a module never shows the learner's progress. That needs the learner's consent (slice 5.7).
6. Each rating is also added to `skill_assessments`, so the history is never overwritten.

In the demo, Meera Iyer recommends SQL fundamentals to Arun Kumar.

| Step | File | Functions |
|---|---|---|
| Goals & interests | [frontend/features/learning/learning-view.tsx](../frontend/features/learning/learning-view.tsx), [frontend/features/learning/choices.tsx](../frontend/features/learning/choices.tsx) | `SkillRow`, `InterestChoices` |
| Modules from a mentor | [frontend/features/learning/choices.tsx](../frontend/features/learning/choices.tsx) | `FromMentor`, `AssignmentRows` |
| Assign learning page | [frontend/features/learning-assign/assign-view.tsx](../frontend/features/learning-assign/assign-view.tsx) | `AssignView`, `AssignForm`, `Given` |
| Endpoints | [api/v1/learning_assign.py](../backend/app/api/v1/learning_assign.py), [api/v1/profile.py](../backend/app/api/v1/profile.py) | `list_learners`, `create_assignment`, `withdraw_assignment`, `my_assignments`, `set_goal`, `put_interests`, `skill_history` |
| Who may act for whom | [services/learning/assignments.py](../backend/app/services/learning/assignments.py) | `_learner`, `create`, `withdraw`, `mine`, `endorsements` |
| Home page panels | [services/dashboard.py](../backend/app/services/dashboard.py) | `_learning` |

### 3.7 Progress over time, sharing and confidence checks (slice 5.7)

*Plan slice 5.7. Implements decision D19.*

**What the user sees.** **My progress** has a timeline of everything the person did, and a checkbox "Let Meera Iyer see my progress", which is off by default. While it is on, the mentor finds the junior under **Your mentees' progress** on **Assign learning** and can open skills, modules, quiz results and the timeline.

**How sharing works ([services/learning/progress.py](../backend/app/services/learning/progress.py)):**

1. `set_sharing` opens a `learning_shares` row for the junior's current mentor. Unticking closes every open row at once. Closed rows are kept as a record of the consent.
2. `shared_learner` checks two things on **every** request: the row is open, **and** this person is still the junior's active mentor.
3. Every refusal is the same `404`: not shared, not your junior, or no such person. Nobody learns anything from the difference. Admins get the same `404`.
4. Each view by the mentor is written to the audit log (`learning.progress_viewed`).
5. `history` builds the timeline from the enrolments, lessons, quizzes and ratings themselves. There is no separate log that could be wrong.

**Confidence checks (D19).** An admin can switch them on under **Learning content**. They are off by default. Then a learner can say how confident they feel, from 1 to 5, before and after a module, and about their own resolved ticket. For a ticket, both questions are asked after it is resolved, "before" looking back. Each can be answered once. Only the person sees the answers: they are not part of what a mentor sees, and the audit log does not contain the rating.

| Step | File | Functions |
|---|---|---|
| Timeline, sharing & confidence | [frontend/features/learning-progress/parts.tsx](../frontend/features/learning-progress/parts.tsx) | `MyHistory`, `SharingCard`, `ConfidenceCard`, `MyConfidence` |
| What the mentor sees | [frontend/features/learning-progress/mentee-views.tsx](../frontend/features/learning-progress/mentee-views.tsx) | `MenteeList`, `SharedProgressView` |
| Switch for admins | [frontend/features/learning-admin/modules-admin-view.tsx](../frontend/features/learning-admin/modules-admin-view.tsx) | `ConfidenceSetting` |
| Endpoints | [api/v1/learning_progress.py](../backend/app/api/v1/learning_progress.py) | `my_history`, `put_sharing`, `list_mentees`, `shared_progress`, `add_confidence_check` |
| Consent & timeline | [services/learning/progress.py](../backend/app/services/learning/progress.py) | `history`, `set_sharing`, `mentees`, `shared_learner` |
| Confidence checks & switch | [services/learning/confidence.py](../backend/app/services/learning/confidence.py), [services/settings.py](../backend/app/services/settings.py) | `record`, `own`, `enabled`, `put` |

### 3.8 Find and request a mentor (slice 5.8)

*Plan slice 5.8.*

**What the user sees.**

- **Juniors** have **Find a mentor**: every mentor with name, job title, team, expertise, availability and working hours, a search box, and filters by skill, area and team. A mentor's page has **Ask to be my mentor** with an optional message. The home page shows **Your mentor**, or how to find one.
- **Mentors** have **Mentoring**: open requests with **Accept** or **Decline** (a reason is required), and their own profile to edit.

**How it works ([services/mentoring.py](../backend/app/services/mentoring.py)):**

1. `MentorProfileOut` is the complete list of what others may see. It has no email, workload or tickets.
2. The skill filter looks for the skill's name or its category inside the mentor's expertise tags. "SQL" therefore finds "Databases and SQL".
3. A junior has at most one open request (`409 REQUEST_PENDING`), and can cancel it. A mentor who does not take requests, or who already is their mentor, cannot be asked.
4. `accept` does everything in one transaction: it ends the junior's earlier mentor assignment, withdraws the consent to share progress with anyone else, starts the new assignment, and notifies the junior. A new mentor therefore never inherits the consent given to the earlier one.
5. `decline` stores the reason. The notification does not contain it; only the junior reads it, on **Find a mentor**.

**Good to know.** The mentor profile is the one from Phase 3, so editing it also changes ticket routing. Expertise tags decide which tickets match. A mentor who is **Away**, or who unticks **I take new mentee requests**, is also skipped when new tickets are routed (`can_take` in [services/tickets/routing.py](../backend/app/services/tickets/routing.py)). The checkbox text names only mentee requests.

| Step | File | Functions |
|---|---|---|
| Directory & request | [frontend/features/mentors/directory-view.tsx](../frontend/features/mentors/directory-view.tsx) | `MentorDirectoryView`, `MentorSearch`, `MentorProfileView`, `RequestPanel`, `MyRequests` |
| Mentoring page | [frontend/features/mentors/mentoring-view.tsx](../frontend/features/mentors/mentoring-view.tsx) | `MentoringView`, `IncomingRequests`, `RequestCard`, `ProfileForm` |
| Home page panel | [frontend/features/dashboard/home-view.tsx](../frontend/features/dashboard/home-view.tsx) | `YourMentor` |
| Endpoints | [api/v1/mentors.py](../backend/app/api/v1/mentors.py) | `list_mentors`, `get_mentor`, `send_request`, `cancel_request`, `accept_request`, `decline_request`, `update_my_mentor_profile` |
| Rules | [services/mentoring.py](../backend/app/services/mentoring.py) | `directory`, `send`, `accept`, `decline`, `cancel`, `update_profile` |

## 4. Two examples, step by step

### Example A: Sam closes a gap in Security basics

This is Journey D in [frontend/tests/e2e/journeys.spec.ts](../frontend/tests/e2e/journeys.spec.ts). The test first adds a small module, "Keeping secrets out of code", because the demo data has none for this skill.

1. **Rate.** Sam Carter (`junior3`) opens **Learning** and rates Security basics as "New to it". `assess` saves the level in `user_skills` and adds a row to `skill_assessments`.
2. **Recommend.** The page asks for the recommendations again. Level 1 is below target 3, so the module appears with "You rated Security basics as New to it (1). The target is Working knowledge (3)."
3. **Learn.** Sam enrols and marks both lessons as done. The module is not complete yet, because the quiz is still open.
4. **Quiz.** Sam submits the answers. The server scores 2 of 2 (100%), raises the assessed level to 3, and `_check_completion` marks the module as completed.
5. **Progress.** **My progress** shows the completed module, the new level and the timeline.
6. **Privacy.** Another junior (`junior2`) asks for Sam's attempt and progress directly, and gets `404` both times.

### Example B: Sam finds a mentor and shares progress

1. **Search.** Sam has no mentor. On **Find a mentor**, the filter SQL shows Meera Iyer, whose expertise includes "Databases and SQL".
2. **Ask.** Sam sends a request with a message. `send` creates a `pending` request and notifies Meera. Sam's home page says "Waiting for Meera Iyer".
3. **Accept.** Meera opens **Mentoring** and accepts. An active mentor assignment now exists, and Sam is notified.
4. **Recommend.** Sam now appears in Meera's list on **Assign learning**. Meera recommends SQL fundamentals with a reason. It comes first in Sam's recommendations, even if Sam never rated SQL.
5. **Share.** Meera cannot see Sam's progress yet. Sam ticks "Let Meera Iyer see my progress", and **View progress** appears for Meera.
6. **Stop.** Sam unticks it. Meera's next request gets `404`, and the page says "Progress not shared".

## 5. Database changes in Phase 5

Phase 5 adds migrations `0025` to `0031` in [backend/migrations/versions](../backend/migrations/versions). They were first written as `0018` to `0024` and renumbered when Phase 4 was merged.

| Migration | New tables or columns | Purpose |
|---|---|---|
| `0025_learning.py` | Tables `skills`, `user_skills`, `learning_modules`, `learning_lessons`, `quiz_questions`, `learning_enrollments`, `lesson_progress`, `quiz_attempts` | The whole learning loop (slice 5.1) |
| `0026_profile.py` | Columns `avatar_key`, `onboarding_date` on `users` | Picture and start date (slice 5.2) |
| `0027_onboarding.py` | Tables `mentor_assignments`, `user_interests`; column `is_learning_goal` on `user_skills` | Welcome choices and the junior's own mentor (slice 5.3) |
| `0028_quiz_review.py` | Column `review_json` on `quiz_attempts` | Copy of the quiz as it was answered (slice 5.5) |
| `0029_learning_assignments.py` | Tables `skill_assessments`, `learning_assignments` | Rating history, and modules from mentors and admins (slice 5.6). Copies the existing ratings into the history |
| `0030_sharing_and_confidence.py` | Tables `learning_shares`, `confidence_checks`, `app_settings` | Consent, confidence checks and their switch (slice 5.7) |
| `0031_mentor_requests.py` | Table `mentor_requests` | Requests to become someone's mentor (slice 5.8) |

Slice 5.4 needed no migration. Migrations `0029` and `0031` also add the four new notification types.

**Rules the database itself guards**, with indexes that apply only to open rows:

| Index | Guarantees |
|---|---|
| `uq_mentor_assignments_active_junior` | One active mentor per junior |
| `uq_mentor_requests_pending_junior` | One open mentor request per junior |
| `uq_learning_assignments_open` | One open recommendation or assignment per person and module |
| `uq_learning_shares_open` | One open consent per junior and mentor |

## 6. Rules that protect every feature

| Rule | How it works | File |
|---|---|---|
| **Learning records are private** | Every query is filtered by the signed-in user. Another person's records are `404` | [services/learning/service.py](../backend/app/services/learning/service.py) |
| **Consent is checked each time** | An open share **and** an active mentor assignment, on every request | [services/learning/progress.py](../backend/app/services/learning/progress.py) |
| **Conversations are never used** | The rules receive only ratings, quiz results, goals, interests and mentor recommendations | [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| **Every recommendation is explained** | `Recommendation.reasons` is a list of sentences, shown in full | [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| **Not for employment decisions** | The learning pages say so, as §7.11 asks | `LearningPrivacyNote` in [frontend/features/learning/parts.tsx](../frontend/features/learning/parts.tsx) |
| **Quiz answers stay on the server** | The shape sent before submission has no field for them | [schemas.py](../backend/app/schemas.py) |
| **No change to your own role** | Managed fields are refused with `422`, not ignored | `ProfileIn` in [schemas.py](../backend/app/schemas.py) |
| **Mentors act only for their juniors** | Checked from the active mentor assignments, not from the page | [services/learning/assignments.py](../backend/app/services/learning/assignments.py) |
| **Permitted mentor fields only** | `MentorProfileOut` has no email, workload or tickets | [schemas.py](../backend/app/schemas.py) |
| **No reasons in notifications** | A decline reason stays on the junior's own page | [services/mentoring.py](../backend/app/services/mentoring.py) |

The four new notification types (`learning_assigned`, `mentor_request_received`, `mentor_request_accepted`, `mentor_request_declined`) each have their own switch on the Notifications page.

## 7. When something changes at the same time or is refused

| Situation | What happens | Code |
|---|---|---|
| **An admin edits a quiz after you took it** | Your score and the stored questions stay as they were | `submit_quiz` in [services/learning/service.py](../backend/app/services/learning/service.py) |
| **An admin archives a module you are taking** | It leaves the catalogue, but you can finish it | `get_module` in [services/learning/service.py](../backend/app/services/learning/service.py) |
| **You fail a quiz** | Your level does not fall. The skill is recommended again with your score as a reason | `_failed_quizzes` in [services/learning/service.py](../backend/app/services/learning/service.py) |
| **Two people send the same module to one junior** | The second gets `409 ALREADY_ASSIGNED` and is told to withdraw the first one | `create` in [services/learning/assignments.py](../backend/app/services/learning/assignments.py) |
| **A junior changes mentor** | The earlier mentor loses access at once. Sharing starts again at "off" | `accept` in [services/mentoring.py](../backend/app/services/mentoring.py) |
| **A request was already cancelled or answered** | The mentor gets `409 REQUEST_DECIDED` | `_open_request` in [services/mentoring.py](../backend/app/services/mentoring.py) |
| **The welcome steps are sent twice** | The second gets `409 ONBOARDING_DONE`. The first choices stay | `complete` in [services/onboarding.py](../backend/app/services/onboarding.py) |
| **Confidence checks are switched off** | The questions disappear, and the server refuses new answers (`409 CONFIDENCE_CHECKS_OFF`) | `record` in [services/learning/confidence.py](../backend/app/services/learning/confidence.py) |
| **The AI model is down** | Nothing in Phase 5 changes. Learning and mentoring never call it | – |

## 8. Important numbers

| Number | Meaning | Place |
|---|---|---|
| 70% | Pass mark of a quiz | `PASS_PERCENT` in [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| 1 to 5 | Skill levels, and confidence ratings | `LEVELS` in [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| 3 | Default target level of a skill | `TARGET_LEVEL` in [seed_learning.py](../backend/app/seed_learning.py) |
| 3 / 4 / 5 | Level that a beginner, intermediate or advanced module teaches up to | `DIFFICULTY_LEVEL` in [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| +10 | How far a mentor's recommendation moves a module up | `ENDORSED_GAP` in [services/learning/rules.py](../backend/app/services/learning/rules.py) |
| 2 to 6 | Answers per quiz question | `MIN_OPTIONS`, `MAX_OPTIONS` in [services/learning/manage.py](../backend/app/services/learning/manage.py) |
| 50,000 chars | Longest lesson | `LessonIn` in [schemas.py](../backend/app/schemas.py) |
| 60 events / 20 attempts | Shown on the progress page | `HISTORY_LIMIT` in [services/learning/progress.py](../backend/app/services/learning/progress.py), `progress` in [services/learning/present.py](../backend/app/services/learning/present.py) |
| 3 | Recommendations, and modules from a mentor, on the home page | [services/dashboard.py](../backend/app/services/dashboard.py) |
| 20 | Most interests, and most skills to develop, in one save of the welcome steps | `MAX_CHOICES` in [services/onboarding.py](../backend/app/services/onboarding.py) |
| 1 MB / 4096 px / 512 px | Picture: largest file, largest side accepted, largest side kept | `AVATAR_MAX_BYTES`, `AVATAR_MAX_PIXELS`, `AVATAR_SIZE` in [services/profile.py](../backend/app/services/profile.py) |
| 15 tags of 50 chars | Expertise in a mentor profile | `MentorProfileIn` in [schemas.py](../backend/app/schemas.py) |
| 1,000 / 500 chars | Longest message to a mentor, and longest decline reason | `MentorRequestIn`, `MentorDeclineIn` in [schemas.py](../backend/app/schemas.py) |
| 20 | Answered requests a mentor still sees beside the open ones | `RECENT_DECIDED` in [services/mentoring.py](../backend/app/services/mentoring.py) |

## 9. Tests

`python scripts/verify.py` runs all checks. The last recorded results, from [implementation-status.md](implementation-status.md), are for Phase 4 and Phase 5 together after the merge:

| Check | Result |
|---|---|
| Backend tests | 1286 passed, 2 failed |
| Website tests | 455 passed, 2 failed |
| Browser tests | Not run again after the merge. Before it, all 10 passed for Phase 5, with Journey D |

The four failures are in Phase 4 tests (`test_article_reviews.py`, `article-editor` and `knowledge-base`) and also occur on the Phase 4 branch alone.

### Backend tests added in Phase 5 (`backend/tests`)

| Feature | Test file |
|---|---|
| Recommendation rules, scoring, and the whole loop from gap to progress | [test_learning.py](../backend/tests/test_learning.py) |
| Profile fields, refused role changes, email and picture | [test_profile.py](../backend/tests/test_profile.py) |
| Welcome steps and the first recommendations | [test_onboarding.py](../backend/tests/test_onboarding.py) |
| Catalogue, module editor, publishing and archiving | [test_learning_manage.py](../backend/tests/test_learning_manage.py) |
| Attempt numbers, stored answers, and no answers before submission | [test_quiz_attempts.py](../backend/tests/test_quiz_attempts.py) |
| Goals, interests, and who may assign to whom | [test_learning_assign.py](../backend/tests/test_learning_assign.py) |
| Timeline, consent and confidence checks | [test_learning_sharing.py](../backend/tests/test_learning_sharing.py) |
| Mentor directory, requests and profiles | [test_mentoring.py](../backend/tests/test_mentoring.py) |

### Website tests added in Phase 5 (`frontend/tests`)

| File | Checks |
|---|---|
| [unit/learning.test.tsx](../frontend/tests/unit/learning.test.tsx) | Ratings, catalogue, quiz, attempts, goals and modules from a mentor |
| [unit/profile.test.tsx](../frontend/tests/unit/profile.test.tsx) | Editable and fixed fields, email change and picture |
| [unit/onboarding.test.tsx](../frontend/tests/unit/onboarding.test.tsx) | The three steps and the page order |
| [unit/learning-admin.test.tsx](../frontend/tests/unit/learning-admin.test.tsx) | Module list, editor, lessons, questions and skills |
| [unit/learning-assign.test.tsx](../frontend/tests/unit/learning-assign.test.tsx) | Recommend, assign, refuse and withdraw |
| [unit/learning-progress.test.tsx](../frontend/tests/unit/learning-progress.test.tsx) | Sharing, the mentor's view and confidence checks |
| [unit/mentors.test.tsx](../frontend/tests/unit/mentors.test.tsx) | Directory, requests, answers and mentor profile |
| [e2e/journeys.spec.ts](../frontend/tests/e2e/journeys.spec.ts) | **Journey D** (rate → recommendation → lessons → quiz → progress → no access for another junior) |

Journey D needs a freshly seeded system. If Sam Carter has already reached the target for Security basics, the test skips itself.

## 10. Not in Phase 5

- **Admins assigning a mentor to a junior.** Today the relationship comes from the demo data or an accepted request: slice 6.3.
- **Mentors or reviewers writing learning content.** Only admins can: slice 6.3.
- **Ticket feedback as a reason for a recommendation.** Only a mentor's explicit recommendation counts.
- **Invitations, registration and password reset:** slices 6.1 and 6.2.
- **Learning figures for the organisation:** slices 6.8 and 6.9.
- **Booking sessions with a mentor:** Phase 7.
- **Showing your picture to others.** Only you see it. Others see your name and job title.

## 11. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Pass mark, level names or recommendation rules | `PASS_PERCENT`, `LEVELS`, `recommend` in [services/learning/rules.py](../backend/app/services/learning/rules.py). The level names are also in `LEVELS` in [frontend/features/learning/queries.ts](../frontend/features/learning/queries.ts) |
| Demo skills, modules, lessons or quizzes | [seed_learning.py](../backend/app/seed_learning.py). It only adds what is missing |
| Who mentors whom in the demo | `DEMO_MENTORS` in [seed.py](../backend/app/seed.py) |
| When a module counts as completed | `_check_completion` in [services/learning/service.py](../backend/app/services/learning/service.py) |
| Which profile fields people may change | `ProfileIn` in [schemas.py](../backend/app/schemas.py), `ProfileForm` in [frontend/features/profile/profile-view.tsx](../frontend/features/profile/profile-view.tsx) |
| The text of the welcome steps | [frontend/features/onboarding/welcome-view.tsx](../frontend/features/onboarding/welcome-view.tsx) |
| What a mentor sees of shared progress | `shared_progress` in [api/v1/learning_progress.py](../backend/app/api/v1/learning_progress.py), `SharedProgressView` in [frontend/features/learning-progress/mentee-views.tsx](../frontend/features/learning-progress/mentee-views.tsx) |
| What the mentor directory shows | `MentorProfileOut` in [schemas.py](../backend/app/schemas.py), `profile_out` in [services/mentoring.py](../backend/app/services/mentoring.py) |
| Whether confidence checks start on or off | `DEFAULTS` in [services/settings.py](../backend/app/services/settings.py) |
| Who may manage, assign or mentor | `ROLE_PERMISSIONS` in [core/permissions.py](../backend/app/core/permissions.py) |

### Questions you may get

**Does the AI decide what I should learn?**
No. `rules.recommend` is ordinary Python code. The same ratings, quiz results and choices always give the same recommendations, and every reason is written out. The specification asks for this in §7.11.

**Does the system read my chats to judge my skills?**
No. The learning code never reads conversations or messages. It uses only what you rated or chose, your quizzes, and what a mentor recommended.

**Can my mentor or an admin see my quiz results?**
Your mentor can, but only while you share your progress with them. Other mentors, other juniors and admins never can. Admins see only how many people enrolled in and completed a module.

**I passed the quiz, so why is the module not completed?**
Every lesson must also be marked as done. The module completes by itself when the last part is finished.

**Can I raise my level by rating myself higher?**
Your current level becomes higher, but the quiz result is stored separately and is shown beside the skill ("Quizzes show …"). If you rate yourself lower than your quiz result, the quiz result counts.

**What happens to my old mentor when a new one accepts?**
That relationship ends, and so does your consent to share with them. Both records are kept with an end date. The new mentor sees nothing until you agree again.
