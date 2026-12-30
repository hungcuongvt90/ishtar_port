"""Apply the scoped tether forwarding change to the exact packaged GKI source."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

from checks import require
from update import digest

SRC = Path(__file__).resolve().parent
COMMIT = 'f4321180a3973d19b626b3eef51871199e4e1fac'
RELEASE = '5.15.194-android13-8-00019-gf4321180a397-ab15212794'
SOURCE_ARCHIVE = '1fd1a4add252638e8ddcfa1b5a08f687212adf4a74ae80d0ae9568e8a8f913ca'


def prepare(root):
    pins = json.loads((SRC / 'kernel/inputs.json').read_text())
    for name, pin in pins['source_files'].items():
        require(digest(root / name) == pin, 'Exact original GKI file ' + name)
    changes = {
        'net/Makefile': ('obj-y\t\t\t\t:= devres.o socket.o core/\n',
                         'obj-y\t\t\t\t:= devres.o socket.o core/\nobj-y += ishtar_tether.o\n'),
        'net/ipv4/ip_forward.c': (
            '\tip_decrease_ttl(iph);',
            '\tif (!ishtar_tether_upstream(skb->dev, rt->dst.dev))\n\t\tip_decrease_ttl(iph);'),
        'net/ipv6/ip6_output.c': (
            '\thdr->hop_limit--;',
            '\tif (!ishtar_tether_upstream(skb->dev, dst->dev))\n\t\thdr->hop_limit--;'),
        'net/core/filter.c': (
            'static inline int __bpf_tx_skb(struct net_device *dev, struct sk_buff *skb)\n'
            '{\n\tint ret;\n',
            'static inline int __bpf_tx_skb(struct net_device *dev, struct sk_buff *skb)\n'
            '{\n\tint ret;\n\n\tret = ishtar_tether_bpf_compensate(skb, dev);\n'
            '\tif (ret) {\n\t\tkfree_skb(skb);\n\t\treturn ret;\n\t}\n'),
    }
    staged = {}
    for name, (before, after) in changes.items():
        path = root / name
        text = path.read_text()
        require(text.count(before) == 1, 'Unambiguous GKI edit ' + name)
        text = text.replace(before, after)
        if name.endswith('.c'):
            text = '#include <net/ishtar_tether.h>\n' + text
        staged[path] = text
    for path, text in staged.items():
        path.write_text(text)
    for source, target in (('ishtar_tether.c', 'net/ishtar_tether.c'),
                           ('ishtar_tether.h', 'include/net/ishtar_tether.h')):
        require(not (root / target).exists(), 'Fresh kernel port source ' + target)
        shutil.copyfile(SRC / 'kernel' / source, root / target)
    patched = {name: digest(root / name) for name in (*changes, 'net/ishtar_tether.c',
                                                     'include/net/ishtar_tether.h')}
    require(patched == pins['patched_source_files'], 'Exact reviewed patched kernel sources')
    return patched


def configure(root, out):
    require(not out.exists(), 'Fresh kernel object directory')
    out.mkdir(parents=True)
    shutil.copyfile(SRC / 'kernel/base.config', out / '.config')
    subprocess.run(['openssl', 'x509', '-inform', 'DER', '-in',
                    SRC / 'kernel/original-signing.der', '-out', root / 'original-signing.pem'], check=True)
    names = {line.strip() for path in (root / 'android').glob('abi_gki_aarch64*')
             if not path.suffix for line in path.read_text().splitlines()
             if line.strip() and not line.lstrip().startswith(('#', '[', '<'))}
    require(names == set(json.loads((SRC / 'kernel/abi-symbols.json').read_text())),
            'Exact complete baseline GKI symbol allowlist')
    whitelist = root / 'android/abi_symbollist.raw'
    whitelist.write_text('\n'.join(sorted(names)) + '\n')
    subprocess.run([root / 'scripts/config', '--file', out / '.config',
                    '--set-str', 'SYSTEM_TRUSTED_KEYS', 'original-signing.pem',
                    '--set-str', 'UNUSED_KSYMS_WHITELIST', whitelist,
                    '--enable', 'WQ_POWER_EFFICIENT_DEFAULT'], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--configure', type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source), sort_keys=True, indent=2))
    if args.configure:
        configure(args.source, args.configure)
