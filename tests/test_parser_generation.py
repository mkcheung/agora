"""The corpus generation hashes every .py file of the parser package (decision D2 of PARSER_REFACTOR_PLAN.md)."""
import pytest

import ingest


def package(tmp_path):
    root = tmp_path / "parsers"
    (root / "profiles").mkdir(parents=True)
    (root / "__init__.py").write_text("from parsers.profiles import douglass\n")
    (root / "profiles" / "__init__.py").write_text("")
    (root / "profiles" / "douglass.py").write_text("DOUGLASS_SIGNATURES = {'FREDERICK DOUGLASS'}\n")
    return root


def test_the_same_files_give_the_same_generation(tmp_path):
    root = package(tmp_path)
    assert ingest.parser_fingerprint(root) == ingest.parser_fingerprint(root)


@pytest.mark.parametrize("name", ["__init__.py", "profiles/__init__.py", "profiles/douglass.py"])
def test_editing_any_parser_file_changes_the_generation(tmp_path, name):
    root = package(tmp_path)
    before = ingest.parser_fingerprint(root)
    path = root / name
    path.write_text(path.read_text() + "# one more line\n")
    assert ingest.parser_fingerprint(root) != before


@pytest.mark.parametrize("name", ["text.py", "profiles/walker.py", "profiles/family/ford.py"])
def test_adding_a_parser_file_changes_the_generation(tmp_path, name):
    root = package(tmp_path)
    before = ingest.parser_fingerprint(root)
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text("")
    assert ingest.parser_fingerprint(root) != before


def test_renaming_or_moving_bytes_between_files_changes_the_generation(tmp_path):
    root = package(tmp_path)
    before = ingest.parser_fingerprint(root)
    (root / "profiles" / "douglass.py").rename(root / "profiles" / "walker.py")
    assert ingest.parser_fingerprint(root) != before

    # Without length prefixes both would hash the byte stream "a.py1b.py2".
    one, two = tmp_path / "one" / "parsers", tmp_path / "two" / "parsers"
    one.mkdir(parents=True)
    (one / "a.py").write_text("1b.py2")
    two.mkdir(parents=True)
    (two / "a.py").write_text("1")
    (two / "b.py").write_text("2")
    assert ingest.parser_fingerprint(one) != ingest.parser_fingerprint(two)


def test_pycache_does_not_change_the_generation(tmp_path):
    root = package(tmp_path)
    before = ingest.parser_fingerprint(root)
    for cache in (root / "__pycache__", root / "profiles" / "__pycache__"):
        cache.mkdir()
        (cache / "douglass.cpython-312.pyc").write_bytes(b"\x00compiled")
        (cache / "stray.py").write_text("x = 1\n")
    assert ingest.parser_fingerprint(root) == before


def test_an_empty_parser_folder_is_refused(tmp_path):
    (tmp_path / "parsers").mkdir()
    with pytest.raises(ValueError, match="No parser source files"):
        ingest.parser_fingerprint(tmp_path / "parsers")


def test_the_manifest_hashes_the_real_parser_package():
    _, _, report = ingest.prepare_records(["pg71-images-3.epub"])
    assert (ingest.ROOT / "parsers" / "__init__.py").is_file()
    assert report["manifest"]["parser_sha256"] == ingest.parser_fingerprint(ingest.ROOT / "parsers")
    assert report["manifest"]["parser_sha256"] == ingest.parser_fingerprint()
