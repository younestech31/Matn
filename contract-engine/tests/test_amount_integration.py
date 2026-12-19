import pytest
from ce import letters
from ce.export import docx_text
from ce.service import EngineError


def test_draft_filtered_amount_preview_docx_and_frozen(demo):
    eng, depot, _ = demo
    md = "# الثمن\nالمبلغ [الثمن] وبالحروف [الثمن|amount_letters] و[الثمن|amount_letters]."
    eng.start_draft(depot, markdown=md)
    assert [v['name'] for v in eng.brouillon_view(depot)['variables']] == ['الثمن']
    eng.set_variable(depot, 'الثمن', '1,000.75', vtype='amount')
    words = letters.amount_to_words('1000.75')
    assert eng._clauses_for(depot)[0]['body'].count(words) == 2
    payload, _ = eng.render_preview(depot, mode='working')
    text = "\n".join(docx_text(payload))
    assert '1,000.75' in text and words in text
    eng.download_working_copy(depot)
    fingerprint = eng.working_copy_status(depot)['fingerprint']
    eng.set_variable(depot, 'الثمن', '0.50')
    assert eng.working_copy_status(depot)['stale']
    assert eng.working_copy_status(depot)['fingerprint'] != fingerprint
    assert letters.amount_to_words('0.50') in eng._clauses_for(depot)[0]['body']
    assert eng.brouillon_view(depot)['variables'][0]['value'] == '0.50'
    eng.set_variable(depot, 'الثمن', '0.001')
    assert eng.validate_variables(depot)['errors'][0]['reason'] == 'amount-precision'
    assert eng.lifecycle_context(depot)
    assert eng.brouillon_view(depot)['variables'][0]['value'] == '0.001'
    eng.set_variable(depot, 'الثمن', '0.50')
    eng.download_working_copy(depot)
    eng.approve(depot)
    with pytest.raises(EngineError, match='مقفولة'):
        eng.set_variable(depot, 'الثمن', '1.50')
    assert eng.brouillon_view(depot)['variables'][0]['value'] == '0.50'
