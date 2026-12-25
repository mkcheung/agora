"""REGISTRY: profile name -> Profile (HOOKS.md §4). A profile whose module has not moved yet has no
hooks. Montesquieu is listed for completeness: parse_epub routes it by its OLL edition first."""

from ..legacy import heading_block
from . import (
    beccaria,
    bill_of_rights,
    briggs,
    burke,
    clarkson,
    clifford,
    constitution,
    critique,
    douglass,
    equiano,
    essay,
    federalist,
    fuller,
    grimke,
    groundwork,
    hobbes,
    hume,
    james,
    lapsley,
    mill,
    milton,
    novanglus,
    paine,
    rousseau,
    smith,
    spinoza,
    taylor_mill,
    thoreau,
    tms,
    voltaire,
    walker,
    wollstonecraft,
)
from .base import Profile

REGISTRY = {
    "treatise": Profile("treatise", heading_block=heading_block),
    "essay": Profile("essay", heading_block=heading_block, init_state=essay.init_state, section_line=essay.section_line),
    "hobbes": Profile("hobbes", heading_block=heading_block, before_excluded=hobbes.before_excluded),
    "mill": Profile("mill", heading_block=heading_block, before_excluded=mill.before_excluded, note_text_early=mill.note_text_early),
    "burke": Profile("burke", heading_block=heading_block, init_state=burke.init_state, before_section=burke.before_section),
    "smith": Profile("smith", heading=smith.heading),
    "wollstonecraft": Profile("wollstonecraft", before_foot_notes=wollstonecraft.before_foot_notes, heading=wollstonecraft.heading, text_after=wollstonecraft.text_after),
    "critique": Profile("critique", before_section=critique.before_section, heading=critique.heading),
    "groundwork": Profile("groundwork", before_foot_notes=groundwork.before_foot_notes, heading=groundwork.heading, text_after=groundwork.text_after),
    "hume": Profile("hume", before_section=hume.before_section, note_fallback_owner=hume.note_fallback_owner, heading=hume.heading, text_after=hume.text_after, note_text_late=hume.note_text_late),
    "spinoza": Profile("spinoza", before_section=spinoza.before_section, after_doc=spinoza.after_doc, heading=spinoza.heading, text_after=spinoza.text_after),
    "rousseau": Profile("rousseau", heading=rousseau.heading),
    "voltaire": Profile("voltaire", text_line=voltaire.text_line, heading_text=voltaire.heading_text, heading=voltaire.heading, text_after=voltaire.text_after),
    "paine": Profile("paine", after_heading=paine.after_heading, before_section=paine.before_section, heading=paine.heading, text_after=paine.text_after),
    "tms": Profile("tms", text_line=tms.text_line, heading=tms.heading),
    "beccaria": Profile("beccaria", heading=beccaria.heading),
    "douglass": Profile("douglass", before_excluded=douglass.before_excluded, before_section=douglass.before_section, note_label=douglass.note_label, heading=douglass.heading, text_whole=douglass.text_whole),
    "equiano": Profile("equiano", init_state=equiano.init_state, before_excluded=equiano.before_excluded, text_line=equiano.text_line, after_inactive=equiano.after_inactive, heading=equiano.heading, voice=equiano.voice),
    "walker": Profile("walker", before_excluded=walker.before_excluded, after_inactive=walker.after_inactive, heading_first=walker.heading_first, heading=walker.heading, text_element=walker.text_element, voice=walker.voice),
    "clarkson": Profile("clarkson", prepare=clarkson.prepare, after_heading=clarkson.after_heading, heading=clarkson.heading, text_br=clarkson.text_br),
    "milton": Profile("milton", after_heading=milton.after_heading, heading=milton.heading, voice=milton.voice),
    "thoreau": Profile("thoreau", heading=thoreau.heading),
    "grimke": Profile("grimke", after_inactive=grimke.after_inactive, heading=grimke.heading, text_inline=grimke.text_inline, voice=grimke.voice),
    "fuller": Profile("fuller", after_inactive=fuller.after_inactive, heading=fuller.heading, text_pre=fuller.text_pre, text_inline=fuller.text_inline, voice_late=fuller.voice_late),
    "taylor_mill": Profile("taylor_mill", after_inactive=taylor_mill.after_inactive, heading=taylor_mill.heading, voice=taylor_mill.voice),
    "clifford": Profile("clifford", before_section=clifford.before_section, heading=clifford.heading),
    "james": Profile("james", text_line=james.text_line, after_heading=james.after_heading, heading=james.heading),
    "constitution": Profile("constitution", g8_heading=constitution.g8_heading, g8_body=constitution.g8_body),
    "bill_of_rights": Profile("bill_of_rights", g8_heading=bill_of_rights.g8_heading),
    "federalist": Profile("federalist", before_g8_body=federalist.before_g8_body, after_doc=federalist.after_doc, note_label=federalist.note_label, finish=federalist.finish, g8_heading=federalist.g8_heading, g8_body=federalist.g8_body, text_after=federalist.text_after, note_text_late=federalist.note_text_late, locator_note=federalist.locator_note),
    "novanglus": Profile("novanglus", after_heading=novanglus.after_heading, finish=novanglus.finish, g8_heading=novanglus.g8_heading, g8_body=novanglus.g8_body),
    "briggs": Profile("briggs", text_line=briggs.text_line, g8_heading=briggs.g8_heading, text_after=briggs.text_after),
    "lapsley": Profile("lapsley", g8_heading=lapsley.g8_heading, g8_body=lapsley.g8_body),
    "ford_essays": Profile("ford_essays"),
    "ford_pamphlets": Profile("ford_pamphlets"),
    "montesquieu": Profile("montesquieu"),
}
NO_HOOKS = Profile(None)


def hooks_for(profile):
    """The hooks of `profile`; NO_HOOKS for any other value, so a public dispatcher called with an
    unknown profile falls through exactly as before. An unhashable profile (a list, a set) gets
    NO_HOOKS too: the dispatchers only compared it with == or tested it against sets, which do not
    raise for a set, so a lookup error here would be new behaviour."""
    try:
        return REGISTRY.get(profile, NO_HOOKS)
    except TypeError:
        return NO_HOOKS
