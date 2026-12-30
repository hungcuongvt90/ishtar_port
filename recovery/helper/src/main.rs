use anyhow::{Context, Result, bail, ensure};
use sha2::{Digest, Sha256};
use std::fs::{File, OpenOptions};
use std::io::{Read, Seek, SeekFrom, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::FileTypeExt;
use std::path::{Path, PathBuf};
use std::process::Command;

#[path = "core.rs"]
mod core;
#[path = "dm.rs"]
mod dm;
mod handoff;
#[path = "lp.rs"]
mod lp;

const SUPER: &str = "/dev/block/by-name/super";
const SNAP: &str = "/metadata/ota/state";
const BY_NAME: &str = "/dev/block/by-name";
use core::{Image, Spec};

struct Sys {
    zip: File,
    zip_len: u64,
}

impl Sys {
    fn new(zip_path: &Path) -> Result<Self> {
        let zip = File::open(zip_path).with_context(|| format!("open {}", zip_path.display()))?;
        let zip_len = zip.metadata()?.len();
        Ok(Self { zip, zip_len })
    }
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn bootconfig_value(text: &str, key: &str) -> Option<String> {
    text.lines().find_map(|line| {
        let (name, value) = line.split_once('=')?;
        (name.trim() == key).then(|| {
            value
                .trim()
                .trim_end_matches(',')
                .trim_matches('"')
                .to_string()
        })
    })
}

fn boot(key: &str) -> Result<Option<String>> {
    let text = std::fs::read_to_string("/proc/bootconfig").context("read recovery bootconfig")?;
    Ok(bootconfig_value(&text, key))
}

fn property(name: &str) -> Option<String> {
    let output = Command::new("getprop").arg(name).output().ok()?;
    if !output.status.success() {
        return None;
    }
    let value = String::from_utf8(output.stdout).ok()?.trim().to_owned();
    (!value.is_empty()).then_some(value)
}

fn identity() -> Result<u32> {
    ensure!(
        boot("androidboot.hardware.sku")?.as_deref() == Some("ishtar"),
        "wrong device"
    );
    let device_state = boot("androidboot.vbmeta.device_state")?;
    let verified_state = boot("androidboot.verifiedbootstate")?;
    let unlocked = device_state
        .or_else(|| property("ro.boot.vbmeta.device_state"))
        .or(verified_state)
        .or_else(|| property("ro.boot.verifiedbootstate"));
    ensure!(
        matches!(unlocked.as_deref(), Some("unlocked") | Some("orange")),
        "bootloader locked"
    );
    match boot("androidboot.slot_suffix")?.as_deref() {
        Some("_a") => Ok(0),
        Some("_b") => Ok(1),
        other => bail!("invalid boot slot {other:?}"),
    }
}

#[cfg(test)]
mod tests {
    use super::{bootconfig_value, needs_full_physical_image, target_layout};
    use crate::core::Image;
    use crate::lp;
    use std::io::Read;
    use std::path::Path;

    #[test]
    fn bootconfig_values_allow_spaces_around_assignment() {
        let text = "androidboot.hardware.sku = \"ishtar\"\nandroidboot.slot_suffix = \"_b\"\n";
        assert_eq!(
            bootconfig_value(text, "androidboot.hardware.sku").as_deref(),
            Some("ishtar")
        );
        assert_eq!(
            bootconfig_value(text, "androidboot.slot_suffix").as_deref(),
            Some("_b")
        );
    }

    #[test]
    fn bootconfig_values_allow_unquoted_and_trailing_comma_forms() {
        let text =
            "androidboot.hardware.sku=ishtar\nandroidboot.vbmeta.device_state = \"unlocked\",\n";
        assert_eq!(
            bootconfig_value(text, "androidboot.hardware.sku").as_deref(),
            Some("ishtar")
        );
        assert_eq!(
            bootconfig_value(text, "androidboot.vbmeta.device_state").as_deref(),
            Some("unlocked")
        );
        assert_eq!(bootconfig_value(text, "androidboot.slot_suffix"), None);
    }

    #[test]
    fn avb_footer_partitions_require_full_physical_images() {
        assert!(needs_full_physical_image("boot_a"));
        assert!(needs_full_physical_image("dtbo_b"));
        assert!(needs_full_physical_image("recovery_a"));
        assert!(!needs_full_physical_image("vbmeta_a"));
        assert!(!needs_full_physical_image("vbmeta_system_b"));
    }

    #[test]
    fn opposite_slot_layout_copies_only_allocated_slot_a_extents() {
        let super_image = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../.ishtar-work/pre-global-v4-41da8b44/super.img");
        if !super_image.exists() {
            return;
        }
        let source = lp::read(&super_image, 0).unwrap();
        let sizes = [
            ("system_b", 5_366_452_224),
            ("system_ext_b", 1_091_186_688),
            ("product_b", 166_563_840),
            ("vendor_b", 759_713_792),
            ("odm_b", 2_065_063_936),
            ("vendor_dlkm_b", 41_545_728),
            ("system_dlkm_b", 348_160),
        ];
        let spec = crate::core::Spec {
            title: "test".into(),
            logical: sizes
                .into_iter()
                .map(|(name, bytes)| Image {
                    name: name.into(),
                    offset: 0,
                    bytes,
                    hash: String::new(),
                })
                .collect(),
            physical: Vec::new(),
            helper_offset: 0,
            helper_bytes: 1,
            helper_hash: String::new(),
        };
        let target = target_layout(&super_image, &spec, 9 << 30, 1).unwrap();
        for (source_name, target_name) in [
            ("system_a", "system_b"),
            ("system_ext_a", "system_ext_b"),
            ("product_a", "product_b"),
            ("vendor_a", "vendor_b"),
            ("odm_a", "odm_b"),
            ("vendor_dlkm_a", "vendor_dlkm_b"),
            ("system_dlkm_a", "system_dlkm_b"),
        ] {
            assert_eq!(
                source.partition(source_name).unwrap().extents,
                target.partition(target_name).unwrap().extents
            );
        }
        for name in [
            "system_a",
            "system_ext_a",
            "product_a",
            "vendor_a",
            "odm_a",
            "vendor_dlkm_a",
            "system_dlkm_a",
        ] {
            assert!(target.partition(name).unwrap().extents.is_empty());
        }
    }

    #[test]
    fn opposite_slot_metadata_round_trips_through_liblp_writer() {
        let super_image = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../.ishtar-work/pre-global-v4-41da8b44/super.img");
        if !super_image.exists() {
            return;
        }
        let source = lp::read(&super_image, 0).unwrap();
        let sizes = [
            ("system_b", 5_366_452_224),
            ("system_ext_b", 1_091_186_688),
            ("product_b", 166_563_840),
            ("vendor_b", 759_713_792),
            ("odm_b", 2_065_063_936),
            ("vendor_dlkm_b", 41_545_728),
            ("system_dlkm_b", 348_160),
        ];
        let spec = crate::core::Spec {
            title: "test".into(),
            logical: sizes
                .into_iter()
                .map(|(name, bytes)| Image {
                    name: name.into(),
                    offset: 0,
                    bytes,
                    hash: String::new(),
                })
                .collect(),
            physical: Vec::new(),
            helper_offset: 0,
            helper_bytes: 1,
            helper_hash: String::new(),
        };
        let target = target_layout(&super_image, &spec, 9 << 30, 1).unwrap();
        let path = std::env::temp_dir().join(format!("ishtar-lp-{}", std::process::id()));
        let mut dst = std::fs::OpenOptions::new()
            .create(true)
            .truncate(true)
            .read(true)
            .write(true)
            .open(&path)
            .unwrap();
        dst.set_len(9 << 30).unwrap();
        let mut src = std::fs::File::open(&super_image).unwrap();
        std::io::copy(&mut src.take(1 << 20), &mut dst).unwrap();
        lp::write(&path, &target, &[1]).unwrap();
        let readback = lp::read(&path, 1).unwrap();
        assert_eq!(readback, target);
        std::fs::remove_file(path).unwrap();
    }
}

fn parse_spec(path: &Path, slot: u32) -> Result<Spec> {
    let text = std::fs::read_to_string(path).context("read manifest")?;
    core::parse_spec(&text, slot)
}

fn mapping_size(path: &Path) -> Result<u64> {
    let f = File::open(path)?;
    let mut size = 0u64;
    let rc = unsafe { libc::ioctl(f.as_raw_fd(), 0x8008_1272u32 as _, &mut size as *mut u64) };
    ensure!(rc == 0, "cannot size {}", path.display());
    Ok(size)
}

fn mapping_ro(path: &Path) -> Result<bool> {
    let f = File::open(path)?;
    let mut mark = 0i32;
    let rc = unsafe { libc::ioctl(f.as_raw_fd(), 0x125eu32 as _, &mut mark as *mut i32) };
    ensure!(rc == 0, "cannot query read-only state {}", path.display());
    Ok(mark != 0)
}

fn devnum(path: &Path) -> Result<(u32, u32)> {
    let meta = std::fs::metadata(path)?;
    use std::os::unix::fs::MetadataExt;
    let dev = meta.rdev();
    Ok(((dev >> 8) as u32 & 0xfff, dev as u32 & 0xff))
}

fn ensure_unmounted(path: &Path) -> Result<()> {
    let (major, minor) = devnum(path)?;
    let device = format!("{major}:{minor}");
    let mountinfo = std::fs::read_to_string("/proc/self/mountinfo").context("read mount table")?;
    for line in mountinfo.lines() {
        let fields = line
            .split_once(" - ")
            .context("malformed mountinfo line")?
            .0
            .split_whitespace()
            .collect::<Vec<_>>();
        if fields.get(2).is_some_and(|mounted| *mounted == device) {
            bail!("refusing to write mounted target {}", path.display());
        }
    }
    Ok(())
}

const CAPACITY: u64 = 9 << 30;
// These AVB-footer partitions must carry the footer at the physical end of
// the block device. The vbmeta partitions are header-only and may be padded.
const FULL_PHYSICAL: [&str; 5] = ["boot", "init_boot", "vendor_boot", "dtbo", "recovery"];

fn needs_full_physical_image(name: &str) -> bool {
    name.strip_suffix("_a")
        .or_else(|| name.strip_suffix("_b"))
        .is_some_and(|base| FULL_PHYSICAL.contains(&base))
}

fn checked_layout(path: &Path, spec: &Spec, capacity: u64, slot: u32) -> Result<lp::Metadata> {
    let md = lp::read(path, slot)?;
    core::check_layout(&md, &spec.logical, capacity)?;
    for slot in 0..md.geometry.metadata_slot_count {
        let other = lp::read(path, slot)?;
        ensure!(
            other.damaged.is_empty() && other.geometry == md.geometry,
            "damaged LP slot {slot}"
        );
    }
    Ok(md)
}

fn slot_suffix(slot: u32) -> &'static str {
    if slot == 0 { "_a" } else { "_b" }
}

#[cfg(test)]
fn swap_suffix(name: &str) -> String {
    if name.ends_with("_a") {
        format!("{}{}_b", &name[..name.len() - 2], "")
    } else if name.ends_with("_b") {
        format!("{}{}_a", &name[..name.len() - 2], "")
    } else {
        name.to_owned()
    }
}

#[cfg(test)]
fn swapped_layout(source: &lp::Metadata) -> Result<lp::Metadata> {
    let mut md = source.clone();
    for group in &mut md.groups {
        group.name = swap_suffix(&group.name);
    }
    for partition in &mut md.partitions {
        partition.name = swap_suffix(&partition.name);
    }
    let mut names = std::collections::BTreeSet::new();
    for partition in &md.partitions {
        ensure!(
            names.insert(partition.name.as_str()),
            "duplicate swapped partition {}",
            partition.name
        );
    }
    Ok(md)
}

#[cfg(test)]
fn source_logical(spec: &Spec) -> Vec<Image> {
    spec.logical
        .iter()
        .map(|image| Image {
            name: swap_suffix(&image.name),
            offset: image.offset,
            bytes: image.bytes,
            hash: image.hash.clone(),
        })
        .collect()
}

/// Test fixture for the historical shared layout. V14 never rewrites metadata.
#[cfg(test)]
fn target_layout(
    path: &Path,
    spec: &Spec,
    capacity: u64,
    target_slot: u32,
) -> Result<lp::Metadata> {
    if target_slot == 0 {
        return checked_layout(path, spec, capacity, 0);
    }
    let source = lp::read(path, 0)?;
    core::check_layout(&source, &source_logical(spec), capacity).context("slot A source layout")?;
    let expected = swapped_layout(&source)?;
    core::check_layout(&expected, &spec.logical, capacity).context("opposite-slot layout")?;
    Ok(expected)
}

// Both slots can point at the same physical extents. Require a detached
// Skyward handoff for either direction before preparing writes.
fn check_holders(md: &lp::Metadata, current_slot: u32) -> Result<()> {
    let super_dev = std::fs::canonicalize(SUPER)?;
    let sys = Path::new("/sys/class/block").join(super_dev.file_name().context("super name")?);
    let active_suffix = slot_suffix(current_slot);
    let target_suffix = slot_suffix(1 - current_slot);
    let mut active_holders = Vec::new();
    for entry in std::fs::read_dir(sys.join("holders"))? {
        let holder = entry?.file_name();
        let path = Path::new("/sys/class/block").join(&holder);
        let name = std::fs::read_to_string(path.join("dm/name")).context("unknown super holder")?;
        let name = name.trim();
        let node = Path::new("/dev/block").join(holder);
        if name.ends_with(active_suffix) {
            ensure!(
                md.partition(name).is_some_and(|p| p.extents.len() == 1),
                "unknown super holder {name}"
            );
            check_logical(md, name, &node)?;
            active_holders.push((name.to_owned(), node));
        } else if name.ends_with(target_suffix) {
            bail!("target slot {} mappings are still active", target_suffix);
        } else {
            bail!("unknown super holder {name}");
        }
    }
    handoff::validate(md, &active_holders, current_slot)
}

fn check_logical(md: &lp::Metadata, name: &str, path: &Path) -> Result<()> {
    let p = md.partition(name).context("missing logical partition")?;
    let (n, device, start) = core::linear(p.extents[0])?;
    ensure!(
        device == 0 && dm::status(name)? == Some(devnum(path)?),
        "{name} node mismatch"
    );
    ensure_unmounted(path)?;
    ensure!(
        mapping_size(path)? == n * 512,
        "{name} mapping size mismatch"
    );
    ensure!(!mapping_ro(path)?, "{name} live mapping is read-only");
    core::check_table(&dm::table(name)?, devnum(Path::new(SUPER))?, start, n)
        .with_context(|| format!("check {name}"))
}

#[derive(Default)]
struct Created(Vec<String>);
impl Drop for Created {
    fn drop(&mut self) {
        for name in self.0.iter().rev() {
            if let Err(e) = dm::remove(name) {
                eprintln!("Could not release {name}: {e:#}")
            }
        }
    }
}

fn run_dynamic(sys: &mut Sys, spec: &Spec, current_slot: u32, write: bool) -> Result<()> {
    let target_slot = 1 - current_slot;
    let super_path = Path::new(SUPER);
    ensure_unmounted(super_path)?;
    let cap = mapping_size(super_path)?;
    let current_md = lp::read(super_path, current_slot)?;
    ensure!(
        current_md.damaged.is_empty(),
        "current-slot LP metadata is damaged"
    );
    ensure!(!mapping_ro(super_path)?, "super device is read-only");
    check_holders(&current_md, current_slot)?;

    // V14 is a fixed-layout update. Never repair or rewrite LP metadata.
    let target_md = lp::read(super_path, target_slot)?;
    core::check_layout(&target_md, &spec.logical, cap)?;
    let super_dev = devnum(super_path)?;
    let mut created = Created::default();
    let mut paths = Vec::new();
    for w in &spec.logical {
        let path = if let Some((_, minor)) = dm::status(&w.name)? {
            PathBuf::from(format!("/dev/block/dm-{minor}"))
        } else {
            let p = target_md.partition(&w.name).context("missing target")?;
            let (sectors, _, offset) = core::linear(p.extents[0])?;
            let node = dm::create(
                &w.name,
                &[dm::Target::Linear {
                    sectors,
                    device: super_dev,
                    offset,
                }],
                false,
            )?;
            created.0.push(w.name.clone());
            node
        };
        check_logical(&target_md, &w.name, &path)?;
        paths.push((w, path));
    }
    for w in &spec.physical {
        let path = Path::new(BY_NAME).join(&w.name);
        ensure_unmounted(&path)?;
        let capacity = mapping_size(&path)?;
        ensure!(capacity >= w.bytes, "target too small {}", w.name);
        if needs_full_physical_image(&w.name) {
            ensure!(
                capacity == w.bytes,
                "AVB-footer image size does not exactly match {}",
                w.name
            );
        }
        ensure!(!mapping_ro(&path)?, "{} is read-only", w.name);
        paths.push((w, path));
    }
    let mut devices = std::collections::BTreeSet::from([super_dev]);
    let mut handles = Vec::new();
    for (_, path) in &paths {
        ensure!(
            devices.insert(devnum(path)?),
            "duplicate target {}",
            path.display()
        );
        if write {
            handles.push(block_target(path)?);
        }
    }
    if write {
        let mut budget = ram_budget()?;
        let mut prepared = Vec::new();
        for ((w, path), dst) in paths.iter().zip(&mut handles) {
            let chunks = if hash_file(path, w.bytes)? == w.hash {
                Vec::new()
            } else {
                println!("Staging {} before writing", w.name);
                stage_image(sys, w, dst, &mut budget)
                    .with_context(|| format!("stage {}", w.name))?
            };
            prepared.push(chunks);
        }
        snapshot_none()?;
        ensure!(
            lp::read(super_path, current_slot)? == current_md,
            "current-slot LP layout changed"
        );
        ensure!(
            lp::read(super_path, target_slot)? == target_md,
            "target layout changed"
        );
        for (((w, path), dst), chunks) in paths.iter().zip(&mut handles).zip(prepared) {
            ensure_unmounted(path)?;
            if target_md.partition(&w.name).is_some() {
                check_logical(&target_md, &w.name, path)?;
            }
            if chunks.is_empty() {
                println!("Already matches {}", w.name);
            } else {
                println!("Writing {} changed blocks for {}", chunks.len(), w.name);
                apply_chunks(dst, &chunks).with_context(|| format!("write {}", w.name))?;
            }
            ensure!(
                hash_file(path, w.bytes)? == w.hash,
                "readback mismatch {}",
                w.name
            );
        }
    } else {
        for (w, path) in &paths {
            ensure!(
                hash_file(path, w.bytes)? == w.hash,
                "readback mismatch {}",
                w.name
            );
        }
    }
    ensure!(
        core::check_layout(&lp::read(super_path, target_slot)?, &spec.logical, cap).is_ok(),
        "target-slot layout changed"
    );
    Ok(())
}

fn hash_file(path: &Path, bytes: u64) -> Result<String> {
    let mut device = File::open(path).with_context(|| format!("read back {}", path.display()))?;
    let mut hash = Sha256::new();
    let mut buf = vec![0u8; 4 << 20];
    let mut left = bytes;
    while left != 0 {
        let n = left.min(buf.len() as u64) as usize;
        device.read_exact(&mut buf[..n])?;
        hash.update(&buf[..n]);
        left -= n as u64;
    }
    Ok(hex(&hash.finalize()))
}

fn extract(src: &Path, out_dir: &Path, names: &[&str]) -> Result<()> {
    std::fs::create_dir_all(out_dir)?;
    let md = lp::read(src, 0)?;
    ensure!(md.damaged.is_empty(), "damaged LP image");
    let mut source = File::open(src)?;
    for name in names {
        let partition = md.partition(name).context("missing partition")?;
        ensure!(
            partition.extents.len() == 1,
            "{name} is not one linear extent"
        );
        let (sectors, device, sector) = core::linear(partition.extents[0])?;
        ensure!(device == 0, "{name} is not on the super device");
        let bytes = sectors.checked_mul(512).context("size overflow")?;
        let mut image = vec![0u8; 4 << 20];
        let mut left = bytes;
        let mut hash = Sha256::new();
        let mut dst = OpenOptions::new()
            .create(true)
            .truncate(true)
            .write(true)
            .open(out_dir.join(format!("{name}.img")))?;
        source.seek(SeekFrom::Start(sector * 512))?;
        while left > 0 {
            let n = left.min(image.len() as u64) as usize;
            source.read_exact(&mut image[..n])?;
            hash.update(&image[..n]);
            dst.write_all(&image[..n])?;
            left -= n as u64;
        }
        dst.sync_all()?;
        println!(
            "{name}={},{},{}",
            sector * 512,
            bytes,
            hex(&hash.finalize())
        );
    }
    let _ = names;
    Ok(())
}

fn main() -> Result<()> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let mode = args
        .iter()
        .position(|x| x == "--mode")
        .and_then(|i| args.get(i + 1))
        .context("missing --mode")?;
    if mode == "extract" {
        let source = args
            .iter()
            .position(|x| x == "--source")
            .and_then(|i| args.get(i + 1))
            .context("missing --source")?;
        let out = args
            .iter()
            .position(|x| x == "--out")
            .and_then(|i| args.get(i + 1))
            .context("missing --out")?;
        let names = [
            "system_a",
            "system_ext_a",
            "product_a",
            "vendor_a",
            "odm_a",
            "vendor_dlkm_a",
            "system_dlkm_a",
        ];
        return extract(Path::new(source), Path::new(out), &names);
    }
    let option = |key: &str| {
        args.iter()
            .position(|a| a == key)
            .and_then(|i| args.get(i + 1))
            .with_context(|| format!("missing {key}"))
    };
    ensure!(
        matches!(
            mode.as_str(),
            "write" | "verify" | "check-layout" | "preflight"
        ),
        "invalid mode {mode}"
    );
    if mode == "check-layout" {
        let slot = if args.iter().any(|a| a == "--target") {
            option("--target")?.parse::<u32>()?
        } else {
            0
        };
        let spec = parse_spec(Path::new(option("--manifest")?), slot)?;
        let path = Path::new(option("--source")?);
        ensure!(path.is_file(), "use a saved super header");
        checked_layout(path, &spec, CAPACITY, slot)?;
        println!(
            "{}: all seven slot {} image lengths match the saved layout",
            spec.title,
            if slot == 0 { "A" } else { "B" }
        );
        return Ok(());
    }
    let current_slot = identity()?;
    let target_slot = 1 - current_slot;
    if args.iter().any(|arg| arg == "--target") {
        ensure!(
            option("--target")?.parse::<u32>()? == target_slot,
            "target disagrees with bootconfig"
        );
    }
    let spec = parse_spec(Path::new(option("--manifest")?), target_slot)?;
    snapshot_none()?;
    if mode == "preflight" {
        let dev = Path::new(SUPER);
        ensure_unmounted(dev)?;
        let current_md = lp::read(dev, current_slot)?;
        ensure!(!mapping_ro(dev)?, "super device read-only");
        check_holders(&current_md, current_slot)?;
        let target_slot = 1 - current_slot;
        let target_md = lp::read(dev, target_slot)?;
        core::check_layout(&target_md, &spec.logical, mapping_size(dev)?)?;
        for w in &spec.physical {
            let path = Path::new(BY_NAME).join(&w.name);
            ensure_unmounted(&path)?;
            let capacity = mapping_size(&path)?;
            ensure!(
                capacity >= w.bytes && !mapping_ro(&path)?,
                "bad physical target {}",
                w.name
            );
            if needs_full_physical_image(&w.name) {
                ensure!(
                    capacity == w.bytes,
                    "AVB-footer image size does not exactly match {}",
                    w.name
                );
            }
        }
        println!(
            "Read-only preflight passed for {}. No writes or mapper changes.",
            spec.title
        );
        return Ok(());
    }
    let mut sys = Sys::new(Path::new(option("--zip")?))?;
    run_dynamic(&mut sys, &spec, current_slot, mode == "write")?;
    println!("OK {}", mode);
    Ok(())
}

fn metadata_mounted() -> Result<bool> {
    let mounts = std::fs::read_to_string("/proc/mounts").context("read /proc/mounts")?;
    let mounted = mounts.lines().any(|line| {
        line.split_whitespace()
            .nth(1)
            .is_some_and(|mount| mount == "/metadata")
    });
    if mounted {
        return Ok(true);
    }
    let info =
        std::fs::read_to_string("/proc/self/mountinfo").context("read /proc/self/mountinfo")?;
    Ok(info.lines().any(|line| {
        line.split_whitespace()
            .nth(4)
            .is_some_and(|mount| mount == "/metadata")
    }))
}

fn block_target(path: &Path) -> Result<File> {
    let dst = OpenOptions::new().read(true).write(true).open(path)?;
    let meta = dst.metadata()?;
    ensure!(
        meta.file_type().is_block_device(),
        "target is not a block device: {}",
        path.display()
    );
    ensure!(
        !mapping_ro(path)?,
        "target is read-only: {}",
        path.display()
    );
    Ok(dst)
}

type Chunk = (u64, Vec<u8>);

fn ram_budget() -> Result<u64> {
    let info = std::fs::read_to_string("/proc/meminfo")?;
    let kb: u64 = info
        .lines()
        .find_map(|l| l.strip_prefix("MemAvailable:"))
        .and_then(|v| v.split_whitespace().next()?.parse().ok())
        .context("MemAvailable")?;
    Ok((kb * 1024).saturating_sub(2 << 30))
}

// No partition writes until every differing image is available and hashed.
// Equal regions need no buffer. The complete target is read back twice.
fn stage_image(
    sys: &mut Sys,
    image: &Image,
    dst: &mut File,
    budget: &mut u64,
) -> Result<Vec<Chunk>> {
    ensure!(
        image
            .offset
            .checked_add(image.bytes)
            .is_some_and(|n| n <= sys.zip_len),
        "image outside ZIP"
    );
    sys.zip.seek(SeekFrom::Start(image.offset))?;
    dst.seek(SeekFrom::Start(0))?;
    let mut staged = Vec::new();
    let mut src = vec![0; 1 << 20];
    let mut old = vec![0; src.len()];
    let mut digest = Sha256::new();
    let mut pos = 0;
    while pos < image.bytes {
        let n = (image.bytes - pos).min(src.len() as u64) as usize;
        sys.zip.read_exact(&mut src[..n])?;
        dst.read_exact(&mut old[..n])?;
        digest.update(&src[..n]);
        if src[..n] != old[..n] {
            *budget = budget
                .checked_sub(n as u64)
                .context("insufficient recovery RAM for changed blocks")?;
            staged.push((pos, src[..n].to_vec()));
        }
        pos += n as u64;
    }
    ensure!(
        hex(&digest.finalize()) == image.hash,
        "source hash mismatch"
    );
    Ok(staged)
}

fn apply_chunks(dst: &mut File, chunks: &[Chunk]) -> Result<()> {
    for (pos, data) in chunks {
        dst.seek(SeekFrom::Start(*pos))?;
        dst.write_all(data)?;
    }
    dst.sync_all()?;
    Ok(())
}

#[test]
fn staging_is_read_only_even_on_bad_hash_or_short_budget() {
    let mut src = vec![0u8; (1 << 20) + 4096];
    src[1 << 20] = 9;
    let mut zip =
        File::create_new(std::env::temp_dir().join(format!("ishtar-{}-src", std::process::id())))
            .unwrap();
    let p = std::env::temp_dir().join(format!("ishtar-{}-src", std::process::id()));
    zip.write_all(&src).unwrap();
    let mut sys = Sys::new(&p).unwrap();
    std::fs::remove_file(&p).unwrap();
    let mut dst = OpenOptions::new()
        .read(true)
        .write(true)
        .create_new(true)
        .open(&p)
        .unwrap();
    std::fs::remove_file(&p).unwrap();
    dst.set_len(src.len() as u64).unwrap();
    let mut image = Image {
        name: "system_b".into(),
        offset: 0,
        bytes: src.len() as u64,
        hash: "bad".into(),
    };
    let mut budget = 4096;
    assert!(stage_image(&mut sys, &image, &mut dst, &mut budget).is_err());
    image.hash = hex(&Sha256::digest(&src));
    assert!(stage_image(&mut sys, &image, &mut dst, &mut budget).is_err());
    let mut budget = 4096;
    let chunks = stage_image(&mut sys, &image, &mut dst, &mut budget).unwrap();
    assert_eq!(chunks.len(), 1);
    assert_eq!(chunks[0].0, 1 << 20);
    apply_chunks(&mut dst, &chunks).unwrap();
    assert!(
        stage_image(&mut sys, &image, &mut dst, &mut budget)
            .unwrap()
            .is_empty()
    );
    sys.zip_len -= 1;
    assert!(stage_image(&mut sys, &image, &mut dst, &mut budget).is_err());
}

fn snapshot_none() -> Result<()> {
    if !metadata_mounted()? {
        bail!("/metadata is not mounted; refusing to assume a clean OTA snapshot");
    }
    let bytes = match std::fs::read(SNAP) {
        Ok(bytes) => Some(bytes),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
        Err(error) => return Err(error).context("read snapshot state"),
    };
    match std::fs::read_dir("/metadata/ota/snapshots") {
        Ok(mut entries) => ensure!(entries.next().is_none(), "OTA snapshots present"),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => (),
        Err(e) => return Err(e).context("cannot inspect OTA snapshots"),
    }
    core::clean_snapshot(bytes.as_deref())
}
