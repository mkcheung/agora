"""Profile `thoreau`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4)."""


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper == 'ON THE DUTY OF CIVIL DISOBEDIENCE':
        division()
    elif not context['active']:
        return
    elif upper == 'BY HENRY DAVID THOREAU' or upper.startswith('1849, ORIGINAL TITLE'):
        pass  # byline, and a note added by Gutenberg
    else:
        raise ValueError(f'Unrecognised Thoreau heading: {text}')
