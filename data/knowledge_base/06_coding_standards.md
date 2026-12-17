# Nexora Technologies — Coding Standards

Document ID: NX-06 | Version: 1.0 | Owner: Engineering Architecture

Category: Coding standards and code review

Fictional training material • Internal-demo • Pending project-team approval

## 1. General design principles
Nexora favors readable, testable code over clever shortcuts. Use meaningful names, short focused functions, explicit error handling, and clear boundaries between UI, services and data access. Avoid duplicating business rules across the frontend and backend. Keep configuration out of source code and use validated environment settings. Comments should explain why a decision exists rather than repeating what a statement does. Remove debug prints, dead code and unused imports before requesting review.
## 2. Python and FastAPI
Use snake_case for functions and variables, PascalCase for classes, and UPPER_CASE for constants. Add type hints to public functions and use Pydantic schemas for request and response validation. Route handlers should delegate business decisions to services; database access belongs in a dedicated data-access layer. Use Ruff for linting and formatting, and pytest for tests. Do not catch a broad exception and return a success response. Example: `def normalize_title(title: str) -> str: return title.strip()` illustrates a small pure function. Validate that the resulting title is not empty at the request boundary. Never log the full request if it may contain private information.
## 3. React and TypeScript
Use PascalCase for React component names and camelCase for local variables and functions. Use TypeScript types for API responses; avoid `any` unless a documented integration boundary requires it. Use TanStack Query for server-state requests and React state for local UI state. Components must handle loading, empty, success and error states. Forms need accessible labels and clear error feedback. Use ESLint and Prettier; do not introduce a new UI library without team review. Keep API calls in the API client rather than scattering URLs through components. Never render unsanitized model-generated HTML.
## 4. Acceptance checklist and example
A change is ready for review when it passes formatting, lint, type checks and applicable tests, and includes a short explanation of behavior. Example: a service-request form previously accepted whitespace-only titles. Add a validation rule in the backend, mirror the user-friendly validation in the frontend, and test both a whitespace-only title and a valid title. Avoid changing unrelated modules in the same PR. A reviewer should be able to identify the original requirement, the modified behavior, and the test evidence. For PR approval requirements see NX-07; for test strategy see NX-10.
