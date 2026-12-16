# 1. Use a local AI model first, not Gemini

Plan decision D20. Accepted.

**Situation.** The specification names Gemini as the first AI provider. The college club has a server with Qwen4-35B-A3B and permits its use for this project.

**Decision.** The first provider is `local`, which works with any server that has an OpenAI-compatible API. The address, model name and access key are settings. Gemini stays planned for slice 2.5.

**Why.** No cost for each question, no limit from a free plan, and the data stays on the college's own server.

**What follows.**

- The application depends on the club server. If it is off, or cannot be reached from the place of the demo, there are no AI answers. Check this before every demo.
- Servers accept different optional parameters. If a server rejects a request, the adapter tries again with fewer.
- Only fictional demo data may be sent to this server.
