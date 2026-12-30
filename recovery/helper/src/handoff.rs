//! Skyward pins the old service binaries and detaches their EROFS mounts
//! before running update-binary. Validate that handoff without changing any
//! of the recovery's mappings. An open count alone cannot establish this.
use super::{SUPER, core, devnum, dm, ensure_unmounted, hash_file, identity, lp, mapping_size};
use anyhow::{Context, Result, ensure};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::ErrorKind;
use std::os::unix::fs::{FileTypeExt, MetadataExt};
use std::path::{Path, PathBuf};

type Device = (u32, u32);
type Key = (Device, u64);
type Pins = BTreeMap<Key, u64>;
const RECOVERY: &str = "/system/bin/recovery";
const SKYWARD: &str = "c822d8c64aca321facc763e5dbbc8386fa1c4d3676e6be9291f87e6c87dc1c78";
const PINNED_BASES: [&str; 4] = ["odm", "system", "system_ext", "vendor"];

fn number(dev: u64) -> Device {
    (
        ((dev >> 8) & 0xfff) as u32,
        ((dev & 0xff) | ((dev >> 12) & 0xfffff00)) as u32,
    )
}
#[derive(Debug)]
struct Mapping<'a> {
    key: Key,
    prot: &'a str,
    off: u64,
    len: u64,
}
fn address(line: &str) -> Result<Mapping<'_>> {
    let mut fields = line.split_whitespace();
    let (lo, hi) = fields
        .next()
        .context("no range")?
        .split_once('-')
        .context("bad mapping range")?;
    let prot = fields.next().context("no protection")?;
    let off = u64::from_str_radix(fields.next().context("no offset")?, 16)?;
    let (major, minor) = fields
        .next()
        .context("no device")?
        .split_once(':')
        .context("bad device")?;
    let dev = (
        u32::from_str_radix(major, 16)?,
        u32::from_str_radix(minor, 16)?,
    );
    let inode = fields.next().context("no inode")?.parse()?;
    let len = u64::from_str_radix(hi, 16)?
        .checked_sub(u64::from_str_radix(lo, 16)?)
        .context("bad length")?;
    ensure!(len != 0, "empty file mapping");
    Ok(Mapping {
        key: (dev, inode),
        prot,
        off,
        len,
    })
}
fn parse_pins(smaps: &str, devices: &BTreeSet<Device>) -> Result<Pins> {
    let mut pins = Pins::new();
    let mut current = None;
    let mut resident = None;
    for line in smaps.lines() {
        let first = line.split_whitespace().next().unwrap_or("");
        if first.contains('-') && !first.ends_with(':') {
            let v = address(line)?;
            current = devices.contains(&v.key.0).then_some(v);
            resident = None;
        } else if let Some(v) = &current {
            if let Some(rss) = line.strip_prefix("Rss:") {
                resident = rss
                    .split_whitespace()
                    .next()
                    .and_then(|x| x.parse::<u64>().ok())
                    .and_then(|kb| kb.checked_mul(1024));
            }
            if let Some(flags) = line.strip_prefix("VmFlags:") {
                if v.prot == "r--s"
                    && v.off == 0
                    && v.key.1 != 0
                    && flags.split_whitespace().any(|s| s == "lo")
                    && resident == Some(v.len)
                {
                    pins.insert(v.key, v.len);
                }
                current = None;
            }
        }
    }
    Ok(pins)
}
fn covered(pins: &Pins, v: &Mapping<'_>) -> Result<()> {
    ensure!(
        !v.prot.ends_with('s') || !v.prot.contains('w'),
        "shared writable mapping on previous system"
    );
    let end = v.off.checked_add(v.len).context("service range overflow")?;
    ensure!(
        pins.get(&v.key).is_some_and(|n| *n >= end),
        "service still needs unpinned pages on {:?}",
        v.key.0
    );
    Ok(())
}
fn process_dirs() -> Result<Vec<PathBuf>> {
    let mut dirs = Vec::new();
    for p in fs::read_dir("/proc")? {
        let p = p?;
        if p.file_name().to_string_lossy().parse::<u32>().is_ok() {
            dirs.push(p.path());
        }
    }
    Ok(dirs)
}
fn skyward(dirs: &[PathBuf]) -> Result<PathBuf> {
    let path = Path::new(RECOVERY);
    ensure!(
        hash_file(path, fs::metadata(path)?.len())? == SKYWARD,
        "unexpected recovery version for current-slot handoff"
    );
    let running = dirs
        .iter()
        .filter(|p| fs::read_link(p.join("exe")).is_ok_and(|x| x == path))
        .collect::<Vec<_>>();
    ensure!(running.len() == 1, "cannot identify running Skyward");
    Ok(running[0].clone())
}
fn gone(e: &std::io::Error) -> bool {
    e.kind() == ErrorKind::NotFound || e.raw_os_error() == Some(libc::ESRCH)
}
fn check_fd(p: &Path, fd: &Path, devices: &BTreeSet<Device>, pins: &Pins) -> Result<()> {
    let md = match fs::metadata(fd) {
        Ok(m) => m,
        Err(e) if gone(&e) => return Ok(()),
        Err(e) => return Err(e.into()),
    };
    ensure!(
        !md.file_type().is_block_device() || !devices.contains(&number(md.rdev())),
        "open block descriptor on the running slot"
    );
    let dev = number(md.dev());
    if !devices.contains(&dev) {
        return Ok(());
    }
    ensure!(
        md.is_file() && pins.get(&(dev, md.ino())).is_some_and(|n| *n >= md.len()),
        "unlocked file or directory on the running slot"
    );
    let name = fd.file_name().context("missing fd")?;
    if name.to_string_lossy().parse::<u32>().is_ok() {
        let info = fs::read_to_string(p.join("fdinfo").join(name))?;
        let flags = info
            .lines()
            .find_map(|l| l.strip_prefix("flags:"))
            .context("fd flags")?;
        ensure!(
            u32::from_str_radix(flags.trim(), 8)? & 3 == 0,
            "writable descriptor on the running slot"
        );
    }
    Ok(())
}
fn consumers(dirs: &[PathBuf], devices: &BTreeSet<Device>, pins: &Pins) -> Result<usize> {
    let mut count = 0;
    let mut seen = BTreeSet::new();
    for proc in dirs {
        let maps = match fs::read(proc.join("maps")) {
            Ok(m) => m,
            Err(e) if gone(&e) => continue,
            Err(e) => return Err(e.into()),
        };
        if maps.is_empty() {
            continue;
        }
        let check = || -> Result<usize> {
            let mut n = 0;
            let ns = fs::read_link(proc.join("ns/mnt"))?;
            if !seen.contains(&ns) {
                let mounts = fs::read_to_string(proc.join("mountinfo"))?;
                ensure!(!mounts.is_empty(), "cannot check mount namespace");
                for l in mounts.lines() {
                    let (ma, mi) = l
                        .split_whitespace()
                        .nth(2)
                        .context("missing mount device")?
                        .split_once(':')
                        .context("invalid mount device")?;
                    ensure!(
                        !devices.contains(&(ma.parse()?, mi.parse()?)),
                        "running slot remains mounted"
                    );
                }
            }
            for line in String::from_utf8_lossy(&maps).lines() {
                let v = address(line)?;
                if devices.contains(&v.key.0) {
                    covered(pins, &v)?;
                    n += 1;
                }
            }
            for key in ["exe", "root", "cwd"] {
                check_fd(proc, &proc.join(key), devices, pins)?;
            }
            for entry in fs::read_dir(proc.join("fd"))? {
                check_fd(proc, &entry?.path(), devices, pins)?;
            }
            Ok(n)
        };
        match check() {
            Ok(n) => {
                count += n;
                if let Ok(ns) = fs::read_link(proc.join("ns/mnt")) {
                    seen.insert(ns);
                }
            }
            Err(_) if !proc.exists() => continue,
            Err(e) => {
                return Err(e)
                    .with_context(|| format!("check detached files for {}", proc.display()));
            }
        }
    }
    Ok(count)
}
fn check_opens(name: &str, opens: i32, pinned: bool) -> Result<()> {
    ensure!(matches!(opens, 0 | 1), "{name} has {opens} open users");
    let pinnable = ["odm", "system", "system_ext", "vendor"]
        .iter()
        .any(|base| name.starts_with(&format!("{base}_")));
    ensure!(
        if opens == 1 {
            pinnable && pinned
        } else {
            !pinned
        },
        "{name} lacks a verified Skyward handoff"
    );
    Ok(())
}
// Alignment describes allocation policy, not the address of an existing
// sector. ishtar uses 1 MiB for the port and 4 KiB for Xiaomi's B layout.
fn same_backing(a: &[lp::BlockDevice], b: &[lp::BlockDevice]) -> bool {
    let ([a], [b]) = (a, b) else { return false };
    a.partition_name == b.partition_name
        && a.first_logical_sector == b.first_logical_sector
        && a.size == b.size
        && a.alignment_offset == b.alignment_offset
        && (a.alignment == b.alignment
            || (a.alignment_offset == 0 && a.alignment == 1 << 20 && b.alignment == 4096))
}
pub(super) fn validate(
    md: &lp::Metadata,
    holders: &[(String, PathBuf)],
    current_slot: u32,
) -> Result<()> {
    if holders.is_empty() {
        return Ok(());
    }
    ensure!(
        identity()? == current_slot,
        "slot mappings on another boot slot"
    );
    let dirs = process_dirs()?;
    let recovery = skyward(&dirs)?;
    let b = lp::read(Path::new(SUPER), current_slot)?;
    ensure!(
        b.damaged.is_empty()
            && same_backing(&md.block_devices, &b.block_devices)
            && b.header_flags & !lp::HEADER_FLAG_VIRTUAL_AB_DEVICE == 0,
        "unexpected current-slot layout"
    );
    let super_dev = devnum(Path::new(SUPER))?;
    let mut devices = BTreeSet::new();
    let mut live = Vec::new();
    for (name, path) in holders {
        let part = b.partition(name).context("foreign current-slot holder")?;
        ensure!(
            name.ends_with(if current_slot == 0 { "_a" } else { "_b" })
                && part.attributes & !lp::ATTR_READONLY == 0
                && part.extents.len() == 1,
            "unexpected partition {name}"
        );
        let (n, idx, offset) = core::linear(part.extents[0])?;
        ensure!(
            idx == 0
                && n > 0
                && offset >= 2048
                && offset
                    .checked_add(n)
                    .is_some_and(|x| x <= b.block_devices[0].size / 512),
            "invalid current-slot range"
        );
        ensure_unmounted(path)?;
        let dev = devnum(path)?;
        ensure!(
            devices.insert(dev) && mapping_size(path)? == n * 512,
            "bad live device for {name}"
        );
        let children = Path::new("/sys/class/block")
            .join(path.file_name().context("dm name")?)
            .join("holders");
        ensure!(
            fs::read_dir(children)?.next().is_none(),
            "{name} has dependent devices"
        );
        core::check_table(&dm::table(name)?, super_dev, offset, n)
            .with_context(|| format!("unexpected {name} target"))?;
        let (id, opens) = dm::active_linear(name)?;
        ensure!(dev == id, "{name} node mismatch");
        live.push((name, id, opens));
    }
    let pins = parse_pins(&fs::read_to_string(recovery.join("smaps"))?, &devices)?;
    let suffix = if current_slot == 0 { "_a" } else { "_b" };
    for &(name, dev, opens) in &live {
        let pinned = PINNED_BASES.iter().any(|base| {
            name.as_str() == format!("{base}{suffix}") && pins.keys().any(|&(d, _)| d == dev)
        });
        check_opens(name, opens, pinned)?;
    }
    let count = consumers(&dirs, &devices, &pins)?;
    for &(name, dev, opens) in &live {
        ensure!(
            dm::active_linear(name)? == (dev, opens),
            "mapping changed for {name}"
        );
    }
    println!(
        "Skyward checked {} unmounted current-slot devices, {} pinned files and {count} memory mappings",
        live.len(),
        pins.len()
    );
    Ok(())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn allows_observed_alignment_only_for_the_same_physical_device() {
        let a = [lp::BlockDevice {
            partition_name: "super".to_owned(),
            first_logical_sector: 2048,
            alignment: 1 << 20,
            alignment_offset: 0,
            size: 9 << 30,
        }];
        let mut b = a.clone();
        b[0].alignment = 4096;
        assert!(same_backing(&a, &b));
        assert!(!same_backing(&b, &a));
        assert!(!same_backing(&a, &[]));
        let mut bad = b.clone();
        bad[0].first_logical_sector += 8;
        assert!(!same_backing(&a, &bad));
        bad = b.clone();
        bad[0].size -= 4096;
        assert!(!same_backing(&a, &bad));
        bad = b.clone();
        bad[0].alignment_offset = 4096;
        assert!(!same_backing(&a, &bad));
        bad = b.clone();
        bad[0].alignment = 8192;
        assert!(!same_backing(&a, &bad));
        bad = b.clone();
        bad[0].partition_name = "userdata".into();
        assert!(!same_backing(&a, &bad));
    }
    #[test]
    fn only_fully_locked_resident_files_cover_their_own_pages() {
        let fixture =
            "1000-4000 r--s 00000000 fe:05 32 /lib.so\nRss: 12 kB\nVmFlags: rd mr me ms lo\n";
        let devices = BTreeSet::from([(254, 5)]);
        let p = parse_pins(fixture, &devices).unwrap();
        assert_eq!(p.len(), 1);
        covered(
            &p,
            &address("a000-c000 r-xp 00001000 fe:05 32 /lib.so").unwrap(),
        )
        .unwrap();
        for v in [
            "a000-c000 r-xp 00002000 fe:05 32",
            "a000-b000 r-xp 00000000 fe:05 33",
            "a000-b000 r-xp 00000000 fe:04 32",
            "a000-b000 rw-s 00000000 fe:05 32",
        ] {
            assert!(covered(&p, &address(v).unwrap()).is_err());
        }
        for bad in [
            fixture.replace(" lo", ""),
            fixture.replace("12 kB", "8 kB"),
            fixture.replace("r--s", "rw-s"),
            fixture.replace("00000000", "00001000"),
        ] {
            assert!(parse_pins(&bad, &devices).unwrap().is_empty());
        }
    }
    #[test]
    fn rejects_unexpected_live_users() {
        assert!(check_opens("vendor_b", 1, true).is_ok());
        assert!(check_opens("product_b", 0, false).is_ok());
        for (name, count, lock) in [
            ("system_b", 1, false),
            ("odm_b", 2, true),
            ("system_ext_b", 0, true),
            ("other_b", 1, true),
            ("system_b", -1, true),
        ] {
            assert!(check_opens(name, count, lock).is_err());
        }
    }
}
