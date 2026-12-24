"""Profile: one profile's hooks (HOOKS.md §4, §5). A hook left None has not moved yet: core runs
today's inline code at that point. PASS is what a value hook returns when it made no decision."""

from collections.abc import Callable
from dataclasses import dataclass


class _Pass:
    """The type of PASS. None and "" are real decisions in places (Equiano's own verse is None)."""

    __slots__ = ()

    def __repr__(self):
        return "PASS"


PASS = _Pass()


@dataclass(frozen=True, slots=True)
class Profile:
    name: str | None
    # parse_epub (core.py), in loop order
    init_state: Callable | None = None           # E1  action
    prepare: Callable | None = None              # E2  action
    before_excluded: Callable | None = None      # E3  skip
    text_line: Callable | None = None            # E4  skip
    heading_block: Callable | None = None        # E5  always continue (the 5 legacy profiles)
    after_heading: Callable | None = None        # E6  skip
    before_g8_body: Callable | None = None       # E7  skip
    after_inactive: Callable | None = None       # E8  skip or retarget
    before_foot_notes: Callable | None = None    # E9  skip
    before_section: Callable | None = None       # E10 skip
    section_line: Callable | None = None         # E11 skip
    after_doc: Callable | None = None            # E12 action
    note_fallback_owner: Callable | None = None  # E13 transform
    note_meta: Callable | None = None            # E14 action
    note_label: Callable | None = None           # E15 value
    finish: Callable | None = None               # E16 action
    # profile_heading (dispatch.py)
    heading_first: Callable | None = None        # H1  stop
    heading_text: Callable | None = None         # H2  transform
    heading: Callable | None = None              # H3  chain
    # g8_heading, g8_body (dispatch.py)
    g8_heading: Callable | None = None           # G1  chain
    g8_body: Callable | None = None              # G2  chain + value
    # new_text (dispatch.py)
    text_whole: Callable | None = None           # T1  value
    text_element: Callable | None = None         # T2  transform
    text_pre: Callable | None = None             # T3  value
    text_br: Callable | None = None              # T4  value
    text_inline: Callable | None = None          # T5  value
    text_after: Callable | None = None           # T6  transform
    # block_voice (dispatch.py)
    voice: Callable | None = None                # V1  value
    voice_late: Callable | None = None           # V2  value
    # note_text (dispatch.py)
    note_text_early: Callable | None = None      # N1  transform
    note_text_late: Callable | None = None       # N2  transform
    # attribution_locator_note (dispatch.py)
    locator_note: Callable | None = None         # A1  value
