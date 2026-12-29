"""스크립트로 실행할 때 __main__ 블록 뒤에 정의된 함수는 NameError(2026-12-07 style_lint.verdict_words 사고)."""
import ast
from pathlib import Path

H = Path(__file__).resolve().parent.parent


def test_no_defs_after_main():
    bad = []
    for f in H.glob("*.py"):
        body = ast.parse(f.read_text(encoding="utf-8-sig")).body
        main = next((i for i, n in enumerate(body) if isinstance(n, ast.If) and "__main__" in ast.unparse(n.test)), None)
        if main is not None:
            bad += [f"{f.name}:{n.name}" for n in body[main + 1:] if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    assert bad == []


def test_modules_import_what_they_use():
    """verify_numbers.py가 json을 import하지 않고 써서 filled_values.json이 있을 때만 죽었다(2026-12-07)."""
    import ast
    from pathlib import Path
    bad = []
    for f in Path(__file__).resolve().parent.parent.glob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8-sig"))
        bound = {a.asname or a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        used = {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
        bad += [f"{f.name}: {m}" for m in ("json", "re", "np", "pd", "sys", "os") if m in used and m not in bound]
    assert not bad, bad
