////// ACTA
$(document).on('click', '.btn-generate-summary', function (e) {
    e.preventDefault();
    $("#global_loading").show();
    var $btn = $(this);
    var actId = $btn.data('acte_id');
    var $ta = $('#summary_' + actId);
    $btn.prop('disabled', true);
    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 1,
            act_id: actId
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            $ta.val(res.summary);
        } else if (typeof res === 'object' && res.error) {
            // server returned an error message
            alert(resz.error + ' ' + res.details);
            console.error('Server error response:', res);
        } else if (typeof res === 'string') {
            $ta.val(res);
        } else {
            alert('فشل توليد الملخص: استجابة غير متوقعة');
            console.error('Unexpected response from acta.php', res);
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        // Build a detailed error message to help debugging connection / server issues
        var details = [];
        try {
            details.push('HTTP status: ' + jqXHR.status + ' ' + jqXHR.statusText);
            details.push('textStatus: ' + textStatus);
            if (errorThrown) details.push('errorThrown: ' + errorThrown);
            // try to surface any JSON error returned by server
            if (jqXHR.responseJSON && jqXHR.responseJSON.error) {
                details.push('server error: ' + jqXHR.responseJSON.error);
            } else if (jqXHR.responseText) {
                // limit length to avoid huge alerts
                var txt = jqXHR.responseText;
                if (txt.length > 1000) txt = txt.substr(0, 1000) + '...';
                details.push('responseText: ' + txt);
            }
        } catch (ex) {
            details.push('error building details: ' + ex.message);
        }
        var msg = 'تعذر الاتصال بالخادم.\nالتفاصيل:\n' + details.join('\n');
        alert(msg);
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
    });
    $("#global_loading").hide();
});

$(document).on('click', '.btn-enhance-text', function (e) {
    e.preventDefault();
    $("#global_loading").show();
    var $btn = $(this);
    var fileid = $btn.data('fileid');
    var $ta = $('.ocr_text');
    $btn.prop('disabled', true);
    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 2,
            fileid: fileid
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            $ta.val(res.summary);
        } else if (typeof res === 'object' && res.error) {
            // server returned an error message
            alert(res.error + ' ' + res.details);
            console.error('Server error response:', res);
        } else if (typeof res === 'string') {
            $ta.val(res);
        } else {
            alert('فشل توليد النص المحسن: استجابة غير متوقعة');
            console.error('Unexpected response from acta.php', res);
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        // Build a detailed error message to help debugging connection / server issues
        var details = [];
        try {
            details.push('HTTP status: ' + jqXHR.status + ' ' + jqXHR.statusText);
            details.push('textStatus: ' + textStatus);
            if (errorThrown) details.push('errorThrown: ' + errorThrown);
            // try to surface any JSON error returned by server
            if (jqXHR.responseJSON && jqXHR.responseJSON.error) {
                details.push('server error: ' + jqXHR.responseJSON.error);
            } else if (jqXHR.responseText) {
                // limit length to avoid huge alerts
                var txt = jqXHR.responseText;
                if (txt.length > 1000) txt = txt.substr(0, 1000) + '...';
                details.push('responseText: ' + txt);
            }
        } catch (ex) {
            details.push('error building details: ' + ex.message);
        }
        var msg = 'تعذر الاتصال بالخادم.\nالتفاصيل:\n' + details.join('\n');
        alert(msg);
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
    });
    $("#global_loading").hide();
});

$(document).on('click', '.btn-ai-rename', function (e) {
    e.preventDefault();
    $("#global_loading").show();
    var $btn = $(this);
    var fileid = $btn.data('fileid');
    var $input = $('#file_name2');
    
    if (!fileid) {
        alert("يرجى تحديد ملف أولاً");
        $("#global_loading").hide();
        return;
    }

    $btn.prop('disabled', true);
    var originalText = $btn.html();
    $btn.html('<i class="fa fa-spinner fa-spin"></i> جاري الاقتراح...');

    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 5,
            fileid: fileid
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            // Remove any potential quotes around the suggested name
            var cleanName = res.summary.replace(/^["']|["']$/g, '');
            $input.val(cleanName);
        } else if (typeof res === 'object' && res.error) {
            alert(res.error + ' ' + res.details);
            console.error('Server error response:', res);
        } else if (typeof res === 'string') {
            $input.val(res);
        } else {
            alert('فشل اقتراح الإسم: استجابة غير متوقعة');
            console.error('Unexpected response from acta.php', res);
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        alert('تعذر الاتصال بالخادم لاقتراح الإسم.');
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
        $btn.html(originalText);
        $("#global_loading").hide();
    });
});
function updateMarkdownEditorContent(text) {
    if (typeof easymde !== 'undefined' && easymde && typeof easymde.value === 'function') {
        easymde.value(text);
    } else if (window.easymde && typeof window.easymde.value === 'function') {
        window.easymde.value(text);
    }
    var $ta = $('#markdown-editor');
    if ($ta.length) {
        $ta.val(text);
        if (typeof $ta.markdown === 'function') {
            try {
                $ta.markdown({
                    textarea_name: "acte_v4",
                    text: text
                });
            } catch(e) {}
        }
    }
}

$(document).on('click', '.btn-prepare-modele', function (e) {
    e.preventDefault();
    $("#global_loading").show();
    var $btn = $(this);
    var modeleid = $btn.data('modeleid');
    var $ta = $('#markdown-editor');
    $btn.prop('disabled', true);
    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 3,
            modeleid: modeleid
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            updateMarkdownEditorContent(res.summary);
        } else if (typeof res === 'object' && res.error) {
            // server returned an error message
            alert(res.error + ' ' + res.details);
            console.error('Server error response:', res);
        } else if (typeof res === 'string') {
            updateMarkdownEditorContent(res);
        } else {
            alert('فشل توليد النص المحسن: استجابة غير متوقعة');
            console.error('Unexpected response from acta.php', res);
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        // Build a detailed error message to help debugging connection / server issues
        var details = [];
        try {
            details.push('HTTP status: ' + jqXHR.status + ' ' + jqXHR.statusText);
            details.push('textStatus: ' + textStatus);
            if (errorThrown) details.push('errorThrown: ' + errorThrown);
            // try to surface any JSON error returned by server
            if (jqXHR.responseJSON && jqXHR.responseJSON.error) {
                details.push('server error: ' + jqXHR.responseJSON.error);
            } else if (jqXHR.responseText) {
                // limit length to avoid huge alerts
                var txt = jqXHR.responseText;
                if (txt.length > 1000) txt = txt.substr(0, 1000) + '...';
                details.push('responseText: ' + txt);
            }
        } catch (ex) {
            details.push('error building details: ' + ex.message);
        }
        var msg = 'تعذر الاتصال بالخادم.\nالتفاصيل:\n' + details.join('\n');
        alert(msg);
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
    });
    $("#global_loading").hide();
});
$(document).on('click', '.btn-situation-fiscale', function (e) {
    e.preventDefault();
    
    var $btn = $(this);
    var act_id = $("#modal_situation_fiscale_id").val();
    var $ta = $('#markdown-editor');
    $("#global_loading").show();
    $btn.prop('disabled', true);
    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 4,
            act_id: act_id
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            var summaryData = typeof res.summary === 'string' ? JSON.parse(res.summary) : res.summary;
            
            // Populate the 9 modernized administrative fields (Série H 59)
            if (summaryData.asl_milkiya !== undefined) $('#asl_milkiya').val(summaryData.asl_milkiya);
            if (summaryData.date_iktissab !== undefined) $('#date_iktissab').val(summaryData.date_iktissab);
            if (summaryData.prix_iktissab !== undefined) $('#prix_iktissab').val(summaryData.prix_iktissab);
            if (summaryData.date_tasjil_origine !== undefined) $('#date_tasjil_origine').val(summaryData.date_tasjil_origine);
            if (summaryData.objet_transaction !== undefined) $('#objet_transaction').val(summaryData.objet_transaction);
            if (summaryData.adresse_exacte !== undefined) $('#adresse_exacte').val(summaryData.adresse_exacte);
            if (summaryData.identite_vendeur !== undefined) $('#identite_vendeur').val(summaryData.identite_vendeur);
            if (summaryData.identite_acheteur !== undefined) $('#identite_acheteur').val(summaryData.identite_acheteur);
            if (summaryData.prix_vente !== undefined) $('#prix_vente').val(summaryData.prix_vente);
            if (summaryData.khoms_value !== undefined) $('#khoms_value').val(summaryData.khoms_value);

            // Populate legacy template paragraphs
            if (summaryData.fiscal_par1 !== undefined) $('#fiscal_par1').val(summaryData.fiscal_par1);
            if (summaryData.fiscal_par2 !== undefined) $('#fiscal_par2').val(summaryData.fiscal_par2);
            if (summaryData.fiscal_par3 !== undefined) $('#fiscal_par3').val(summaryData.fiscal_par3);
            if (summaryData.fiscal_par4 !== undefined) $('#fiscal_par4').val(summaryData.fiscal_par4);
            if (summaryData.fiscal_par5 !== undefined) $('#fiscal_par5').val(summaryData.fiscal_par5);
        } else if (typeof res === 'object' && res.error) {
            // server returned an error message
            alert(res.error + ' ' + res.details);
            console.error('Server error response:', res);
        } else if (typeof res === 'string') {
            $ta.val(res);
        } else {
            alert('فشل توليد النص المحسن: استجابة غير متوقعة');
            console.error('Unexpected response from acta.php', res);
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        // Build a detailed error message to help debugging connection / server issues
        var details = [];
        try {
            details.push('HTTP status: ' + jqXHR.status + ' ' + jqXHR.statusText);
            details.push('textStatus: ' + textStatus);
            if (errorThrown) details.push('errorThrown: ' + errorThrown);
            // try to surface any JSON error returned by server
            if (jqXHR.responseJSON && jqXHR.responseJSON.error) {
                details.push('server error: ' + jqXHR.responseJSON.error);
            } else if (jqXHR.responseText) {
                // limit length to avoid huge alerts
                var txt = jqXHR.responseText;
                if (txt.length > 1000) txt = txt.substr(0, 1000) + '...';
                details.push('responseText: ' + txt);
            }
        } catch (ex) {
            details.push('error building details: ' + ex.message);
        }
        var msg = 'تعذر الاتصال بالخادم.\nالتفاصيل:\n' + details.join('\n');
        alert(msg);
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
    });
    $("#global_loading").hide();
});

$(document).on('click', '#btn-submit-ai-enhance', function (e) {
    e.preventDefault();
    var $btn = $(this);
    var depotacte_id = $('#boal_depotacte_id').val() || $('#ai_enhance_draft_id').val() || $('#draft_id_global').val();
    
    // Collect options
    var options = {
        fix_errors: $('input[name="ai_opt_fix_errors"]').is(':checked') ? 1 : 0,
        rtl: $('input[name="ai_opt_rtl"]').is(':checked') ? 1 : 0,
        clean_symbols: $('input[name="ai_opt_clean_symbols"]').is(':checked') ? 1 : 0,
        use_analysis: $('input[name="ai_opt_use_analysis"]').is(':checked') ? 1 : 0,
        custom_instructions: $('#ai_custom_instructions').val()
    };

    $btn.prop('disabled', true);
    var originalText = $btn.html();
    $btn.html('<i class="fa fa-spinner fa-spin"></i> جاري التحسين...');
    $("#global_loading").show();

    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 7,
            depotacte_id: depotacte_id,
            ai_options: options
        },
        dataType: 'json'
    }).done(function (res) {
        var summary = '';
        if (res && res.summary !== undefined) {
            summary = res.summary;
        } else if (typeof res === 'string') {
            summary = res;
        } else if (typeof res === 'object' && res.error) {
            alert(res.error + (res.details ? ' ' + res.details : ''));
            return;
        }

        if (summary) {
            updateMarkdownEditorContent(summary);
            $('#ai_enhance_modal').modal('hide');
            alert('تم جلب النص المحسن بنجاح. يرجى مراجعته ثم الضغط على "حفظ".');
        } else {
            alert('فشل توليد النص المحسن: استجابة غير متوقعة');
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        alert('تعذر الاتصال بالخادم لتحسين النص.');
    }).always(function () {
        $btn.prop('disabled', false);
        $btn.html(originalText);
        $("#global_loading").hide();
    });
});

$(document).on('click', '.btn-ai-analyze-all', function (e) {
    e.preventDefault();
    $("#global_loading").show();
    var $btn = $(this);
    var depotacte_id = $('#boal_depotacte_id').val() || $('#ai_enhance_draft_id').val() || $('#draft_id_global').val();
    
    if (!depotacte_id) {
        alert("خطأ: لم يتم التعرف على رقم الملف.");
        $("#global_loading").hide();
        return;
    }

    $btn.prop('disabled', true);
    var originalText = $btn.html();
    $btn.html('<i class="fa fa-spinner fa-spin"></i> جاري التحليل الشامل...');

    $.ajax({
        url: 'ajax/acta.php',
        type: 'POST',
        data: {
            prompt_id: 6,
            depotacte_id: depotacte_id
        },
        dataType: 'json'
    }).done(function (res) {
        if (res && res.summary !== undefined) {
            // Show result on modal
            if (typeof marked !== 'undefined') {
                $('#ai_analyze_result').html(marked.parse(res.summary));
            } else {
                $('#ai_analyze_result').text(res.summary);
            }
            $('#aiAnalyzeModal').modal('show');
            // Remove the view button if it wasn't there (we just created it in the modal)
            if ($('#btn-view-ai-analyze').length === 0) {
                $('.btn-ai-analyze-all').after(' <button type="button" class="btn btn-default btn-block" data-toggle="modal" data-target="#aiAnalyzeModal" id="btn-view-ai-analyze" style="margin-top: 10px;"><i class="fa fa-eye"></i> عرض نتيجة التحليل</button>');
            }
        } else if (typeof res === 'object' && res.error) {
            alert(res.error + (res.details ? ' ' + res.details : ''));
        } else if (typeof res === 'string') {
            $('#ai_analyze_result').text(res);
            $('#aiAnalyzeModal').modal('show');
        } else {
            alert('فشل التحليل: استجابة غير متوقعة');
        }
    }).fail(function (jqXHR, textStatus, errorThrown) {
        var details = [];
        try {
            details.push('HTTP status: ' + jqXHR.status + ' ' + jqXHR.statusText);
            details.push('textStatus: ' + textStatus);
            if (errorThrown) details.push('errorThrown: ' + errorThrown);
            if (jqXHR.responseText) {
                var txt = jqXHR.responseText;
                if (txt.length > 1000) txt = txt.substr(0, 1000) + '...';
                details.push('responseText: ' + txt);
            }
        } catch (ex) {
            details.push('error building details: ' + ex.message);
        }
        var msg = 'تعذر الاتصال بالخادم.\nالتفاصيل:\n' + details.join('\n');
        alert(msg);
        console.error('AJAX request failed', jqXHR, textStatus, errorThrown);
    }).always(function () {
        $btn.prop('disabled', false);
        $btn.html(originalText);
        $("#global_loading").hide();
    });
});

// BOAL Generation handlers
$(document).on('click', '#btn-generate-boal, #btn-generate-boal-inline', function (e) {
    e.preventDefault();
    var $btn = $(this);
    var depotacte_id = $('#boal_depotacte_id').val() || $('#ai_enhance_draft_id').val() || $('#draft_id_global').val();
    
    // Attempt to get depotacte_id from URL if not found
    if (!depotacte_id) {
        var urlParams = new URLSearchParams(window.location.search);
        depotacte_id = urlParams.get('depot') || urlParams.get('id');
    }

    if (!depotacte_id) {
        alert('لم يتم العثور على رقم الملف');
        return;
    }

    $btn.prop('disabled', true);
    var originalText = $btn.html();
    $btn.html('<i class="fa fa-spinner fa-spin"></i> جاري استخراج البيانات...');
    $("#global_loading").show();

    $.post('ajax/acta.php', {
        action: 'generate-boal',
        depotacte_id: depotacte_id
    }, function (response) {
        try {
            var data = typeof response === 'string' ? JSON.parse(response) : response;
            if (data.success && data.boal_fr && data.boal_ar) {
                $('#boal_text_fr').val(data.boal_fr);
                $('#boal_text_ar').val(data.boal_ar);
                if ($('#boal_review_modal').length > 0) { $('#boal_review_modal').modal('show'); }
            } else {
                alert('فشل توليد الإعلان: ' + (data.error || 'خطأ غير معروف'));
            }
        } catch (e) {
            console.error('Parsing error:', e, response);
            alert('حدث خطأ أثناء معالجة الاستجابة من الخادم.');
        }
    }).fail(function () {
        alert('تعذر الاتصال بالخادم.');
    }).always(function () {
        $btn.prop('disabled', false);
        $btn.html(originalText);
        $("#global_loading").hide();
    });
});

