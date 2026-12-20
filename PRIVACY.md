# Privacy policy for greycard with Loupedeck+

This independent Windows fork adds local keyboard controls and a setup
program. It has no project account, advertising or usage analytics.
The fork's maintainer does not receive your photos, edits, controller
events or local settings from these features.

## What stays on your PC

- The editor processes photos on your computer. It saves edits in sidecar
  files and maintains local settings, presets, caches and a library.
  Any synchronization by a storage provider you use for those files
  follows that provider's settings.
- The Loupedeck profile translates dial and button actions into keyboard
  shortcuts. Setup checks for existing profiles and opens a local profile
  package in the installed Loupedeck application when needed.
- The installer includes the matching upstream runtime. It can change
  the per-user installation, Start menu entry, file associations and PATH.
  It can save executable backups, the profile package and an installation
  log under `%LOCALAPPDATA%\greycard-loupedeck`. Logs can contain local
  paths. See [setup and removal](packaging/loupedeck/README.md#recovery).

## Network activity

The [original update checker](crates/greycard-ui/src/update.rs) contacts
GitHub on launch at most once per day by default, or when you request a
check. You can turn automatic checks off in Settings. The request identifies
the app version and the server sees normal connection data such as the
source IP address. The check reads the latest upstream release.

When you choose to download optional resources such as AI models, the lens
database or a CPU runtime, the editor contacts the relevant distributor.
**Report a problem** can open a prefilled issue in your browser. Review
any diagnostic information and file paths before choosing to submit it.
Public issues and public comments can be read by anyone.

GitHub hosts the repository, builds and downloads. Model downloads may
use Hugging Face. The Loupedeck software is supplied separately by
Logitech. Windows may contact certificate services when verifying
signatures. The editor does not need a SignPath account. SignPath is
part of the intended release process for maintainers.

- [GitHub privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement)
- [Hugging Face privacy policy](https://huggingface.co/privacy)
- [Logitech product privacy policy](https://www.logitech.com/en-gb/legal/product-privacy-policy.html)
- [SignPath privacy policy](https://signpath.io/privacy-policy)

The [fork maintainer](https://github.com/johnnyboyc) is responsible for
this integration. Never post photos, account credentials or private logs
as part of a public support request.
