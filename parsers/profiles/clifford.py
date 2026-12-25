"""Profile `clifford`: its arms, moved verbatim from core.py/dispatch.py into the hooks HOOKS.md §6 assigns
(R1–R4). Also its own definitions from common.py: CLIFFORD_RUN_INS, CLIFFORD_WORKS."""


# G7. Clifford's volume (Humboldt Library No. 55, New York, 1884) reprints four essays; each is its
# own work, as in Rousseau's volume. The publisher's catalogue, contents and advertisements are not selected.
CLIFFORD_WORKS = {
    "I. ON THE SCIENTIFIC BASIS OF MORALS.": ("scientific_basis_of_morals", "On the Scientific Basis of Morals"),
    "II. RIGHT AND WRONG:": ("right_and_wrong", "Right and Wrong: The Scientific Ground of Their Distinction"),
    "III. THE ETHICS OF BELIEF.": ("ethics_of_belief", "The Ethics of Belief"),
    "IV. THE ETHICS OF RELIGION.": ("ethics_of_religion", "The Ethics of Religion"),
}

# Clifford's section titles run into the first paragraph of their section ("The Tribal Self.—A ...").
# The three numbered ones are the parts of The Ethics of Belief.
CLIFFORD_RUN_INS = ("The Tribal Self", "Approbation and Conscience", "Right and Responsibility",
                    "The Categorical Imperative", "Ethics are based on Uniformity", "The Final Standard",
                    "I. The Duty of Inquiry", "II. The Weight of Authority", "III. The Limits of Inference")


def before_section(run, kind, element, raw, upper, href, position, last_doc):
    profile, state = run.profile, run.state
    if profile == 'clifford' and (run_in := next((t for t in CLIFFORD_RUN_INS if raw.startswith(t + '.—')), None)):
        state['part'] = run_in  # the paragraph keeps its printed run-in title


def heading(element, state, context, text, upper, chapter, clear, division):
    if upper in CLIFFORD_WORKS:
        division()
        work_key, work_title = CLIFFORD_WORKS[upper]
        state.update(work=work_title, work_id=state['source_id'] + ':' + work_key)
    elif not context['active']:
        return  # the title pages and the publisher's catalogue
    elif upper.startswith('THE SCIENTIFIC GROUND OF THEIR DISTINCTION'):
        pass  # Right and Wrong's subtitle
    elif upper == 'CONTENTS.':
        context['active'] = False  # the contents, advertisements and colophon follow the essays
    else:
        raise ValueError(f'Unrecognised Clifford heading: {text}')
