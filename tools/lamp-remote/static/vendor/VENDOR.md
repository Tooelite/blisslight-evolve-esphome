# Vendored frontend libraries

The files in this directory are NOT committed to git. They are downloaded
once at setup time by `../fetch-vendor.sh` (called automatically by
`../start.sh`), pinned and sha256-verified via `../vendor.lock`. After that
the app runs fully offline.

| File | Library | Version | License | Project |
| --- | --- | --- | --- | --- |
| `bulma.min.css` | Bulma | 1.0.4 | MIT | https://bulma.io/ |
| `alpine.cdn.min.js` | Alpine.js | 3.17.6 | MIT | https://alpinejs.dev/ |

Sources: cdn.jsdelivr.net (see `vendor.lock` for the exact URLs and hashes).
