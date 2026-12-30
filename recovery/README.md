# Recovery port sources

`helper/` contains the current ishtar recovery installer helper and its locked Rust dependencies. `bootctl/` preserves the earlier boot-control helper. Historical helper sources are retained under `../references/recovery-helper/`; the current Skyward installer preserves the existing boot-selection behavior.

`skyward.patch` contains every local tracked Skyward change plus the added GSI property parser. `skyward.json` pins the upstream repository, commit and patch checksum. This includes the Xiaomi boot-header compatibility, bounded legacy LZ4 decoding, recovery installation checks and GSI Gatekeeper UID interoperability. Original credential verification and secure-world throttling remain in force.

Prepare a fresh checkout with `python3 recovery/prepare.py`. It refuses an existing destination. The default destination is `recovery/upstream/`, which is ignored by Git. To use another checkout location, pass `--output NEW_DIRECTORY`.

Run host helper checks with `cargo test --locked --manifest-path recovery/helper/Cargo.toml`. Building Android binaries requires the same Android Rust targets and native dependencies used by upstream Skyward. The optional bootctl source expects the prepared checkout at `recovery/upstream/`. Recovery image files and build output remain outside this repository.
