/**
 * Real-Time Client Screening Listener for Blacklist Compliance (Law 05-01 / CTRF)
 * Automatically attaches to party input fields (c_1, c_2, depot_c1, depot_c2)
 * and shows instant visual alerts when a blacklisted name is typed.
 */
window.addEventListener('load', function() {
    var $ = window.jQuery;
    if (!$) return;

    var debounceTimers = {};

    function checkFieldBlacklist($input) {
        var inputId = $input.attr('id') || $input.attr('name') || 'field_' + Math.random();
        var val = $.trim($input.val());

        // Remove existing alert container for this field
        $input.closest('.form-group').find('.compliance-blacklist-alert').remove();

        if (val.length < 3) return;

        clearTimeout(debounceTimers[inputId]);
        debounceTimers[inputId] = setTimeout(function() {
            $.ajax({
                url: '/ajax/compliance_quick_check.php',
                type: 'GET',
                data: { q: val },
                dataType: 'json',
                success: function(res) {
                    $input.closest('.form-group').find('.compliance-blacklist-alert').remove();
                    if (res && res.is_blacklisted && res.match) {
                        var source = res.match.source || 'القائمة السوداء';
                        var reason = res.match.reason || 'مدرج ضمن قوائم الحظر والامتثال';
                        var matchedTerm = res.match.full_name || val;

                        var alertHtml = '<div class="compliance-blacklist-alert alert alert-danger" style="margin-top: 6px; margin-bottom: 2px; padding: 7px 12px; font-size: 12px; border-radius: 4px; border: 1px solid #ebccd1; background-color: #f2dede; color: #a94442;">' +
                            '<i class="fa fa-user-secret" style="font-size: 14px; margin-left: 6px;"></i> ' +
                            '<strong>تنبيه امتثال ومكافحة تبييض الأموال:</strong> ' +
                            'الاسم المدخل يطابق اسماً مدرجاً في ' + $('<div>').text(source).html() + ' (' + $('<div>').text(matchedTerm).html() + ') — ' +
                            '<em>السبب: ' + $('<div>').text(reason).html() + '</em>' +
                            '</div>';

                        var $container = $input.closest('.input-group');
                        if ($container.length) {
                            $container.after(alertHtml);
                        } else {
                            $input.after(alertHtml);
                        }
                    }
                }
            });
        }, 350);
    }

    // Bind to target party inputs across all notarial forms
    var targetSelectors = '#c_1, #c_2, #depot_c1, #depot_c2, input[name="c_1"], input[name="c_2"], input[name="depot_c1"], input[name="depot_c2"]';

    $(document).on('input keyup change', targetSelectors, function() {
        checkFieldBlacklist($(this));
    });

    // Check prefilled inputs on page load
    $(targetSelectors).each(function() {
        if ($.trim($(this).val()).length >= 3) {
            checkFieldBlacklist($(this));
        }
    });
});

