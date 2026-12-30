"""Hash all shipped sources, tests, references and exact bundled inputs."""
from pathlib import Path
from update import digest

SRC = Path(__file__).resolve().parent
FOLDERS = ('assets', 'docs', 'kernel', 'licenses', 'recovery', 'references', 'tests')
IGNORED = {'.DS_Store', 'reader.so'}


def source_pins():
    paths = [path for path in SRC.iterdir() if path.is_file() and path.name not in IGNORED]
    for folder in FOLDERS:
        paths.extend(path for path in (SRC / folder).rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts
                     and not {'target', 'upstream', '.git'} & set(path.parts) and path.name not in IGNORED)
    return {str(path.relative_to(SRC)): digest(path) for path in sorted(paths)}
