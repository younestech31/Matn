function loadlist(selobj, url, nameattr, valueattr) {
    $(selobj).empty();
    $.getJSON(url, {}, function(data) {
        $.each(data, function(i, obj) {
            $(selobj).append($('<option></option>').val(obj[valueattr]).html(obj[nameattr]));
        });
        $(selobj).trigger('change');
    });
}

function makeFileList(num) {
    var input = document.getElementById("filesToUpload" + num);
    var ul = document.getElementById("fileList" + num);
    while (ul.hasChildNodes()) {
        ul.removeChild(ul.firstChild);
    }
    for (var i = 0; i < input.files.length; i++) {
        var li = document.createElement("li");
        li.innerHTML = input.files[i].name;
        ul.appendChild(li);
    }
    if (!ul.hasChildNodes()) {
        var li = document.createElement("li");
        li.innerHTML = 'No Files Selected';
        ul.appendChild(li);
    }
}

function update_archive_list(id) {
    $.ajax({
        url: "ajax/get_archive_list.php?acte_id=" + id,
        cache: false
    })
    .done(function(html) {
        $('#fondsDossier_' + id).html(html);
        $('.openfilpbook').each(function() {
            test = $(this).data('attachement');
            flipp(this, test);
        });
    });
}

jQuery.fn.extend({
    insertAtCaret: function(myValue) {
        return this.each(function(i) {
            if (document.selection) {
                this.focus();
                sel = document.selection.createRange();
                sel.text = myValue;
                this.focus();
            } else if (this.selectionStart || this.selectionStart == '0') {
                var startPos = this.selectionStart;
                var endPos = this.selectionEnd;
                var scrollTop = this.scrollTop;
                this.value = this.value.substring(0, startPos) + myValue + this.value.substring(endPos, this.value.length);
                this.focus();
                this.selectionStart = startPos + myValue.length;
                this.selectionEnd = startPos + myValue.length;
                this.scrollTop = scrollTop;
            } else {
                this.value += myValue;
                this.focus();
            }
        });
    }
});

var getUrlParameter = function getUrlParameter(sParam) {
    var sPageURL = window.location.search.substring(1),
        sURLVariables = sPageURL.split('&'),
        sParameterName,
        i;

    for (i = 0; i < sURLVariables.length; i++) {
        sParameterName = sURLVariables[i].split('=');
        if (sParameterName[0] === sParam) {
            return sParameterName[1] === undefined ? true : decodeURIComponent(sParameterName[1]);
        }
    }
    return false;
};

$(document).on('click', '.toggle-password', function() {
    $(this).toggleClass("fa-eye fa-eye-slash");
    var selector = $(this).attr("toggle");
    var input;
    if (selector && $(selector).length > 0) {
        input = $(selector);
    } else {
        input = $(this).closest('.input-group').find('input');
    }

    if (input.attr("type") == "password") {
        input.attr("type", "text");
    } else {
        input.attr("type", "password");
    }
});

// Global AI Loading Effect and Inline Panels
$(document).ready(function() {
    // Remove legacy modal to avoid ID collisions on editor page
    if ($('#inline_situation_fiscale_panel').length > 0) {
        $('#modal_situation_fiscale').remove();
    }

    var aiActiveRequest = false;

    $(document).on('click', '.btn-ai', function() {
        if ($(this).attr('data-toggle') === 'modal') {
            return;
        }

        if ($('#global_loading_overlay').length === 0) {
            var overlayHtml =
                '<div id="global_loading_overlay" style="position: fixed; top: 0; left: 0; width: 100%; height: 100%; ' +
                'background: rgba(0, 0, 0, 0.55); z-index: 999999; display: flex; align-items: center; justify-content: center;">' +
                '  <div class="panel" style="width: 360px; margin: 0; text-align: center; box-shadow: 0 8px 30px rgba(0,0,0,0.5); border-radius: 4px; overflow: hidden; border: none;">' +
                '    <div class="panel-heading" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border: none; padding: 12px 15px;">' +
                '      <h3 class="panel-title" style="font-weight: bold; color: #ffffff; margin: 0; direction: rtl;"><i class="fa fa-magic"></i> ACTA - المساعد الذكي</h3>' +
                '    </div>' +
                '    <div class="panel-body" style="padding: 30px; background: #ffffff;">' +
                '      <i class="fa fa-circle-o-notch fa-spin fa-3x" style="margin-bottom: 20px; color: #764ba2;"></i>' +
                '      <h4 style="font-weight: bold; margin-top: 0; margin-bottom: 10px; direction: rtl; color: #333333;">جاري معالجة طلب المساعد الذكي...</h4>' +
                '      <p class="text-muted" style="margin: 0; font-size: 12px; direction: rtl;">يرجى الانتظار وعدم إغلاق الصفحة.</p>' +
                '    </div>' +
                '  </div>' +
                '</div>';
            $('body').append(overlayHtml);
        } else {
            $('#global_loading_overlay').show();
        }

        aiActiveRequest = true;
    });

    $(document).ajaxStop(function() {
        if (aiActiveRequest) {
            $("#global_loading_overlay").hide();
            aiActiveRequest = false;
        }
    });

    // Intercept modal trigger to toggle inline side-by-side columns instead of popup modal
    $(document).on('click', '[data-target="#modal_situation_fiscale"]', function(e) {
        if ($('#inline_situation_fiscale_panel').length > 0) {
            e.preventDefault();
            e.stopPropagation();

            if (document.activeElement) {
                document.activeElement.blur();
            }

            if ($('#download_elkatib_v4').length > 0) {
                $('#download_elkatib_v4').modal('hide');
            }

            if ($('#boal_column').is(':visible')) {
                $('#boal_column').hide();
            }

            var $editorCol = $('#editor_column');
            var $fiscalCol = $('#fiscal_column');
            var $sidebarCol = $('#sidebar_column');

            if ($editorCol.length > 0 && $sidebarCol.length > 0 && $fiscalCol.length > 0) {
                if ($editorCol.hasClass('col-md-8')) {
                    $editorCol.removeClass('col-md-8').addClass('col-md-6');
                    $sidebarCol.removeClass('col-md-4').addClass('col-md-2');
                    $fiscalCol.removeClass('col-md-4').addClass('col-md-4');
                } else if ($editorCol.hasClass('col-lg-9')) {
                    $editorCol.removeClass('col-lg-9').addClass('col-lg-6');
                    $sidebarCol.removeClass('col-lg-3').addClass('col-lg-2');
                    $fiscalCol.removeClass('col-lg-4').addClass('col-lg-4');
                }

                $fiscalCol.slideDown(400, function() {
                    $('html, body').animate({
                        scrollTop: $("#inline_situation_fiscale_panel").offset().top - 20
                    }, 500);
                });
            }
        }
    });

    // Close inline form and restore columns back to normal widths
    $(document).on('click', '#btn-close-inline-fiscale', function(e) {
        e.preventDefault();
        var $editorCol = $('#editor_column');
        var $fiscalCol = $('#fiscal_column');
        var $sidebarCol = $('#sidebar_column');

        if ($editorCol.length > 0 && $sidebarCol.length > 0 && $fiscalCol.length > 0) {
            $fiscalCol.slideUp(400, function() {
                if ($editorCol.hasClass('col-md-6')) {
                    $editorCol.removeClass('col-md-6').addClass('col-md-8');
                    $sidebarCol.removeClass('col-md-2').addClass('col-md-4');
                } else if ($editorCol.hasClass('col-lg-6')) {
                    $editorCol.removeClass('col-lg-6').addClass('col-lg-9');
                    $sidebarCol.removeClass('col-lg-2').addClass('col-lg-3');
                }
            });
        }
    });

    // Intercept BOAL trigger to toggle inline side-by-side columns instead of popup modal
    $(document).on('click', '[data-target="#modal_boal"]', function(e) {
        if ($('#inline_boal_panel').length > 0) {
            e.preventDefault();
            e.stopPropagation();

            if (document.activeElement) {
                document.activeElement.blur();
            }

            if ($('#download_elkatib_v4').length > 0) {
                $('#download_elkatib_v4').modal('hide');
            }

            if ($('#fiscal_column').is(':visible')) {
                $('#fiscal_column').hide();
            }

            var $editorCol = $('#editor_column');
            var $boalCol = $('#boal_column');
            var $sidebarCol = $('#sidebar_column');

            if ($editorCol.length > 0 && $sidebarCol.length > 0 && $boalCol.length > 0) {
                if ($editorCol.hasClass('col-md-8')) {
                    $editorCol.removeClass('col-md-8').addClass('col-md-6');
                    $sidebarCol.removeClass('col-md-4').addClass('col-md-2');
                    $boalCol.removeClass('col-md-4').addClass('col-md-4');
                } else if ($editorCol.hasClass('col-lg-9')) {
                    $editorCol.removeClass('col-lg-9').addClass('col-lg-6');
                    $sidebarCol.removeClass('col-lg-3').addClass('col-lg-2');
                    $boalCol.removeClass('col-lg-4').addClass('col-lg-4');
                }

                $boalCol.slideDown(400, function() {
                    $('html, body').animate({
                        scrollTop: $("#inline_boal_panel").offset().top - 20
                    }, 500);
                });
            }
        }
    });

    // Close inline BOAL form and restore columns back to normal widths
    $(document).on('click', '#btn-close-inline-boal', function(e) {
        e.preventDefault();
        var $editorCol = $('#editor_column');
        var $boalCol = $('#boal_column');
        var $sidebarCol = $('#sidebar_column');

        if ($editorCol.length > 0 && $sidebarCol.length > 0 && $boalCol.length > 0) {
            $boalCol.slideUp(400, function() {
                if ($editorCol.hasClass('col-md-6')) {
                    $editorCol.removeClass('col-md-6').addClass('col-md-8');
                    $sidebarCol.removeClass('col-md-2').addClass('col-md-4');
                } else if ($editorCol.hasClass('col-lg-6')) {
                    $editorCol.removeClass('col-lg-6').addClass('col-lg-9');
                    $sidebarCol.removeClass('col-lg-2').addClass('col-lg-3');
                }
            });
        }
    });

    // Inline Save button for Situation Fiscale Form
    $(document).on('click', '#btn-save-fiscal-only', function(e) {
        e.preventDefault();
        var $btn = $(this);
        var $form = $btn.closest('form');
        var url = $form.attr('action');
        var data = $form.serialize() + '&ajax_save=1';

        $("#global_loading_overlay").show();
        $btn.prop('disabled', true);

        $.ajax({
            url: url,
            type: 'POST',
            data: data,
            dataType: 'json'
        }).done(function(res) {
            if (res && res.status === 'success') {
                if (typeof $.gritter !== 'undefined') {
                    $.gritter.add({
                        title: 'تم حفظ البيانات بنجاح',
                        text: 'تم حفظ تفاصيل الوضعية الجبائية في قاعدة البيانات.',
                        class_name: 'gritter-success',
                        time: 4000
                    });
                } else {
                    alert('تم حفظ البيانات بنجاح.');
                }
            } else {
                alert('فشل حفظ البيانات: ' + (res.message || 'خطأ غير معروف'));
            }
        }).fail(function(jqXHR, textStatus, errorThrown) {
            alert('فشل حفظ البيانات: تعذر الاتصال بالخادم.');
        }).always(function() {
            $("#global_loading_overlay").hide();
            $btn.prop('disabled', false);
        });
    });

    // Inline Save button for BOAL Form
    $(document).on('click', '#btn-save-boal-only', function(e) {
        e.preventDefault();
        var $btn = $(this);
        var $form = $btn.closest('form');
        var url = $form.attr('action');
        var data = $form.serialize() + '&ajax_save=1';

        $("#global_loading_overlay").show();
        $btn.prop('disabled', true);

        $.ajax({
            url: url,
            type: 'POST',
            data: data,
            dataType: 'json'
        }).done(function(res) {
            if (res && res.status === 'success') {
                if (typeof $.gritter !== 'undefined') {
                    $.gritter.add({
                        title: 'تم حفظ البيانات بنجاح',
                        text: 'تم حفظ تفاصيل إعلان BOAL في قاعدة البيانات.',
                        class_name: 'gritter-success',
                        time: 4000
                    });
                } else {
                    alert('تم حفظ البيانات بنجاح.');
                }
            } else {
                alert('فشل حفظ البيانات: ' + (res.message || 'خطأ غير معروف'));
            }
        }).fail(function(jqXHR, textStatus, errorThrown) {
            alert('فشل حفظ البيانات: تعذر الاتصال بالخادم.');
        }).always(function() {
            $("#global_loading_overlay").hide();
            $btn.prop('disabled', false);
        });
    });

    // Open Situation Fiscale in ActaOffice live editor
    $(document).on('click', '#btn-open-fiscal-actaoffice, #btn-modal-open-fiscal-actaoffice', function(e) {
        e.preventDefault();
        var $btn = $(this);
        var $form = $btn.closest('form');
        var url = $form.attr('action');
        var act_id = $form.find('#modal_situation_fiscale_id').val() || $form.find('input[name="modal_situation_fiscale_id"]').val() || $form.find('input[name="depotacte_id"]').val() || 0;
        var data = $form.serialize() + '&ajax_generate_docx=1';

        $("#global_loading_overlay").show();
        $btn.prop('disabled', true);

        $.ajax({
            url: url,
            type: 'POST',
            data: data,
            dataType: 'json'
        }).done(function(res) {
            if (res && res.status === 'success') {
                var fileName = res.file_name || ('draft_' + act_id + '_fiscale.docx');
                var oolink = '/file_elkatib/onlyoffice_frame.php?id=' + act_id + '&document=fiscale&file=' + encodeURIComponent(fileName);

                $('#onlyoffice_modal_title').text('الوضعية الجبائية - ActaOffice');
                $('#onlyoffice_save_status_badge').hide();
                $('#onlyoffice_modal_frame').attr('src', oolink);

                if ($('#modal_situation_fiscale').hasClass('in') || $('#modal_situation_fiscale').is(':visible')) {
                    $('#modal_situation_fiscale').modal('hide');
                    $('#modal_situation_fiscale').one('hidden.bs.modal', function () {
                        $('#onlyofficelocalviewer').modal('show');
                    });
                } else if ($('#download_elkatib_v4').hasClass('in') || $('#download_elkatib_v4').is(':visible')) {
                    $('#download_elkatib_v4').modal('hide');
                    $('#download_elkatib_v4').one('hidden.bs.modal', function () {
                        $('#onlyofficelocalviewer').modal('show');
                    });
                } else {
                    $('#onlyofficelocalviewer').modal('show');
                }
            } else {
                alert('فشل تجهيز ملف الوضعية الجبائية: ' + (res.message || 'خطأ غير معروف'));
            }
        }).fail(function(jqXHR, textStatus, errorThrown) {
            alert('فشل تجهيز ملف الوضعية الجبائية: تعذر الاتصال بالخادم.');
        }).always(function() {
            $("#global_loading_overlay").hide();
            $btn.prop('disabled', false);
        });
    });
});
