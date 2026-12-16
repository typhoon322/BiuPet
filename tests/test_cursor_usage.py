import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
from cursor_usage import read_cursor_usage_text

def test_read_usage_returns_str_or_none():
    val = read_cursor_usage_text()
    assert val is None or isinstance(val, str)