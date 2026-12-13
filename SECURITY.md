# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |
| < 0.1.0 | No |

## Reporting a Vulnerability

Do not open a public GitHub issue for a security vulnerability.

Report privately using either channel:

1. GitHub Security Advisories: `https://github.com/Rahul1613/agentforge/security/advisories/new`
2. Email: `sisoderahul643@gmail.com`

Include the version of `agentforge`, Python version, OS, reproduction steps, and expected versus actual behavior.

## Response Timeline

- Initial acknowledgement: within 72 hours.
- Fix or mitigation target: within 30 days for confirmed issues.

## Scope

In scope:

- Filesystem sandbox escapes (path traversal, symlink escapes, unauthorized writes)
- Shell command allowlist bypasses in `run_command`
- SSRF or private-network access bypasses in `http_get`
- Secret or API key leakage in configs, logs, error messages, or trace files

Out of scope:

- Prompt injection or unexpected outputs from third-party LLM providers
- Vulnerabilities requiring physical access or an already-compromised host
- Denial of service against external services not operated by this project
