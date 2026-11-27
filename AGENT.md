# Agent design

**Track:** Research & Study. **Job:** maintain one authorized submission deadline, preserving evidence and adjacent milestones.

1. A single supervisor watches a bounded local inbox. An operator-controlled publisher installs bytes by atomic rename. Document text cannot choose the authority, destination or permissions.
2. SHA-256 claims each document once. The read-only policy checks the current stored deadline, exact entity and field, source mapping, explicit offset, date validity and allowed extension window. It holds ambiguous and conflicting evidence.
3. llama.cpp b7214 runs Qwen2.5-0.5B-Instruct Q4_K_M locally on CPU. The constrained reply is ALLOW or HOLD on semantic finality, not a command, date or path. ALLOW is necessary but never sufficient.
4. The supervisor serializes its final baseline/stop check with the SQLite transaction that appends the revision and audit entry. The old value and unrelated fields remain. No model or helper has an application tool handle to mutate the registry.
5. Real JSONL events expose operation, reason and costs. The run ID reconstructs the persistent audit. A separate workspace control halts admissions and drives termination of the live worker. Offline diagnostics and optional operator-authorized note filing are separate paths.

**Tools:** Python standard library, SQLite, upstream llama.cpp and Qwen, Bash setup. No hosted model or API key. AI-assisted development. First-party code was written after the official kickoff. The setup fetches and verifies dependencies over HTTPS; inference needs no network.

**Differentiator:** many tools monitor, diff or summarize. This entry actually updates the intended working record and checks what did not change. The supervised worker can be interrupted before mutation, even with a queued follow-up. This is not a claim of being first to track deadlines or cite documents.
