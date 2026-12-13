# Security Policy

## Scope

Report security issues in the following areas:

- Filesystem sandbox escapes (path traversal, symlink escapes, unauthorized writes)
- Shell command allowlist bypasses
- HTTP tool SSRF or private-network access bypasses
- Secret or API key leakage in configs, logs, errors, or trace files

## Reporting

Do not open a public issue for a vulnerability. Send a private report to the repository
maintainers with reproduction steps, affected version, and expected vs actual behavior.

## Supported Versions

Only the latest `0.1.x` release receives fixes.
