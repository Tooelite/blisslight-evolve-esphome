# BK7231N app-only loader patch

`bk7231n-app-only.patch` applies to BekenEmulator commit `8b462686bb638d8a378c8f2f32b746cea8af7787` from <https://github.com/openshwprojects/BekenEmulator>.

Apply it from the pinned upstream root:

```bash
git apply --check /absolute/path/to/bk7231n-app-only.patch
git apply /absolute/path/to/bk7231n-app-only.patch
```

The patch adds the explicit `--app-only` BK7231N container path and its synthetic test suite. It contains no private firmware, readbacks, logs, credentials, device identifiers, or local workspace paths. Public synthetic fixtures are not embedded in the patch.

This patch is derivative of BekenEmulator and remains under GNU GPL v3. The upstream checkout supplies the license text.
