"""Collect independent failures. A failed step never satisfies a dependency."""
import json
from pathlib import Path


class Failures(ValueError):
    def __init__(self, errors, blocked=None):
        self.failed = dict(errors)
        self.blocked = dict(blocked or {})
        self.errors = {**self.failed, **{k: 'blocked by ' + ', '.join(v)
                                        for k, v in self.blocked.items()}}
        super().__init__('\n'.join(f'{k}: {v}' for k, v in self.errors.items()))


class Checks:
    def __init__(self):
        self.errors = {}
        self.blocked = {}
        self.passed = set()

    def run(self, label, fn, *args, needs=(), **kwargs):
        if label in self.errors or label in self.blocked or label in self.passed:
            raise ValueError('Duplicate step ' + label)
        missing = [p for p in needs if p not in self.passed]
        if missing:
            self.blocked[label] = missing
            return
        try:
            result = fn(*args, **kwargs)
        except Failures as exc:
            prefix = label + ' / '
            for name, reason in exc.failed.items():
                self.errors[prefix + name] = reason
            for name, deps in exc.blocked.items():
                self.blocked[prefix + name] = [prefix + dep for dep in deps]
        except Exception as exc:
            self.errors[label] = f'{type(exc).__name__}: {exc}'
        else:
            self.passed.add(label)
            return result

    def finish(self):
        if self.errors or self.blocked:
            raise Failures(self.errors, self.blocked)

    def report(self, file):
        info = {'passed': sorted(self.passed), 'failed': self.errors, 'blocked': self.blocked}
        Path(file).write_text(json.dumps(info, indent=2) + '\n')
        print(f'{len(self.passed)} passed, {len(self.errors)} failed, {len(self.blocked)} blocked')
        self.finish()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)
