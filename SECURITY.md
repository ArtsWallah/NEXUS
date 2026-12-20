# Security policy

Report vulnerabilities privately through GitHub's **Security → Report a vulnerability** option when it is available. If the option is unavailable, use a private channel agreed with the maintainer before sharing details. Include the affected commit or tag, Python version, operating system, impact, and a minimal synthetic reproduction. Share only redacted reports and omit credentials and private repository data.

NEXUS scans files as data. Phase 2 parses Python without executing analyzed code, but its resource limits do not isolate the parser from malicious inputs. Reports can contain file paths, symbol names, and file digests. Review them before sharing.

The project is under active development. Refer to the current `main` branch and its issue history for available fixes.
