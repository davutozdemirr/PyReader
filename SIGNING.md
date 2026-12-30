# Code signing policy

[Download PyReader](https://github.com/davutozdemirr/PyReader/releases/latest) · [Privacy](PRIVACY.md) · [Report a concern](SECURITY.md)

**Status** — The 4.2.1 Windows files are unsigned. The SignPath Foundation has received our application for free code signing. Approval and a signing certificate are pending. SHA-256 checksums detect differences between files but do not identify the publisher.

## Responsibilities

The [repository owner](https://github.com/davutozdemirr) maintains the code, reviews outside contributions and is the designated signing approver. The approver must review the exact commit, workflow origin, artifacts and release metadata. Every signing request requires explicit human approval. Maintainers must use multi-factor authentication for GitHub and SignPath.

For releases accepted into the program, the provider attribution will be **Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org/)**. This attribution applies only to files that carry the verified signature.

## Release checks

1. GitHub Actions builds from the main branch, checks the complete tracked file list, and runs the tests.
2. When signing is configured, the workflow submits the application for approval, verifies the timestamp, certificate subject, product and version, then embeds that signed executable in the installer.
3. A second request covers the installer. The workflow checks the result, runs the installer on a clean runner, matches the installed executable against the signed input and opens the app in both languages.
4. Only signed files that pass these checks can reach the release job. With signing disabled, builds are for verification only. No unsigned GitHub release is created.

## Maintainer configuration

After Foundation acceptance, connect the SignPath GitHub integration to this repository only. Restrict the release policy to the reviewed main-branch workflow. Configure separate ZIP artifact rules for the single application and installer with product name PyReader and the release version.

Store the API token as the GitHub Actions secret `SIGNPATH_API_TOKEN`. Set repository variables `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_POLICY_SLUG`, `SIGNPATH_APP_CONFIG`, `SIGNPATH_SETUP_CONFIG` and `SIGNPATH_SIGNER_SUBJECT` from the approved service configuration. The last variable must match the full certificate subject returned by Windows. Set `SIGNPATH_ENABLED` to `true` only after setup is complete. Use a new version for each publication. Never commit keys, credentials or application forms.

## Microsoft Store

Microsoft handles the signature for Store-distributed MSIX packages after certification. The [packaging script](tools/package_store.py) accepts the reserved product name, package identity and publisher from Partner Center. Keep the submission files outside version control. The Store submission and GitHub signing processes are independent.
