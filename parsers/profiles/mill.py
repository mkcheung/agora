"""Profile `mill`: its arms, moved verbatim from core.py and dispatch.py into the hooks HOOKS.md §6 assigns (R1–R4).
The dedication (before_excluded) sets heading 'DEDICATION' and keeps the paragraph as body text; legacy.py's
heading_block pops that heading at the next heading and deactivates (Courtney's introduction follows)."""


def before_excluded(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, reset = run.profile, run.state, run.context, run.reset
    if kind == 'body' and profile == 'mill' and upper.startswith('TO THE BELOVED AND DEPLORED MEMORY'):
        reset('chapter', 'chapter_title', 'heading', 'section', 'section_title')
        state['heading'] = 'DEDICATION'
        context['active'] = True


def note_text_early(element, profile, source_id, text):
    text = text.removeprefix(': ')
    return text
