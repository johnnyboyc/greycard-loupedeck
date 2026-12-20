# Code signing policy

**Current status.** The [first Loupedeck+ release](https://github.com/johnnyboyc/greycard-loupedeck/releases/tag/loupedeck-0.14.1)
ships an unsigned editor and unsigned setup. Its embedded upstream
installer retains the original publisher's signature. The fork has yet
to obtain SignPath Foundation approval. A signature on an upstream file
does not cover changes to it or the wrapper that contains it.

## Responsibility

[**johnnyboyc**](https://github.com/johnnyboyc) maintains this fork and
is its committer, reviewer and designated signing approver. This is a
single-maintainer project. The original greycard team manages its own
releases independently.

Before requesting a release signature, the maintainer must use multifactor
authentication on GitHub and SignPath, review all external contributions
and changes relative to the signed upstream release, including build
scripts, workflows, profile contents and dependencies, and inspect the
exact commit and build results. If any of these checks fail, stop the
signing process and investigate.

## Intended signing process

For future releases accepted into the Foundation program, the signing
credit will read “Free code signing provided by [SignPath.io](https://signpath.io),
certificate by [SignPath Foundation](https://signpath.org).” This credit
will apply only to releases identified as signed after verification.

1. A maintainer starts the [Windows setup workflow](.github/workflows/loupedeck-setup.yml)
   on the `loupedeck` branch of this public fork. A GitHub-hosted Windows
   runner checks the upstream source pin and controller mappings, builds
   the editor, and runs the keyboard tests.
2. The maintainer reviews the commit, workflow run and requested artifact
   in SignPath before manually approving the editor. The runner checks the
   returned signature and file against the build before packaging it.
3. The wrapper includes the signed editor, the checksum-pinned official
   installer and the Loupedeck profile. The maintainer reviews and approves
   a separate signing request for that wrapper. Only the fork's two
   executables are submitted for signing.
4. For a public release the runner checks both signatures, publisher,
   timestamps and file contents, then tests the setup and computes
   SHA-256 checksums of the final files. Release publication is a separate
   manual step. A failed signing request stops the run. Test signatures are
   for validation only.

Verify the downloaded setup in Windows using **Properties → Digital
Signatures → Details**. For a Foundation-signed build, expect a valid
signature for **SignPath Foundation** on both the setup and the installed
`greycard-ui.exe`. Check the tag and checksum against the corresponding
[release](https://github.com/johnnyboyc/greycard-loupedeck/releases).

See the [privacy policy](PRIVACY.md) for network activity and local data.
The [maintainer guide](packaging/loupedeck/signpath/README.md) gives the
configuration and release checks.
