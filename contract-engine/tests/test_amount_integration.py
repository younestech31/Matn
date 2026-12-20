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
    words = letters.amount_to_words('1000.75', with_numbers=True)
    assert words == "ألف دينار جزائري وخمسة وسبعون سنتيم (1,000.75 دج)"
    assert eng._clauses_for(depot)[0]['body'].count(words) == 2
    payload, _ = eng.render_preview(depot, mode='working')
    text = "\n".join(docx_text(payload))
    assert '1,000.75' in text and words in text
    eng.download_working_copy(depot)
    fingerprint = eng.working_copy_status(depot)['fingerprint']
    eng.set_variable(depot, 'الثمن', '0.50')
    assert eng.working_copy_status(depot)['stale']
    assert eng.working_copy_status(depot)['fingerprint'] != fingerprint
    assert letters.amount_to_words('0.50', with_numbers=True) in eng._clauses_for(depot)[0]['body']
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


def test_date_and_area_filters_render_words_with_digits_and_gate_text_variables(demo):
    """فلاتر التفقيط في نص البند تعطي «كلمات + (أرقام)» وتُفحص حتى لنوع text."""
    eng, depot, _ = demo
    md = ("# البيان\nبتاريخ [التاريخ|date_letters] بمساحة [المساحة|area_letters] "
          "وعدد [العدد|number_letters] ومبلغ [الثمن|amount_letters].")
    eng.start_draft(depot, markdown=md)
    eng.set_variable(depot, 'التاريخ', '04/03/2026', vtype='date_letters')
    eng.set_variable(depot, 'المساحة', '132.46', vtype='text')
    eng.set_variable(depot, 'العدد', '125', vtype='text')
    eng.set_variable(depot, 'الثمن', '1,5', vtype='text')
    assert eng.validate_variables(depot)['ok'] is True
    body = eng._clauses_for(depot)[0]['body']
    assert body.count("الرابع مارس عام ألفان وستة وعشرون (2026-03-04)") == 1
    assert body.count("مائة واثنان وثلاثون متر مربع وستة وأربعون ديسيمتر مربع (132.46 م²)") == 1
    assert body.count("مائة وخمسة وعشرون (125)") == 1
    assert body.count("دينار جزائري واحد وخمسون سنتيم (1.5 دج)") == 1

    eng.set_variable(depot, 'التاريخ', '32/13/2026', vtype='text')
    eng.set_variable(depot, 'المساحة', '1.001', vtype='text')
    eng.set_variable(depot, 'العدد', '1.5', vtype='text')
    eng.set_variable(depot, 'الثمن', '0.001', vtype='text')
    reasons = {e['name']: e['reason'] for e in eng.validate_variables(depot)['errors']}
    assert reasons == {
        'التاريخ': 'date-filter', 'المساحة': 'area-filter',
        'العدد': 'number-filter', 'الثمن': 'amount-filter',
    }
