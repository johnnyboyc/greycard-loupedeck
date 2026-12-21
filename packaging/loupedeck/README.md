# Windows setup for greycard and Loupedeck+

This independent Windows x64 build adds [Loupedeck+ controls](../../docs/notes/loupedeck-plus.md)
to greycard. [The release manifest](release.json) records the exact source
commit and original Windows package hashes used by this checkout.

## Install or update

1. Use Windows 10 or 11 x64 with .NET Framework 4.8 and the Loupedeck
   software. The tested device is the Loupedeck+ with Loupedeck 6.4.1.
2. Close greycard. Run the [latest Loupedeck+ setup EXE](https://github.com/johnnyboyc/greycard-loupedeck/releases/latest)
   and select **Install**. Setup runs for the current Windows user.
3. On first use, confirm the profile import if Loupedeck asks. Leave
   **Adapt to App** enabled in Loupedeck so it can follow greycard.
4. Launch greycard from the usual Start menu shortcut. Open a photo in
   **Develop**, turn Exposure right and left, then press to reset.

The setup is a single offline EXE. It contains the unmodified, signed
upstream installer, the custom editor and a native .lp5 profile.
The original Loupedeck+ 0.14.1 setup and editor are unsigned.
Windows may show an unknown publisher. Check the release notes and compare
the EXE with SHA256SUMS from the same build before running it.
See the [Code signing policy](../../CODE_SIGNING.md) and [Privacy policy](../../PRIVACY.md).

The standard installer sets up the CLI, libraries, shortcut, file associations
and uninstaller. When these runtime files and registration already match,
setup skips the upstream installer. It verifies the editor before replacing it
and checks the resulting file. With an already current installation it only
checks for the controller profile. There is no extra resident program.

### Controller profiles

Setup never edits the live Logi configuration. It checks for a matching
greycard profile and leaves it in place, including older profiles named
**greycard 0.13.1 Loupedeck+**. This label records the original release.
The profile follows the `greycard-ui` process.

If no profile exists, setup opens the package through the registered
Loupedeck .lp5 handler. If the software is missing, install Loupedeck and
run setup again. A conflicting or incomplete existing profile needs a
manual decision in Loupedeck. Setup displays the saved package path under
`%LOCALAPPDATA%\greycard-loupedeck\Profiles`. A detected profile does
not prove that a device is connected or that every mapping is unchanged.

### Recovery

Run the **same** setup and select **Restore official app** to reinstall
the original greycard release. This removes the extra dial commands and
keeps the profile. Use **Install** to add them again. Use the normal
Windows Apps settings to uninstall greycard completely.

Before changing the application, setup saves the previous executable under
`%LOCALAPPDATA%\greycard-loupedeck\Backups\<SHA256>`. Keep previous
executables with their matching runtimes. Setup refuses unknown editors,
inconsistent registrations and newer versions. The setup log for the
nested official installer is `%LOCALAPPDATA%\greycard-loupedeck\official-setup.log`.
Preferences, photos, catalogs, models and previously configured profiles
are outside the wrapper's write paths.

## Controls

Turn right to increase, left to decrease and press to reset. The commands
operate on global edits in Develop. Camera white balance resets are
handled by greycard. The Custom and Fn+Custom layers mirror Main and Fn.

| Control | Adjustment | Step |
| --- | --- | --- |
| Exposure | Exposure | 0.05 EV |
| Contrast | Contrast | 0.02 |
| Highlights, Shadows, Whites | Matching slider | 0.05 |
| Blacks | Blacks | 0.01 |
| Clarity, Vibrance, Saturation | Matching slider | 0.01 |
| Temperature | White balance | 50 K for raw files, 1 mired for rendered images |
| Tint | White balance tint | 0.001 |
| D1 | Dehaze | 0.01 |
| D2 | Texture | 0.01 |
| Fn+Exposure | Midtones | 0.05 |
| Fn+D1 | Vignette | 0.05 |
| Large wheel | Browse photos | Previous or next |
| Fn+large wheel | Brush size | Bracket keys |

See [controls.json](controls.json) for all 45 direct shortcuts.
Exposure down uses Shift+F16 to avoid a Directory Opus shortcut. The
export uses Windows key identifiers from a UK layout. The eight color
wheels and local mask adjustments are outside this implementation.

## Build from source

Use a short checkout path, Python 3.11 or newer, the x64 MSVC Rust
toolchain (1.98.0 for this revision), Visual Studio C++ build tools,
the Windows SDK and CMake. The wrapper uses the Windows .NET Framework
compiler. See the upstream build instructions for other development
requirements. No local profile, photograph or user settings are used.

```powershell
cargo build --locked --release -p greycard-ui
cargo test --locked -p greycard-ui --bin greycard-ui keys::tests -- --test-threads=2
python packaging/loupedeck/build.py
```

The output in `target/loupedeck/dist` contains the setup EXE, a standalone
profile for manual import and SHA256SUMS. Use `--profile-only` to validate
the mapping and build just the profile. Use `--downloads` for a directory
with the two original Windows assets and `--gui` for another target path.
An optional `--previous-gui` tests an upgrade on a copy of a recognized
older build. The production installer accepts no custom app or profile path.

The script verifies the upstream download hashes and installer signature,
checks the editor version, packages only the four exported profile files,
and compares every direct control with the Rust bindings and Windows key
codes. The fixture exercises Install, repeat installation, restore,
reapplication, profile conflicts, damaged runtime files, unknown builds
and downgrade refusal. It substitutes the pinned upstream ZIP for Inno
Setup and a temporary profile directory for Loupedeck. The production EXE
also tests its embedded payloads in isolation.

The [manual workflow](../../.github/workflows/loupedeck-setup.yml) runs on
the fork's `loupedeck` branch. The default `validate` mode checks the
configuration without sending a signing request. The `unsigned` and
`release-signing` modes also test the real nested installer on a hosted
Windows runner. Follow the [SignPath guide](signpath/README.md) to set
up signing and check the final deliverables. Manual builds only produce
test artifacts. The stable release workflow handles publication.

| EXE switch | Behavior |
| --- | --- |
| No arguments | Interactive wizard |
| `--verify` | Read-only check of installed editor, runtime and profile presence |
| `--self-test` | Check embedded files and replacement logic in a temporary folder |
| `--install` | Install without the wrapper wizard. Loupedeck may display an import prompt |
| `--restore` | Restore this version's official app without the wizard |

Exit code 0 indicates completion. Code 2 means the editor is present
and profile setup needs attention. Code 1 indicates an error, 3 indicates
cancellation and 64 indicates invalid arguments.

## Daily releases on GitHub

[Stable greycard releases](https://github.com/johnnyboyc/greycard-loupedeck/actions/workflows/loupedeck-stable.yml)
runs on GitHub-hosted machines at 08:00 Europe/London. A summary links
to upstream development commits. Only a newer stable release with the
Windows x64 packages starts an update. The schedule can be delayed.

GitHub can [pause schedules after 60 days of inactivity](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows).
Every Wednesday at 07:23 UK time, [Keep greycard release checks active](https://github.com/johnnyboyc/greycard-loupedeck/actions/workflows/refresh-release-schedule.yml)
uses the GitHub Actions API to refresh itself and the daily release check.
It can recover an inactivity pause and leaves manual pauses alone.
It runs without a checkout or a personal token and never starts a build.

GitHub does not guarantee that refreshing an active workflow resets the
inactivity timer. If both schedules stop, enable the weekly workflow on
the Actions page and select **Run workflow** on `loupedeck`. Its summary
shows which schedules it refreshed. To pause updates intentionally, disable
the daily release workflow. It will stay paused until you re-enable it.

Use **Run workflow** on `loupedeck` with **check** to inspect the versions,
**rehearse** to also test the current installer on disposable Windows,
or **update** to run the same process as the schedule. The first two
options cannot create an update PR or publish a release.

The fork permits Actions to create pull requests. The workflow uses
short-lived GitHub tokens. It never submits a review. Each release uses
one `sync/greycard-<version>` branch with the current fork and the original
tagged commit as parents. The import keeps the fork's workflows, policies
and packaging. Sign-off checks the import itself and verifies the external
parent against the original public release. Normal contribution rules remain
in effect for other PRs. An unresolved conflict produces a draft for review.

The controller explicitly runs CI and sign-off on the proposed commit.
It also builds and tests the installer, including an upgrade from a copy of
the last published editor. The merge requires successful checks, an unchanged
PR and a matching merge tree. GitHub branch protection still applies.

After merging, a fresh runner builds the merged revision. Production signing
is used when configured. Partial signing configuration or a failed signature
stops the build. Without signing configuration the release discloses the
unsigned files. A separate job checks the draft downloads, publishes the
EXE and SHA256SUMS, then checks the public downloads. No existing installer
is replaced. Follow the release and PR links on the run summary.

If a run fails, inspect the failed job and the version's PR. The next run
checks for existing work and can resume at the verified merge. A changed
branch, conflicting draft or unexpected release requires manual review.
If a draft already contains a different build, review it before retrying.
Never overwrite a published tag. Only the disposable Windows runner runs
the installer. Physical controls still need a hardware test.

## Maintaining a new release manually

Keep the fork's default `loupedeck` branch separate from upstream
`master`. Port the changes onto the new upstream tag, review input and
startup changes and update [release.json](release.json). Pin the new
commit and official ZIP and installer SHA-256 values. Record the official
GUI hash first for each version and keep the hashes of supported earlier
custom builds, including every published editor. Never carry an old
editor into a newer runtime.

Rebuild and run the checks above. Test on a copy of a photo with a
separately named `greycard-loupedeck-test.exe` and the matching DLLs.
That name selects private data next to the EXE and needs a separate
test profile. Check physical controls, profile switching and reconnects
before treating them as verified. Tag the matching source alongside
distributed binaries and keep the license and third-party notices intact.

The in-app update link still points to the original project. Each
upstream release needs a compatible fork build to retain dial control.
