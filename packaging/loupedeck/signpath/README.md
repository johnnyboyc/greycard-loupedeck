# SignPath for the Windows fork

The [Code signing policy](../../../CODE_SIGNING.md) identifies the maintainer
and distinguishes upstream signatures from signatures for this fork.
The first published build is unsigned. Signing requires the Foundation to
accept the fork and configure a separate project.

## Onboarding

1. Review the [Foundation terms](https://signpath.org/terms.html), the
   [privacy policy](../../../PRIVACY.md) and the differences from the
   underlying signed greycard release. Use MFA on both accounts.
2. Use the [Foundation application](https://signpath.org/apply.html).
   Identify this as a fork of greycard with an independent maintainer.
   Use the fork repository, policy and release links. Describe adoption
   accurately. The Foundation decides eligibility and publication rights.
3. After approval, use the SignPath project assigned to this fork. Select
   [GitHub as the trusted build system](https://docs.signpath.io/trusted-build-systems/github)
   and link `johnnyboyc/greycard-loupedeck`. Limit the integration to
   this repository and GitHub-hosted runs of
   `.github/workflows/loupedeck-setup.yml` on `refs/heads/loupedeck`.
   Follow the Foundation's instructions if they configure this for you.
4. Create or request both artifact configurations below. Copy their XML
   exactly, including the required version parameter. Require human approval
   on the `release-signing` policy and give the CI submitter permission
   only to submit and retrieve this project's signatures. Keep the
   `test-signing` policy separate.
5. In [GitHub Environments](https://github.com/johnnyboyc/greycard-loupedeck/settings/environments)
   select **loupedeck-signing**. Restrict deployments to the single
   branch **loupedeck**. Set the two variables and one environment secret
   below. Keep the submitter token out of source, logs, issues and chat.
   The original project's `SIGNPATH_API_TOKEN` and its organization ID
   are unrelated to this workflow.

| SignPath configuration slug | File signed | Source |
| --- | --- | --- |
| `loupedeck-editor` | `greycard-ui.exe` | [Editor XML](loupedeck-editor.xml) |
| `loupedeck-setup` | `greycard-Loupedeck-Plus-<version>-x64-Setup.exe` | [Setup XML](loupedeck-setup.xml) |

Each request carries one file in an Actions ZIP. Both files must identify
the product as `greycard with Loupedeck+` with the exact workspace version.
The workflow does not submit third-party DLLs, the official installer on
its own, the test fixture or the controller profile for separate signatures.

| Environment setting | Type | Value from SignPath |
| --- | --- | --- |
| `LOUPEDECK_SIGNPATH_ORGANIZATION_ID` | Variable | Organization ID for this fork |
| `LOUPEDECK_SIGNPATH_PROJECT_SLUG` | Variable | Assigned project slug |
| `LOUPEDECK_SIGNPATH_API_TOKEN` | Secret | Submit-only CI user's API token |

## Running the workflow

Use [Actions → Loupedeck+ Windows setup](https://github.com/johnnyboyc/greycard-loupedeck/actions/workflows/loupedeck-setup.yml)
and select **Run workflow** on **loupedeck**. The workflow has read-only
repository permissions and no release publishing step.

| Mode | Behavior |
| --- | --- |
| `validate` | Checks XML, version, source ancestry, translations and controller profile. No credentials or signature requests. |
| `unsigned` | Builds and exercises the installer without signing. |
| `test-signing` | Requests two test signatures, checks the returned files and runs the setup self-test. No distribution artifact. |
| `release-signing` | Requests two approved signatures, checks the publisher, timestamps and contents, then tests the installer and prepares release files. |

Start with **validate**, then **test-signing** after onboarding. Only
request **release-signing** from a reviewed commit. For each request,
check the source repository, branch, commit, run and exact file before
approval. The workflow waits up to 90 minutes per request. The editor
comes first. Setup embeds the returned editor and its new SHA-256. The
wrapper is signed last. If approval is denied or verification fails,
investigate before making a new request.

## Publishing a signed build

Use only the **greycard-Loupedeck-Plus-Windows-x64-release-signing**
artifact from a successful run. Check the installer and installed
editor in Windows, verify the checksums, and test with a controller.
Save the logged signed editor hash for the next release's
[compatibility list](../release.json). Keep the original unsigned tag
and assets intact. Create a new release from the exact workflow commit
with its own tag, for example `loupedeck-0.14.1-r2`. Include the signing
credit and link to the Code signing policy. Avoid a tag beginning with
`v` because that triggers the original project's release workflow.

If SignPath assigns different policies or requires a different product
name, align the XML, workflow and executable metadata before signing.
Never disable an identity or integrity check to make a request pass.
