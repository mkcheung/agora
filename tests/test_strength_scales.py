import re
from pathlib import Path

import strength_scales
from strength_scales import LADDER_SHA, stronger, words


def test_a_stronger_word_than_the_evidence_is_found():
    assert "'all'" in stronger("All growers expect frost.", "Some growers expect frost.")
    assert "'always'" in stronger("Growers always expect frost.", "Growers often expect frost.")


def test_the_same_strength_or_no_ladder_word_finds_nothing():
    assert stronger("Some growers expect frost.", "Some growers expect frost.") is None
    assert stronger("Growers expect frost.", "Growers expect frost.") is None


def test_words_the_claim_puts_in_quotation_marks_are_not_its_own():
    assert words('He says "all" growers do.', "claim") == []
    assert stronger('Thorn calls it "always true".', "some say it is often true") is None


def test_the_hash_names_this_file():
    assert re.fullmatch(r"[0-9a-f]{12}", LADDER_SHA)


def test_the_module_has_no_integrity_import():
    source = Path(strength_scales.__file__).read_text()
    assert not re.search(r"^\s*(?:from|import)\s+integrity\b", source, re.MULTILINE)
