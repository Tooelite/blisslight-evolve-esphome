# Original Evolve firmware archive

This [archive](evolve-reference-firmware-bk7231n-v1.0.tar.gz) contains a **2 MiB raw flash dump** from another BlissLights Evolve with a BK7231N/CBU module.

| Property | Value |
| --- | --- |
| File | `evolve-reference-firmware-bk7231n-v1.0.tar.gz` |
| Original BIN | `readResult_BK7231N_QIO_bliss_2023-14-6--12-56-58.bin` |
| Raw size | 2,097,152 bytes (`0x200000`) |

Verify the extracted `recovery-image.bin` with [`SHA256SUMS`](SHA256SUMS). The checksum covers the raw payload, not the gzip container, so recompressing the archive does not change the expected value. It is not a signature.

Compatibility and successful restoration of this reference dump are not guaranteed for other devices or hardware revisions.

Thanks to **[Dawk323](https://www.elektroda.com/rtvforum/topic3984240.html)** for sharing the dump.

**Caution:** A complete raw restore overwrites the bootloader and all storage, including device-specific settings.

See [the recovery procedure](../../docs/evolve/recovery.md).
