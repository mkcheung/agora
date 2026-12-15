"""Provenance formatting is deterministic; model prose and interior voices stay untouched."""
import pytest
from translation_strength import TranslationStrengthError,preserve_translation_labels,translate_with_strength_check

HEADER='[Source: James Iredell; Objection III]'
QUOTE="[Source quotation in James Iredell's text: Quoted in Objection III, paragraph 1 (edition-specific)]"
NOTE='[Note by James Iredell: Note 69 to Objection III, paragraph 5 (edition-specific)]'
ATTR='[Attribution: Authorship disputed; Ford credited George Clinton, which is unproven.]'

class Chain:
    def __init__(self,*replies):self.replies=iter(replies);self.calls=[]
    def invoke(self,request):self.calls.append(dict(request));return next(self.replies)

def test_missing_iredell_header_is_restored_without_another_call_or_prose_change():
    source=HEADER+'\n\n3. Original argument.\n\n'+NOTE+'\nIt seems as if this was a reason.'
    prose='3. Modern argument.\n\n'+NOTE+'\nIt seems this was a reason.'
    chain=Chain(prose)
    fixed=translate_with_strength_check(chain,source,source_has_notes=True)
    assert fixed==HEADER+'\n\n'+prose and len(chain.calls)==1
    assert chain.calls[0]['section_to_translate']==source

@pytest.mark.parametrize('kept',[(),(HEADER,),(ATTR,),(HEADER,ATTR)])
def test_only_missing_leading_metadata_is_restored_in_source_order(kept):
    source=HEADER+'\n'+ATTR+'\n\n'+QUOTE+'\nOriginal quotation.'
    body=QUOTE+'\nModern quotation.'
    supplied='\n'.join(kept)+ ('\n\n' if kept else '')+body
    expected=HEADER+'\n'+ATTR+'\n\n'+body
    assert preserve_translation_labels(source,supplied)==expected

@pytest.mark.parametrize('reply',[
    HEADER+'\n\nModern words without the quoted-speaker label.',
    '[Source: Another author; Another work]\n'+QUOTE+'\nModern words.',
    HEADER+'\n'+QUOTE.replace('James Iredell','George Mason')+'\nModern words.',
    HEADER+'\n'+QUOTE+'\n'+QUOTE+'\nModern words.',
    QUOTE+'\nModern words.\n'+HEADER,
    HEADER+'\n'+QUOTE+'\nModern words.\n[Note by incomplete',
])
def test_interior_or_conflicting_labels_fail_without_a_paid_retry(reply):
    source=HEADER+'\n\n'+QUOTE+'\nOriginal words.'
    chain=Chain(reply)
    with pytest.raises(TranslationStrengthError):translate_with_strength_check(chain,source)
    assert len(chain.calls)==1

def test_note_labels_cannot_be_dropped_or_reassigned():
    source=HEADER+'\n\nArgument.\n\n'+NOTE+'\nQualification.'
    with pytest.raises(TranslationStrengthError):preserve_translation_labels(source,'Modern argument.')
    with pytest.raises(TranslationStrengthError):preserve_translation_labels(source,NOTE.replace('69','70')+'\nQualification.')

def test_unlabelled_translation_and_exact_labelled_output_remain_byte_identical():
    assert preserve_translation_labels('Original prose.','  Modern prose.\n')=='  Modern prose.\n'
    source=HEADER+'\n\n'+QUOTE+'\nOriginal.'
    translated=HEADER+'\n\n'+QUOTE+'\n  Modern prose.\n'
    assert preserve_translation_labels(source,translated)==translated

def test_label_only_output_is_not_a_readable_translation():
    with pytest.raises(TranslationStrengthError,match='body'):
        preserve_translation_labels(HEADER+'\n\nArgument.',HEADER)

def test_two_source_units_cannot_be_repaired_as_one_header():
    source=HEADER+'\nFirst.\n[Source: Another author; Another unit]\nSecond.'
    with pytest.raises(TranslationStrengthError):preserve_translation_labels(source,'First.\nSecond.')

def test_editorial_brackets_inside_a_source_heading_are_preserved_completely():
    heading='[Source: James Winthrop; Agrippa XV [second printed XV]]'
    assert preserve_translation_labels(heading+'\n\nOriginal.','Modern.')==heading+'\n\nModern.'
    with pytest.raises(TranslationStrengthError):
        preserve_translation_labels(heading+'\n\nOriginal.',heading[:-1]+'\n\nModern.')

@pytest.mark.parametrize('translated',[
    'Modern opening.\n\n'+HEADER+'\n\n'+QUOTE+'\nModern quotation.',
    'Modern opening '+HEADER+'\n\n'+QUOTE+'\nModern quotation.',
    HEADER+'\n\nModern opening.\n'+ATTR+'\n\n'+QUOTE+'\nModern quotation.',
])
def test_complete_label_list_cannot_move_a_leading_header_after_prose(translated):
    source=HEADER+'\n'+(ATTR+'\n' if ATTR in translated else '')+'\n'+QUOTE+'\nOriginal.'
    with pytest.raises(TranslationStrengthError,match='leading position'):
        preserve_translation_labels(source,translated)

def test_markdown_around_correct_leading_metadata_does_not_change_model_prose():
    source=HEADER+'\n'+ATTR+'\n\nOriginal.'
    translated='**'+HEADER+'**\n\n__'+ATTR+'__\n\nModern prose.'
    assert preserve_translation_labels(source,translated)==translated

def test_metadata_cannot_supply_the_only_universal_strength_marker():
    heading='[Source: An author; Universally acknowledged]'
    source=heading+'\n\nIt is universally acknowledged that laws differ.'
    chain=Chain('It is generally acknowledged that laws differ.','Everyone acknowledges that laws differ.')
    assert translate_with_strength_check(chain,source)==heading+'\n\nEveryone acknowledges that laws differ.'
    assert len(chain.calls)==2

def test_universal_word_in_metadata_alone_does_not_trigger_a_fidelity_retry():
    heading='[Source: An author; Universally acknowledged]'
    chain=Chain('These laws differ.')
    assert translate_with_strength_check(chain,heading+'\n\nThe laws differ.')==heading+'\n\nThese laws differ.'
    assert len(chain.calls)==1

@pytest.mark.parametrize('heading',['[source: Another author; Another work]',
                                  '[Source : Another author; Another work]'])
def test_noncanonical_conflicting_header_cannot_be_hidden_beneath_a_restored_one(heading):
    with pytest.raises(TranslationStrengthError):
        preserve_translation_labels(HEADER+'\n\nOriginal.',heading+'\n\nModern prose.')
