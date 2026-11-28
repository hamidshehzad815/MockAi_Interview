# Backend developer

## Key areas
- **APIs:** REST design (resources, methods, status codes), versioning, pagination, idempotency, validation and error responses
- **Data:** relational modelling, SQL, indexes and query plans, transactions and isolation, migrations, when to use a NoSQL store
- **Performance:** caching (what, where, invalidation), N+1 queries, connection pools, profiling before optimising
- **Reliability:** timeouts, retries with backoff, idempotent handlers, queues and background jobs, graceful degradation
- **Security:** authentication vs authorisation, password hashing, secrets handling, input validation, SQL injection, least privilege
- **Testing and delivery:** unit vs integration tests, test data, CI, logging and monitoring, safe deploys and rollbacks
- **Design:** separating layers, trade-offs between simple and scalable, reading and improving existing code

## By level
- **Beginner:** explains core ideas correctly in their own words (what an index is, what a status code means, why passwords are hashed); can describe a small API they built. Precise vocabulary is a bonus, not a requirement.
- **Intermediate:** makes and justifies practical choices (which index, where to cache, how to paginate), names trade-offs, knows common failure modes (N+1, missing timeouts, race conditions) and how they found or fixed them.
- **Advanced:** reasons about systems under load and failure (consistency vs availability, back-pressure, data migrations without downtime), compares several designs with clear criteria, and talks about measuring results.

## Strong answers include
- A direct answer first, then the reasoning
- A concrete example from real work or a realistic scenario
- The trade-off: what the choice costs and when it would be wrong
- How they would check it works (tests, metrics, logs)

## Example questions (for inspiration, don't copy)
- How would you design the API for creating and listing orders, including pagination?
- A page became slow after a release. How would you find the cause?
- When would you add an index, and what does it cost?
- How do you make a payment endpoint safe to retry?
- How should a service store and check user passwords?
