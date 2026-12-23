# Portable validation runtime

Each scripts/sdk.zip is an importable Python source archive. It includes upstream code, schemas, distribution metadata and license texts (see each .dist-info/licenses directory). The project MIT license covers original BrandX plugin and skill code. Dependencies retain their respective licenses.

| Component | Version | Source |
| --- | --- | --- |
| vikdon-brandx | 1.0.0 | https://pypi.org/project/vikdon-brandx/1.0.0/ |
| attrs | 26.1.0 | https://pypi.org/project/attrs/26.1.0/ |
| jsonschema | 4.26.0 | https://pypi.org/project/jsonschema/4.26.0/ |
| jsonschema-specifications | 2025.9.1 | https://pypi.org/project/jsonschema-specifications/2025.9.1/ |
| referencing | 0.37.0 | https://pypi.org/project/referencing/0.37.0/ |
| typing-extensions | 4.16.0 | https://pypi.org/project/typing-extensions/4.16.0/ |

The SDK and JSON Schema validators run unchanged. An original pure Python adapter (runtime/rpds.py in the repository) implements the persistent collection operations used here. It replaces the platform-specific rpds-py binary for these commands only. Do not install this adapter into a global Python environment or rely on it as a general rpds implementation. The runtime excludes upstream tests and optional format plugins. It includes no model, fonts or external media binaries.

Maintainers can install the exact versions above into an isolated build environment and run python tools/vendor.py from the repository. Review the rebuilt archive, update DIGEST in runtime/preflight.py after verifying provenance, run python tools/sync.py and rerun tests before packaging. The digest checks consistency with the distributed launcher. It does not authenticate the publisher.

## Plugin artwork

BRANDX mark © 2026 Viktor Donner, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The transparent PNG is a 512 × 512 rasterization of the [original mark](https://brandx.vikdon.com/assets/mark.svg) from the BRANDX Core Kit. Each skill includes an identical copy of the mark for standalone use. Trademark rights remain with their holder.
