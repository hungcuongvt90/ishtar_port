"""Package the verified GKI while retaining the recovery ZIP's boot metadata."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import zipfile

from checks import require
from sign import avbtool, private_key
from update import digest
import kernel_verify

SRC = Path(__file__).resolve().parent
CN_BOOT_SHA = '29d2a19ed842ae86848ac17cea0038dc352ddf656e860bd015e832b719b6b5d0'


def boot_payload(original, kernel):
    """Keep the original header and opaque legacy trailer, updating kernel size."""
    require(original[:8] == b'ANDROID!' and len(original) >= 4096, 'Android boot image')
    size, ramdisk = struct.unpack_from('<II', original, 8)
    header_size = struct.unpack_from('<I', original, 20)[0]
    version = struct.unpack_from('<I', original, 40)[0]
    require(header_size == 1584 and version == 4 and ramdisk == 0
            and struct.unpack_from('<I', original, 1580)[0] == 0,
            'Exact port boot header; init_boot retains the ramdisk')
    require(kernel[56:60] == b'ARM\x64' and 0 < len(kernel) < 100 * 1024 * 1024, 'ARM64 kernel payload')
    end = 4096 + (size + 4095) // 4096 * 4096
    require(end <= len(original) and not any(original[4096 + size:end]), 'Original kernel page padding')
    header = bytearray(original[:4096])
    struct.pack_into('<I', header, 8, len(kernel))
    return bytes(header) + kernel + bytes((-len(kernel)) % 4096) + original[end:]


def _valid_signature(avb, path):
    handler = avb.ImageHandler(str(path), read_only=True)
    footer, header, _, _ = avb.Avb()._parse_image(handler)
    handler.seek(footer.vbmeta_offset if footer is not None else 0)
    size = avb.AvbVBMetaHeader.SIZE + header.authentication_data_block_size + header.auxiliary_data_block_size
    blob = handler.read(size)
    require(avb.verify_vbmeta_signature(header, blob), 'Verified AVB signature ' + path.name)
    return header, blob


def _verified_payload(image, pin):
    """Return only the original boot payload, excluding AVB data and padding."""
    require(len(image) >= 4096 + 64 and hashlib.sha256(image).hexdigest() == pin,
            'Boot image differs from verified pin')
    magic, _, _, size, offset, length = struct.unpack_from('>4sIIQQQ', image, len(image) - 64)
    require(magic == b'AVBf' and 4096 < size <= offset and 0 < length <= len(image) - 64 - offset,
            'Boot AVB footer bounds')
    return image[:size]


def verify_packed(archive, work, metadata):
    """Bind the final ZIP's Android boot payload and signed root to this build."""
    evidence = work / 'kernel'
    receipt = evidence / 'verified.json'
    if 'kernel_compatibility_receipt_sha256' in metadata:
        require(digest(receipt) == metadata['kernel_compatibility_receipt_sha256'], 'Kernel receipt changed')
    report = json.loads(receipt.read_text())
    # The build verifies the signed root and its exact boot descriptor. Checking
    # both full image pins here binds those results to the bytes recovery reads.
    require(report['new_root_signature_verified'] is True
            and report['root_signed_with_existing_system_image_development_key'] is True
            and report['all_unrelated_avb_descriptors_retained'] is True
            and digest(evidence / 'development.avbpubkey') == report['new_root_public_key_sha256']
            and hashlib.sha256(archive.read('images/vbmeta_a.img')).hexdigest() == report['images']['vbmeta_a'],
            'Packaged root vbmeta differs from verified signing evidence')
    boot = _verified_payload(archive.read('images/boot_a.img'), report['images']['boot_a'])
    size = struct.unpack_from('<I', boot, 8)[0]
    kernel = boot[4096:4096 + size]
    require(len(kernel) == size and hashlib.sha256(kernel).hexdigest() == report['kernel']['artifacts']['Image']
            == metadata['kernel_sha256'] and metadata['kernel_release'] == report['kernel']['gki_release']
            and b'Linux version ' + metadata['kernel_release'].encode() + b' ' in kernel,
            'Packaged kernel differs from verified Image or release')
    original = _verified_payload((evidence / 'original-boot.img').read_bytes(), report['original_boot_sha256'])
    require(boot == boot_payload(original, kernel), 'Packaged boot header, page padding or legacy trailer changed')


def build(root, source, work, rows, kernel_build, *, cn=False):
    report = kernel_verify.verify(kernel_build)
    pins = json.loads((SRC / 'kernel/inputs.json').read_text())
    evidence = work / 'kernel'
    evidence.mkdir()
    original = evidence / 'original-boot.img'
    previous_meta = evidence / 'original-vbmeta.img'
    with zipfile.ZipFile(source) as archive:
        original.write_bytes(archive.read('images/boot_a.img'))
        previous_meta.write_bytes(archive.read('images/vbmeta_a.img'))
    require(digest(original) == rows['boot_a'][2] == (CN_BOOT_SHA if cn else pins['global_boot_sha256']),
            'Pinned regional boot baseline')
    require(digest(previous_meta) == rows['vbmeta_a'][2], 'Pinned regional root vbmeta')
    run, _ = avbtool(root)
    spec = importlib.util.spec_from_file_location('ishtar_kernel_avb', root / 'avbtool.py')
    avb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(avb)
    def read(path):
        return avb.Avb()._parse_image(avb.ImageHandler(str(path), read_only=True))[1:3]
    old_header, old_boot = read(original)
    hashes = [item for item in old_boot if isinstance(item, avb.AvbHashDescriptor)]
    require(len(hashes) == 1 and hashes[0].partition_name == 'boot' and old_header.algorithm_type == 0,
            'Original boot descriptor contract')
    descriptor = hashes[0]
    base = original.read_bytes()
    size = struct.unpack_from('<I', base, 8)[0]
    require(hashlib.sha256(base[4096:4096 + size]).hexdigest() == pins['base_kernel_sha256'],
            'Packaged kernel equals the running GKI baseline')
    target = work / 'signed/boot.img'
    kernel = (kernel_build / 'Image').read_bytes()
    require(hashlib.sha256(kernel).hexdigest() == report['artifacts']['Image'], 'Kernel changed after verification')
    target.write_bytes(boot_payload(base[:descriptor.image_size], kernel))
    payload_size = target.stat().st_size
    args = []
    for item in old_boot:
        if isinstance(item, avb.AvbPropertyDescriptor):
            args += ['--prop', item.key + ':' + item.value.decode()]
        else:
            require(item is descriptor, 'Original boot metadata is understood')
    run('add_hash_footer', '--image', target, '--partition_name', 'boot',
        '--partition_size', rows['boot_a'][1], '--algorithm', 'NONE',
        '--hash_algorithm', descriptor.hash_algorithm, '--salt', descriptor.salt.hex(), *args)
    fresh_header, fresh_boot = read(target)
    fresh_hash = next(item for item in fresh_boot if isinstance(item, avb.AvbHashDescriptor))
    require(fresh_header.algorithm_type == old_header.algorithm_type and fresh_hash.partition_name == 'boot'
            and fresh_hash.image_size == payload_size and fresh_hash.hash_algorithm == descriptor.hash_algorithm
            and fresh_hash.salt == descriptor.salt and fresh_hash.digest, 'Complete boot payload hash descriptor')
    require([d.encode() for d in old_boot if d is not descriptor]
            == [d.encode() for d in fresh_boot if d is not fresh_hash], 'All original boot properties retained')
    require(fresh_header.flags == old_header.flags and target.stat().st_size == rows['boot_a'][1],
            'Original boot flags and complete physical capacity')
    run('verify_image', '--image', target)
    top_header, old_top = read(previous_meta)
    require(top_header.algorithm_type == 1, 'Original root AVB signing algorithm')
    meta = work / 'signed/vbmeta.img'
    encoded = fresh_hash.encode()
    hash_header = avb.AvbVBMetaHeader()
    hash_header.auxiliary_data_block_size = (len(encoded) + 63) // 64 * 64
    hash_header.descriptors_size = len(encoded)
    hash_only = evidence / 'boot-hash.vbmeta'
    hash_only.write_bytes(hash_header.encode() + encoded
                          + bytes(hash_header.auxiliary_data_block_size - len(encoded)))
    key = private_key()
    run('make_vbmeta_image', '--algorithm', 'SHA256_RSA2048', '--key', key,
        '--rollback_index', top_header.rollback_index, '--flags', top_header.flags,
        '--rollback_index_location', top_header.rollback_index_location,
        '--padding_size', rows['vbmeta_a'][1], '--output', meta,
        '--include_descriptors_from_image', previous_meta, '--include_descriptors_from_image', hash_only)
    new_header, new_top = read(meta)
    old_rest = sorted(d.encode() for d in old_top
                      if not isinstance(d, avb.AvbHashDescriptor) or d.partition_name != 'boot')
    new_rest = sorted(d.encode() for d in new_top
                      if not isinstance(d, avb.AvbHashDescriptor) or d.partition_name != 'boot')
    require(new_rest == old_rest, 'All unrelated root AVB descriptors retained')
    require([d.encode() for d in new_top if isinstance(d, avb.AvbHashDescriptor) and d.partition_name == 'boot']
            == [fresh_hash.encode()], 'Exactly the new boot digest in root vbmeta')
    require(new_header.algorithm_type == top_header.algorithm_type and new_header.flags == top_header.flags
            and new_header.rollback_index == top_header.rollback_index
            and new_header.rollback_index_location == top_header.rollback_index_location
            and meta.stat().st_size == rows['vbmeta_a'][1], 'Original root algorithm, flags, rollback and capacity')
    h, blob = _valid_signature(avb, meta)
    old_h, old_blob = top_header, previous_meta.read_bytes()
    def public(header, data):
        start = avb.AvbVBMetaHeader.SIZE + header.authentication_data_block_size + header.public_key_offset
        return data[start:start + header.public_key_size]
    development_public = evidence / 'development.avbpubkey'
    run('extract_public_key', '--key', key, '--output', development_public)
    require(public(h, blob) == development_public.read_bytes(), 'Existing local development signing key')
    if cn:
        chains = {d.partition_name: d for d in new_top if isinstance(d, avb.AvbChainPartitionDescriptor)}
        require(set(chains) == {'recovery', 'vbmeta_system'} and new_header.flags == 0, 'CN root chains')
        args = []
        for name, chain in chains.items():
            args.extend(['--expected_chain_partition', f'{name}:{chain.rollback_index_location}:{development_public}'])
        run('verify_image', '--image', meta, '--key', key, '--follow_chain_partitions', *args)
    changed = {'boot_a': digest(target), 'vbmeta_a': digest(meta)}
    receipt = {'kernel': report, 'images': changed, 'original_boot_sha256': digest(original),
               'original_vbmeta_sha256': digest(previous_meta), 'all_unrelated_avb_descriptors_retained': True,
               'original_boot_header_and_legacy_trailer_retained': True,
               'old_gki_trailer_advertised_as_active_signature': False,
               'original_root_signature_valid': avb.verify_vbmeta_signature(old_h, old_blob),
               'original_root_public_key_sha256': hashlib.sha256(public(old_h, old_blob)).hexdigest(),
               'new_root_public_key_sha256': hashlib.sha256(public(h, blob)).hexdigest(),
               'new_root_signature_verified': True,
               'root_signed_with_existing_system_image_development_key': True}
    (evidence / 'verified.json').write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    return changed
