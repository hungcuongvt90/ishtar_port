"""Prepare the exact upstream Skyward checkout and apply this port's changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=root / 'upstream')
    args = parser.parse_args()
    if os.path.lexists(args.output):
        raise FileExistsError(args.output)
    metadata = json.loads((root / 'skyward.json').read_text())
    patch = root / 'skyward.patch'
    if hashlib.sha256(patch.read_bytes()).hexdigest() != metadata['patch_sha256']:
        raise ValueError('Skyward patch checksum mismatch')
    subprocess.run(['git', 'clone', '--no-checkout', metadata['repository'], str(args.output)], check=True)
    subprocess.run(['git', '-C', str(args.output), 'checkout', '--detach', metadata['commit']], check=True)
    subprocess.run(['git', '-C', str(args.output), 'apply', '--check', str(patch)], check=True)
    subprocess.run(['git', '-C', str(args.output), 'apply', str(patch)], check=True)
    print('Prepared Skyward port:', args.output)


if __name__ == '__main__':
    main()
