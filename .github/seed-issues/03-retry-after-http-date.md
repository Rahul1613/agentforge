# Add `Retry-After` HTTP-date parsing in `post_json_with_retry`

## Context

`_retry_delay` in `src/agentforge/providers/base.py` parses numeric `Retry-After` headers (seconds) but ignores RFC 7231 HTTP-date values.

## Files to Touch

- `src/agentforge/providers/base.py`
- `tests/test_provider_openai_compat.py`

## Acceptance Criteria

- Parse valid HTTP-date `Retry-After` headers using `email.utils.parsedate_to_datetime`.
- Clamp negative delays to `0.0` and cap delays at `60.0` seconds.
- Add a test verifying HTTP-date headers do not fall back to exponential backoff unexpectedly.

## Hint

Standard library `email.utils.parsedate_to_datetime` avoids adding any new dependency.
