# Release notes

One bullet per change a person using the program can see. Each bullet is written in the user's terms, in English, and the branch that makes the change adds its own bullet in its own commit. The notes accumulate as the work lands, so nothing has to be reconstructed from a pile of merge commits when the release is cut.

The section is `Unreleased` on purpose: it carries no version number, because the version is decided when the release is cut and a heading named for a number that then changes is a heading nobody trusts.

## Unreleased

- A language pair whose offline models are not installed used to finish as done, with no translation and a note in the log. It now stops and says why, and the files behind it stay waiting until that is fixed.
- **If you installed 4.0.0, download the new version by hand.** The in-app update check in 4.0.0 reads the repository address before the file name, so once the repository was renamed it will not offer a newer release. Nothing inside 4.0.0 can change that, so no update reaches it through the app.
