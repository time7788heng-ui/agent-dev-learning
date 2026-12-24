from pathlib import Path
from typing import Optional, Tuple

WORKSPACE = (Path(__file__).resolve().parent.parent / "workspace").resolve()


def _first_heading(readme_path: Path) -> Optional[str]:
    if not readme_path.exists():
        return None
    for line in readme_path.read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if s.startswith("#"):
            return s
    return None


def check_acceptance(task: str) -> Tuple[bool, str]:
    readme = WORKSPACE / "README.md"
    output = WORKSPACE / "output.txt"

    expected = _first_heading(readme)
    if expected is None:
        return False, "README.md 中未找到标题"

    if not output.exists():
        return False, "output.txt 不存在"

    actual = output.read_text(encoding="utf-8-sig").strip()
    if not actual:
        return False, "output.txt 为空"

    if not actual.startswith("#"):
        return False, "output.txt 不以标题开头"

    if actual != expected:
        return False, f"标题不匹配: expected={expected!r}, actual={actual!r}"

    return True, "验收通过：output.txt 与 README 第一个标题一致"