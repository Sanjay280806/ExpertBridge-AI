# 2. Build the whole workflow first, then add features

Plan decision D21. Accepted, at the direction of the project reviewer.

**Situation.** The specification builds one part after another: first the foundation, then the AI, then tickets. The complete workflow would first run only in the third phase.

**Decision.** Phase 1 builds a simple version of the whole workflow, from login to the mentor's resolution, with interface, backend and AI together. Later phases add features through all layers.

**Why.** Problems between the parts show up early, and there is always something to demonstrate.

**What follows.** Some parts are simple on purpose. They are listed in [implementation-status.md](../implementation-status.md), so that nothing is forgotten.
