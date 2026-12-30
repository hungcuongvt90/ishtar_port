use anyhow::{Context, Result, bail, ensure};
use prost::Message;

use crate::lp;

#[derive(Clone, PartialEq, Message)]
struct SnapshotStatus {
    #[prost(int32, tag = "1")]
    state: i32,
}

pub fn clean_snapshot(bytes: Option<&[u8]>) -> Result<()> {
    let bytes = match bytes {
        Some(bytes) => bytes,
        None => return Ok(()),
    };
    let state = if bytes.is_empty() {
        0
    } else if let Ok(status) = SnapshotStatus::decode(bytes) {
        ensure!(
            status.state != 0 || bytes.iter().all(|&byte| byte == 0),
            "unknown snapshot state encoding"
        );
        status.state
    } else if let Ok(text) = std::str::from_utf8(bytes) {
        match text {
            "none" | "" => 0,
            "initiated" => 1,
            "unverified" => 2,
            "merging" => 3,
            "merge-needs-reboot" => 4,
            "merge-completed" => 5,
            "merge-failed" => 6,
            "cancelled" => 7,
            other => bail!("unknown snapshot state {other:?}"),
        }
    } else {
        bail!("malformed snapshot state")
    };
    ensure!(matches!(state, 0 | 5 | 7), "snapshot state is not clean");
    Ok(())
}

pub fn linear(extent: lp::Extent) -> Result<(u64, usize, u64)> {
    match extent {
        lp::Extent::Linear {
            sectors,
            device,
            sector,
        } => Ok((sectors, device, sector)),
        lp::Extent::Zero { .. } => bail!("non-linear target"),
    }
}

/// An image with an AVB footer must end exactly at the existing partition boundary.
/// ATTR_READONLY describes normal Android mounts. Recovery checks the actual
/// block device separately and never changes the stored attribute.
pub fn check_layout(md: &lp::Metadata, wants: &[Image], capacity: u64) -> Result<()> {
    ensure!(
        md.damaged.is_empty() && md.geometry.logical_block_size == 4096,
        "invalid target-slot metadata"
    );
    ensure!(
        md.header_flags & !lp::HEADER_FLAG_VIRTUAL_AB_DEVICE == 0,
        "unexpected LP flags"
    );
    let [dev] = md.block_devices.as_slice() else {
        bail!("expected one super device")
    };
    ensure!(
        dev.partition_name == "super"
            && dev.size == capacity
            && capacity == 9u64 << 30
            && dev.first_logical_sector == 2048,
        "unexpected super device or capacity"
    );
    ensure!(wants.len() == 7, "expected all seven logical images");
    for want in wants {
        ensure!(
            want.name.ends_with("_a") || want.name.ends_with("_b"),
            "invalid logical target {}",
            want.name
        );
    }
    let mut ranges = Vec::new();
    let mut names = std::collections::BTreeSet::new();
    let mut totals = vec![0u64; md.groups.len()];
    for p in &md.partitions {
        ensure!(
            names.insert(p.name.as_str()),
            "duplicate partition {}",
            p.name
        );
        let Some(image) = wants.iter().find(|w| w.name == p.name) else {
            ensure!(
                p.extents.is_empty(),
                "unexpected allocated partition {} in target map",
                p.name
            );
            continue;
        };
        ensure!(
            p.attributes & !lp::ATTR_READONLY == 0,
            "unsupported flags on {}",
            p.name
        );
        let [e] = p.extents.as_slice() else {
            bail!("{} must have one extent", p.name)
        };
        let (n, device, start) = linear(*e)?;
        let end = start.checked_add(n).context("sector range overflow")?;
        ensure!(
            device == 0
                && n > 0
                && n % 8 == 0
                && start % 8 == 0
                && start >= dev.first_logical_sector
                && end <= capacity / 512,
            "bad range for {}",
            p.name
        );
        ensure!(
            image.bytes == n * 512,
            "{} image has {} bytes, existing partition has {}. No changes made",
            p.name,
            image.bytes,
            n * 512
        );
        let total = totals.get_mut(p.group).context("bad group")?;
        *total = total
            .checked_add(image.bytes)
            .context("group size overflow")?;
        let limit = md.groups[p.group].maximum_size;
        ensure!(limit == 0 || *total <= limit, "group size exceeded");
        ranges.push((start, end));
    }
    ensure!(
        ranges.len() == wants.len(),
        "missing target logical partition"
    );
    ranges.sort_unstable();
    ensure!(
        ranges.windows(2).all(|r| r[0].1 <= r[1].0),
        "overlapping target partitions"
    );
    Ok(())
}

pub fn check_table(
    lines: &[crate::dm::Line],
    dev: (u32, u32),
    start: u64,
    sectors: u64,
) -> Result<()> {
    let [line] = lines else {
        bail!("expected one live target")
    };
    ensure!(
        line.kind == "linear" && line.start == 0 && line.sectors == sectors,
        "unexpected live mapping"
    );
    let expected = format!("{}:{} {start}", dev.0, dev.1);
    ensure!(
        line.text.split_whitespace().eq(expected.split_whitespace()),
        "wrong live backing, expected {expected}"
    );
    Ok(())
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Image {
    pub name: String,
    pub offset: u64,
    pub bytes: u64,
    pub hash: String,
}

#[derive(Clone, Debug)]
pub struct Spec {
    pub title: String,
    pub logical: Vec<Image>,
    pub physical: Vec<Image>,
    pub helper_offset: u64,
    pub helper_bytes: u64,
    pub helper_hash: String,
}

const LOGICAL: [&str; 7] = [
    "system_a",
    "system_ext_a",
    "product_a",
    "vendor_a",
    "odm_a",
    "vendor_dlkm_a",
    "system_dlkm_a",
];
const PHYSICAL: [&str; 6] = [
    "boot_a",
    "init_boot_a",
    "vendor_boot_a",
    "dtbo_a",
    "vbmeta_system_a",
    "vbmeta_a",
];
const RECOVERY: &str = "recovery_a";

fn target_name(source: &str, slot: u32) -> String {
    if slot == 1 {
        source
            .strip_suffix("_a")
            .map(|base| format!("{base}_b"))
            .unwrap_or_else(|| source.to_string())
    } else {
        source.to_string()
    }
}

pub fn parse_spec(text: &str, slot: u32) -> Result<Spec> {
    ensure!(slot <= 1, "invalid target slot {slot}");
    let mut title = None;
    let mut helper = None;
    let mut logical = Vec::new();
    let mut physical = Vec::new();
    for line in text.lines() {
        if line.trim().is_empty() || line.starts_with('#') {
            continue;
        }
        let (key, value) = line.split_once('=').context("invalid manifest line")?;
        let key = key.trim();
        if key == "title" {
            ensure!(
                title.is_none() && !value.trim().is_empty(),
                "invalid or duplicate title"
            );
            title = Some(value.trim().to_string());
            continue;
        }
        let fields: Vec<_> = value.split(',').map(str::trim).collect();
        ensure!(fields.len() == 3, "invalid {key} fields");
        ensure!(
            fields[2].len() == 64 && fields[2].bytes().all(|byte| byte.is_ascii_hexdigit()),
            "invalid {key} hash"
        );
        let target = target_name(key, slot);
        let item = Image {
            name: target.clone(),
            offset: fields[0].parse().context("invalid offset")?,
            bytes: fields[1].parse().context("invalid size")?,
            hash: fields[2].to_ascii_lowercase(),
        };
        ensure!(item.bytes > 0, "zero-sized {key}");
        if key == "helper" {
            ensure!(helper.is_none(), "duplicate helper");
            helper = Some(item);
        } else if LOGICAL.contains(&key) {
            ensure!(
                !logical.iter().any(|image: &Image| image.name == target),
                "duplicate {target}"
            );
            logical.push(item);
        } else if PHYSICAL.contains(&key) || key == RECOVERY {
            ensure!(
                !physical.iter().any(|image: &Image| image.name == target),
                "duplicate {target}"
            );
            physical.push(item);
        } else {
            bail!("unexpected manifest target {key}");
        }
    }
    ensure!(title.is_some(), "manifest has no title");
    for required in LOGICAL {
        let expected = required;
        ensure!(
            logical
                .iter()
                .any(|image| image.name == target_name(expected, slot)),
            "manifest misses {expected}"
        );
    }
    for required in PHYSICAL {
        ensure!(
            physical
                .iter()
                .any(|image| image.name == target_name(required, slot)),
            "manifest misses {required}"
        );
    }
    ensure!(
        physical
            .iter()
            .any(|image| image.name == target_name(RECOVERY, slot)),
        "manifest misses {RECOVERY}"
    );
    let helper = helper.context("manifest has no helper")?;
    ensure!(
        !text.lines().any(|line| line.starts_with("R7")),
        "manifest refers to R7"
    );
    Ok(Spec {
        title: title.unwrap(),
        logical,
        physical,
        helper_offset: helper.offset,
        helper_bytes: helper.bytes,
        helper_hash: helper.hash,
    })
}

#[cfg(test)]
mod fixed_tests {
    use super::*;
    fn sample() -> (lp::Metadata, Vec<Image>) {
        let mut md = lp::Metadata {
            geometry: lp::Geometry {
                metadata_max_size: 65536,
                metadata_slot_count: 3,
                logical_block_size: 4096,
            },
            major_version: 10,
            minor_version: 2,
            header_flags: 1,
            block_devices: vec![lp::BlockDevice {
                partition_name: "super".into(),
                first_logical_sector: 2048,
                alignment: 1048576,
                alignment_offset: 0,
                size: 9 << 30,
            }],
            groups: vec![lp::Group {
                name: "qti_dynamic_partitions_a".into(),
                maximum_size: 9653190656,
            }],
            partitions: vec![],
            damaged: vec![],
        };
        let mut wants = vec![];
        for (name, (start, bytes)) in LOGICAL.into_iter().zip([
            (2048, 5366452224u64),
            (10483712, 1091186688),
            (12615680, 166563840),
            (12941312, 759713792),
            (14426112, 2065063936),
            (18460672, 41545728),
            (18542592, 348160),
        ]) {
            md.partitions.push(lp::Partition {
                name: name.into(),
                attributes: lp::ATTR_READONLY,
                group: 0,
                extents: vec![lp::Extent::Linear {
                    sectors: bytes / 512,
                    device: 0,
                    sector: start,
                }],
            });
            wants.push(Image {
                name: name.into(),
                offset: 0,
                bytes,
                hash: String::new(),
            });
        }
        (md, wants)
    }
    #[test]
    fn exact_images_preserve_all_attributes_and_extents() {
        let (md, w) = sample();
        let original = md.clone();
        check_layout(&md, &w, 9 << 30).unwrap();
        assert_eq!(md, original);
    }
    #[test]
    fn rejects_v3_and_every_other_size_mismatch() {
        let (md, w) = sample();
        for i in 0..w.len() {
            let mut x = w.clone();
            x[i].bytes += 4096;
            assert!(check_layout(&md, &x, 9 << 30).is_err());
            x[i].bytes -= 8192;
            assert!(check_layout(&md, &x, 9 << 30).is_err());
        }
        assert!(check_layout(&md, &w[1..], 9 << 30).is_err());
        assert!(check_layout(&md, &w, 8 << 30).is_err());
    }
    #[test]
    fn rejects_unsafe_maps() {
        let (mut md, w) = sample();
        for extent in [
            lp::Extent::Zero { sectors: 680 },
            lp::Extent::Linear {
                device: 0,
                sector: 2048,
                sectors: 680,
            },
            lp::Extent::Linear {
                device: 0,
                sector: u64::MAX - 1,
                sectors: 680,
            },
        ] {
            md.partitions[6].extents[0] = extent;
            assert!(check_layout(&md, &w, 9 << 30).is_err());
        }
        let (mut md, w) = sample();
        md.partitions[0].attributes |= lp::ATTR_UPDATED;
        assert!(check_layout(&md, &w, 9 << 30).is_err());
    }
    #[test]
    fn linux_linear_table_has_two_parameters() {
        let line = crate::dm::Line {
            start: 0,
            sectors: 680,
            kind: "linear".to_string(),
            text: "8:29 18542592".into(),
        };
        check_table(std::slice::from_ref(&line), (8, 29), 18542592, 680).unwrap();
        assert!(check_table(std::slice::from_ref(&line), (8, 28), 18542592, 680).is_err());
        assert!(check_table(&[line], (8, 29), 18542593, 680).is_err());
    }
    #[test]
    fn snapshot_values_match_clean_states_only() {
        assert!(clean_snapshot(None).is_ok());
        assert!(clean_snapshot(Some(&[])).is_ok());
        assert!(clean_snapshot(Some(b"none")).is_ok());
        assert!(clean_snapshot(Some(b"merge-completed")).is_ok());
        assert!(clean_snapshot(Some(b"cancelled")).is_ok());
        assert!(clean_snapshot(Some(&[0x08, 0x03])).is_err());
        assert!(clean_snapshot(Some(&[0xff])).is_err());
        assert!(clean_snapshot(Some(b"unknown")).is_err());
    }
}
#[cfg(test)]
mod package_tests {
    use super::*;

    #[test]
    fn manifest_has_exact_targets_and_no_fallback_fields() {
        let mut text = String::from("title=test\nhelper=10,20,");
        text.push_str(&"a".repeat(64));
        text.push('\n');
        for (index, name) in LOGICAL
            .into_iter()
            .chain(PHYSICAL)
            .chain([RECOVERY])
            .enumerate()
        {
            text.push_str(&format!("{name}={},{},", index + 100, index + 1));
            text.push_str(&"b".repeat(64));
            text.push('\n');
        }
        let spec = parse_spec(&text, 0).unwrap();
        assert_eq!(spec.logical.len(), 7);
        assert_eq!(spec.physical.len(), 7);
        assert_eq!(spec.title, "test");
        assert!(parse_spec(&format!("{text}super=1,2,{}", "c".repeat(64)), 0).is_err());
        assert!(parse_spec(&text.replace("vbmeta_a=", "bootctl="), 0).is_err());
    }
}
