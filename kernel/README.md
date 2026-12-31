# Kernel forwarding and idle changes

The baseline is the kernel already running on the test ishtar:
`5.15.194-android13-8-00019-gf4321180a397-ab15212794`, from public Android
common commit `f4321180a3973d19b626b3eef51871199e4e1fac`. The embedded
configuration in the Global/CN boot payload matches the running phone's
configuration. `inputs.json` pins the source archive, compiler, configuration,
original public module certificate and ABI data. No private upstream key is
needed or included.

`ishtar_tether.c` implements one hop of compensation for selected forwarding
links. The existing IPv4 and IPv6 forwarding functions retain their original
expired-packet checks and skip their single decrement only for the selected
downstream/upstream pair. Android's ingress BPF forwarding program already
decrements before `bpf_redirect`; the kernel transmit redirect path restores
that one hop, including IPv4 header and IPv6 CHECKSUM_COMPLETE accounting.
Phone-originated traffic, return traffic and unrelated interfaces retain their
native behavior. The inactive path uses a static key and starts disabled.

The runtime selector remains inside the single `IshtarPort.java` bundle. It
uses real TetheringManager callbacks for Wi-Fi hotspot, USB RNDIS and USB NCM,
plus the selected upstream's actual link and stacked interfaces. The kernel
accepts atomic updates through
`/proc/sys/net/ipv4/conf/lo/ishtar_tether_ttl` using the existing INetd API.
Android rejects `all` and `default` as interface names. The permanent `lo`
interface hosts the control file only; callback data selects forwarding links.
Readback is checked. Stop, upstream loss or a failed update clears the policy.
Kernel device-down/removal notification also invalidates old interface indices.
The hardware IPA offload setting is disabled only when this kernel interface
exists; Android's BPF acceleration, forwarding statistics and quota checks stay
in their original path. No entitlement or carrier provisioning checks change.

For idle power, the build enables the existing
`CONFIG_WQ_POWER_EFFICIENT_DEFAULT` option. It affects queues explicitly marked
`WQ_POWER_EFFICIENT`. CPU/GPU frequencies, charging rates, thermal protection,
wake locks, alarms, modem behavior and the existing RCU settings are preserved.
The connected phone was charging and dozing during inspection, with no held
Android wake-lock/display suspend blockers. That observation cannot measure an
unplugged idle improvement. Compare drain and notification/call behavior after
flashing, at the same signal strength, AOD setting and installed-app state.

For the GitHub build, use the owner's `android_gki_kernel_5.15_common` repository
on `ishtar-5.15.194`. The branch builds with four jobs and ThinLTO. Its kernel
release includes the actual Git revision. After a successful run, import the
published build into a new output directory from the project root:

```sh
python3 -B ishtar-port/kernel_ci.py RUN_ID KERNEL_REPOSITORY NEW_KERNEL_OUTPUT
```

The importer requires the exact revision and tree in `inputs.json`, verifies
the GitHub release assets and every extracted file, and checks the embedded
configuration, BTF, module certificate and ABI. The QEMU boot must match
the selected CPU and kernel revision, enable power-efficient workqueues,
and pass all 28 packet cases and 24 LZ4 round trips. Pass this verified
directory as `--kernel-build` to the release command below. The GitHub tarball
is not a recovery ZIP.

Alternatively, build with Linux Docker, using the two archives identified by `inputs.json`.
The build checks every archived file path, type, permission and content against
the pinned SHA-256 content manifests. These pins were recovered from the
original verified archives and checked against both complete upstream Git trees.
Tar ordering, timestamps and compression metadata do not affect that check.
The original raw archive digests remain recorded for provenance.

The full LTO and debug/BTF link needs substantial memory. Use at least a
12 GiB VM memory ceiling with additional swap, or a 16 GiB or larger Linux
builder. The original 8 GiB VM exhausted memory at the final link. Keep the
compiler and full LTO/CFI settings intact when increasing build resources.
The build container is capped at four CPUs, with four parallel make jobs and
four linker threads, matching the available GitHub CI runner CPUs.

```sh
sh ishtar-port/kernel_build.sh COMMON_TAR_GZ CLANG_TAR_GZ NEW_KERNEL_OUTPUT
sh ishtar-port/build.sh --release --label V23 --serial DEVICE_SERIAL \
    --kernel-build NEW_KERNEL_OUTPUT --work NEW_RELEASE_OUTPUT
```

The source archive comes from `kernel/common` at the pinned commit. The clang
archive is the `clang-r450784e` directory of the pinned
`platform/prebuilts/clang/host/linux-x86` commit. The build retains the original
module certificate, CFI, module versioning and signature protection. The
verifier checks every one of the baseline's 8,575 kernel ABI symbol CRCs; the
ten external zsmalloc exports continue to come from the unchanged module.
Publication requires this receipt and the source-bound framework phone probes.
The ZIP carries a replacement boot payload and its updated root AVB descriptor,
with the original flags, rollback levels, boot header, inactive legacy
trailer and unrelated descriptors retained. Its root metadata is signed with
the existing local development key already used for the system images. The
pinned base root has a modified, invalid OEM signature and OEM chain keys;
the new receipt records both root public-key hashes and verifies the new
signature. The original disabled-verification flags and legacy chain entries
remain unchanged. This remains an unlocked-device development package.
Existing archives are preserved.

Host policy and ART contract tests cannot establish that the new kernel boots,
that a physical tethered packet has the expected TTL/hop limit, or that battery
drain improves. The receipts retain explicit false values for those checks
until they are performed on the flashed build.
