"""Profile `hobbes`: its arms, moved verbatim from core.py into the hooks HOOKS.md §6 assigns (R1–R4). Its heading-
path arms stay in legacy.py (HOOKS.md D6)."""


def before_excluded(run, kind, element, raw, upper, href, position, last_doc):
    profile, state, context, exclude, reset = run.profile, run.state, run.context, run.exclude, run.reset
    if kind == 'body' and profile == 'hobbes' and upper.startswith('TO MY MOST HONOR’D FRIEND'):
        reset('part', 'chapter', 'chapter_title', 'heading', 'section', 'section_title')
        state['heading'] = 'THE EPISTLE DEDICATORY'
        context['active'] = True
        exclude('dedication address', href, position, raw)
        return True
