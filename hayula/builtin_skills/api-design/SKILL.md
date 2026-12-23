---
name: api-design
description: Design clean, consistent REST/GraphQL/OpenAPI endpoints, schemas, and error handling.
---

# API Design Standards

1. **Consistent Contracts:** Use clear resource nouns, predictable HTTP status codes, and versioned/typed schemas.
2. **Pagination & Limits:** Support cursor/limit pagination on list endpoints and enforce input validation.
3. **Actionable Errors:** Return structured error objects (`code`, `message`, `details`) without leaking stack traces.
