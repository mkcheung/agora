"""Block identity and locators, shared by the Gutenberg and OLL paths.
Moved verbatim from parsers/__init__.py."""

import hashlib

from .works import LOCATOR_FORMATS

# Owner metadata that describes the owner block itself, so a note must not inherit it.
BLOCK_ONLY_METADATA = {"block_id", "source_href", "source_block", "source_anchor",
                       "content_type", "literary_form", "voice"}


def locator(meta, paragraph):
    labels = [fmt.format(meta[key]) for key, fmt in LOCATOR_FORMATS.items() if key in meta]
    return ", ".join(labels + [f"paragraph {paragraph} (edition-specific)"])


def block_metadata(meta, href, position, content_type, anchor=None):
    """A copy of ``meta`` stamped with the block's identity (work, XHTML file and position)."""
    digest = hashlib.sha256(f"{meta['work_id']}:{href}:{position}".encode()).hexdigest()[:20]
    stamped = dict(meta, block_id=meta["work_id"] + ":" + digest, source_href=href,
                   source_block=position, content_type=content_type)
    if anchor:
        stamped["source_anchor"] = anchor
    return stamped
