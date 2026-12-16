---
name: practices
description: Established security standards to review and threat-model against, with when to use each. Use when running *sec review, *sec threat, or *sec audit.
---

# Security practices

Apply every row that matches the change and cite the item ID in findings. These are prompts, not the standards: open the link when a row matches. Versions checked December 2026.

| When | Use | Ask |
|---|---|---|
| Design or new data flow | [STRIDE](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats) | For each trust boundary: spoofing, tampering, repudiation, information disclosure, denial of service, elevation of privilege? |
| Web app or API | [OWASP Top 10:2025](https://owasp.org/Top10/2025/) | Is access checked on every request? Are inputs, defaults, and errors handled safely? |
| Auth, sessions, crypto, sensitive data | [OWASP ASVS 5.0.0](https://asvs.owasp.org/) | Which level (L1 baseline, L2 standard, L3 high assurance) fits the risk, and which requirements apply? |
| Any code finding | [CWE Top 25 (2025)](https://cwe.mitre.org/top25/) | Which weakness is this? Does the diff hit a top-ranked one? |
| CI, release, or deploy workflows | [OWASP Top 10 CI/CD Security Risks](https://owasp.org/www-project-top-10-ci-cd-security-risks/) | Can pipeline inputs run code? Are credentials, permissions, and third-party actions minimal and pinned? |
| Dependencies and published artifacts | [SLSA 1.2](https://slsa.dev/spec/v1.2/) | Is the source of every build input and artifact known and verifiable? |
| LLM features | [OWASP GenAI LLM Top 10 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/) | Can prompts or retrieved content change behavior or leak data? Is model output validated before use? |
| Agents, tools, MCP, skills, prompts | [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/) | Can content redirect an agent's goal or tool use? Are tool permissions least-privilege? Are loaded tools and skills pinned? |
| Process and SDLC audits | [NIST SSDF, SP 800-218 v1.1](https://csrc.nist.gov/pubs/sp/800/218/final) (1.2 is a [draft](https://csrc.nist.gov/pubs/sp/800/218/r1/ipd)) | Are code review, vulnerability tracking, and release protection actually done? |
