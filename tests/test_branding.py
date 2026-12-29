"""GenAI Fund branding: no file of the repository matches the maintainers' release patterns. The patterns are kept outside
the repository (one regular expression per line in the file named by VNBENCH_BAN_FILE); without it the test is skipped."""
import os
import re
from pathlib import Path

import pytest


def test_no_banned_strings():
    path = os.environ.get('VNBENCH_BAN_FILE')
    if not path:
        pytest.skip('VNBENCH_BAN_FILE not set (maintainers only)')
    ban = re.compile('|'.join(l.strip() for l in Path(path).read_text(encoding='utf-8').splitlines() if l.strip()))
    root = Path(__file__).resolve().parent.parent
    hits = [str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p.suffix in ('.py', '.md', '.toml', '.txt', '')
            and '.git' not in p.parts and '__pycache__' not in p.parts and ban.search(p.read_text(encoding='utf-8', errors='ignore'))]
    assert not hits, hits
