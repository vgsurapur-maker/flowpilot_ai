# Architecture and trust boundaries

1. The React client submits a natural-language request.
2. The FastAPI request parser extracts a small set of procurement fields. A deterministic parser is used in this MVP so the demo works without a paid model key.
3. The policy engine evaluates thresholds on the server. Client input cannot mark a workflow as approved.
4. Every new request is stored in SQLite and creates audit events.
5. A separate human approval endpoint changes the workflow state.
6. Simulated execution is rejected unless the workflow is already approved.
7. The simulated purchase order is a demo reference only; no external purchasing or payment occurs.

## State transitions

`PENDING_APPROVAL -> APPROVED -> EXECUTED`

`PENDING_APPROVAL -> REJECTED`

Terminal states cannot be approved or executed again.
