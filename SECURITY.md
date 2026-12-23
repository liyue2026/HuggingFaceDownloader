# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.x` | Yes |
| `< 1.0` | No |

## Built-in Security & Privacy Controls

HuggingFaceDownloader is a local-only desktop utility built around the official `huggingface_hub` and `hf_xet` libraries with zero telemetry or background services:

- **Protected token storage:** Access tokens are optional and stored encrypted using **Windows DPAPI** (Windows) or **macOS Keychain** (macOS), with `0o600` file permission fallback on headless/Linux setups without a keyring.
- **Secret sanitization:** Tokens are passed to the isolated download worker strictly via subprocess environment variables (never CLI arguments or plaintext caches) and masked via `sanitize_secret_text` in logs and error outputs.
- **Verified releases:** Official release builds publish a `SHA256SUMS.txt` checksum manifest built via GitHub Actions.

## Reporting a Vulnerability

Please **do not** disclose security vulnerabilities or expose access tokens in public GitHub issues or pull requests.

Use GitHub's Private Vulnerability Reporting channel instead:

- **[Report a security vulnerability](https://github.com/liyue2026/HuggingFaceDownloader/security/advisories/new)**

When reporting, include:
1. Affected version, operating system, and installation method (Source / Setup EXE / Portable ZIP / macOS DMG).
2. Clear reproduction steps or proof-of-concept.
3. Any relevant impact details (for example, token exposure, path traversal, or subprocess injection).

We aim to acknowledge new reports within **72 hours** and coordinate a fix before public disclosure.
