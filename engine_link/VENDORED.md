# This copy of `engine_link`, and where it came from

The package in this directory is not Sardoon's code. It is `engine_link`, the app
side of the shared engine contract, copied byte for byte from the engines
repository so the app can import it in a frozen build.

- Source: https://github.com/aasememam7800/subflow-engines
- Path: `engine-link/engine_link/`
- Commit: `cae3b943fa13a5859908a4e286c39940b01551a2` (the head of PR #13,
  `feat/language-declaration-2026-12-31`, read on 1 January 2027)
- Upstream declares no licence in its tree: `engine-link/` carries no LICENSE
  file, unlike the three engines beside it. **The notice in this directory is
  the owner's, given on 1 January 2027, and it is the same notice the three
  engines carry** - the same copyright line, the same proprietary paragraph and
  the same warranty paragraph as `formats-engine/LICENSE`, `ocr-engine/LICENSE`
  and `tts-engine/LICENSE` in the engines repository. It was not inherited from
  upstream, because upstream states none, so the next reader should not take it
  as something the source declared. The notice is reproduced whole, unmodified:
  the file its third-party paragraph names, `THIRD_PARTY.md`, is the engines
  repository's own, and this copy imports only the Python standard library, so
  it has no third-party components of its own to list. The shipping inventory at
  the root of this tree carries the entry.

Do not edit these files: a change belongs upstream, and a local edit makes this
copy something other than the layer the engines were measured against. The
digests below are what was copied.

```
fbf9fb929ef4caba6876b253d1902b258dbad3f134e733f04b33401e2ef35b93  engine_link/__init__.py
bc9a65cfacbcc90cb3d06c731c2691206cae89c8645bbd8a25a4bf8c73851ca5  engine_link/binding.py
2703fbfbdae5c924ce244ee28f0c3762a9de9e60c9b5e7a6b6eb2fb24df84661  engine_link/brand.py
a214b577f11d9b082f2a33cb23ff22890e3cf840aa10f0f9cdc10766ea892b34  engine_link/choices.py
5f4f2e6921ff8dbc406d111022b93ef50d65081130fd4d6d18443ac514e62a27  engine_link/contract.py
c0babb8b9b1f3b3580d5d06d611b6c9c2e9c2d5978705cb1c6ceeb35ccec16f9  engine_link/errors.py
22d20ea66ffba45662303be5facb6d5724eb03a7111e2831adb89d1185e02db4  engine_link/jobs.py
15d7c997557547e99dd76983c30d667380cfe99b768936782bb57a5ed0e9d0e0  engine_link/link.py
0822574239fa949dc6b8be42c8df0d4f5d0f3247ca7320774162da2844345670  engine_link/loader.py
aeef82ad00df90175b21873b23a99bc35005072b6b21aed59536feb21f0cd1e3  engine_link/model.py
6653e67ec555f4219e0b066c8468a717e704750f30637f55a67c239cdc502b91  engine_link/router.py
09fef3747613fbf7733fe80aa90f3e69762e3c598f58b1c37c9de173dbcd8d86  engine_link/run.py
bbd2bfb5521e11f7f8560e83270c703c5860d02c1d2c48a773025112606c1332  engine_link/state.py
cf570a9bb643c129124db4f7768f698a82da7d03ed074a6a75334a01e99a2972  engine_link/worker.py
```
