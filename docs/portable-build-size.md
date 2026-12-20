# Portable build size policy

The Windows portable build treats package size as a release property, but never removes a runtime merely because its filename looks optional. `MyScreenDraw.spec` filters only payload covered by the build and frozen-application gates.

## Current Beta 2 candidate

The **6.5.0-beta.2** candidate is 53,711,636 bytes (about 51.22 MiB). Its executable SHA-256 is `2740bce32b1d56c7046fc4c08d55c9b285d441a7518dfda1bb1f1701cbc62bfd`. Repeated archive generation, payload checks, extraction and both frozen startup checks passed. It includes the required Qt multimedia runtime and the three supported Qt translation catalogs. The sealed release archive has its own manifest and checksum; see the [Beta 2 publication record](beta2-publication-2026-12-20.md).

## Historical 6.4.0 candidate

The November 28, 2026 **6.4.0 local candidate** is 43,949,945 bytes (about 41.91 MiB), with SHA-256 `e51ceb4225bb9f3add6359d10e0fd00e82b382389d86894118411160a3dc9964`. It passed repeated ZIP generation, payload checks, extraction checks, and original/extracted executable startup. The main package excludes optional OCR models and their separate runtime. See the [closeout evidence](release-closeout-6.4.0-2026-11-28.md).

That candidate remains historical validation output. The formal 6.4.0 ZIP is 43,950,014 bytes, with SHA-256 `25de87f3011d9530cb79323baa6c87de8efdb48f0090faf5c5e81e06dbd4b1ca`; it preserves all 187 accepted executable, dependency, and resource files. Only the release manifest and archive packaging differ. Both platforms were verified through public downloads; see the [publication record](release-publication-6.4.0-2026-11-28.md). The measurements below are historical October 31 benchmarks using different source trees; do not interpret the size difference as a compressor regression or a controlled comparison of 6.3.0 and 6.4.0.

## ZIP compressor benchmark

On 2026-10-31, each row pair below used the same `dist/MyScreenDraw` tree and excluded the top-level mutable `data` and `exports` directories. The first pair measures the already translation/plugin-pruned tree before API-set removal; the second pair measures a clean PyInstaller 6.21.0 rebuild after the complete policy was applied.

| Input tree | Compressor | ZIP bytes | Difference from `Compress-Archive` |
| --- | --- | ---: | ---: |
| Before API-set removal | PowerShell `Compress-Archive -CompressionLevel Optimal` | 44,192,504 | baseline |
| Before API-set removal | `portable_archive.py` | 42,733,637 | -1,458,867 (-3.30%, 1.39 MiB) |
| After API-set removal | PowerShell `Compress-Archive -CompressionLevel Optimal` | 43,740,416 | baseline |
| After API-set removal | `portable_archive.py` | 42,285,646 | -1,454,770 (-3.33%, 1.39 MiB) |

Removing 38 `api-ms-win-*` forwarders removed 790,248 unpacked bytes. The rebuilt package changed from 104,502,494 to 103,711,954 bytes including release metadata, and the fixed-compressor ZIP decreased by another 447,991 bytes.

`portable_archive.py` fails closed unless the compressor is Python 3.11 with compile-time and runtime zlib 1.3.1, fixes deflate level 9, sorts members, and normalizes timestamps and file modes. Two independently generated archives had the identical SHA-256 `3540fc9ce70c2a672fd26dae9b043759eb7713b9b30686461eb3e70c46990777`. The candidate passed `release_artifact.py validate`, Windows `Expand-Archive`, `release_artifact.py check-extracted`, and the extracted `MyScreenDraw.exe --smoke-ui` run with exit code 0.

## PyInstaller payload policy

- Analysis runs with `PATH` restricted to Windows `System32`; the inherited developer PATH is restored afterward.
- Remaining collected binary sources must be inside the active Python installation or Windows directory. `_ssl.pyd`, `libcrypto-3.dll`, and `libssl-3.dll` are additionally required to come from the active base Python `DLLs` directory, preventing a same-named Qt/tool copy from satisfying the broad trust-root check.
- Windows `api-ms-win-*` and `ext-ms-win-*` API-set forwarders are excluded and forbidden by the final package/ZIP gate; supported Windows versions provide them.
- Qt translations are limited to `qtbase_zh_CN`, `qtbase_zh_TW`, and `en`, matching the three supported application languages. Traditional Chinese also requires the zhconv dictionary and both upstream licenses.
- The unused Qt OpenSSL TLS plugin and its `-x64` OpenSSL DLL names are excluded. QtNetwork and the Windows Schannel/certificate backends remain.
- The unused `qminimal` platform plugin is excluded only because both `qwindows` and `qoffscreen` are explicit release requirements and the frozen offscreen smoke is mandatory.
- `_cffi_backend` remains. The installed PyInstaller cryptography hook requests it, and the frozen acceptance path does not prove that every cryptography fallback can run without it. The Ed25519 cryptography Rust binding and Python OpenSSL runtime are explicit release requirements.
