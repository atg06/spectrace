import os

import pytest

from spectrace.analyze import scan_project
from spectrace.model import Config


def write_files(root, files):
    for rel, content in files.items():
        path = os.path.join(str(root), *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        mode = "wb" if isinstance(content, bytes) else "w"
        kwargs = {} if isinstance(content, bytes) else {"encoding": "utf-8", "newline": ""}
        with open(path, mode, **kwargs) as fh:
            fh.write(content)
    return str(root)


@pytest.fixture
def project(tmp_path):
    def make(files):
        return write_files(tmp_path, files)

    return make


@pytest.fixture
def scan(tmp_path):
    def run(files, **cfg):
        root = write_files(tmp_path, files)
        config = Config(**cfg)
        return scan_project(root, config)

    return run
