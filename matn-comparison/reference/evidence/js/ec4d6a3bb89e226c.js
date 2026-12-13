function updateCardStatus(data) {
    var $badge = $('#cardStatusBadge');
    if (!$badge.length) return;

    if (!data) {
        $badge.removeClass('alert-success alert-warning alert-info')
              .addClass('alert-danger')
              .html('<i class="fa fa-times-circle"></i> <span>تعذر الاتصال بالخدمة</span>');
        return;
    }

    if (data.length === 0) {
        $badge.removeClass('alert-success alert-danger alert-info')
              .addClass('alert-warning')
              .html('<i class="fa fa-exclamation-triangle"></i> <span>لا يوجد قارئ متصل بالحاسوب</span>');
        return;
    }

    var selectedTerminalId = $('#terminalId').val();
    var selectedTerminalText = $('#terminalId option:selected').text() || '';

    if (selectedTerminalText.includes("C9002_PCSC") || selectedTerminalText.includes("C9002") || selectedTerminalText === "CARD READER C9002_PCSC 0") {
        $badge.removeClass('alert-warning alert-danger alert-success')
              .addClass('alert-info')
              .html('<i class="fa fa-info-circle"></i> <span>ماسح ضوئي CRT (ضع الوثيقة على سطح الماسح)</span>');
        return;
    }

    var isCardInserted = false;
    if (selectedTerminalId === 'auto' || !selectedTerminalId) {
        isCardInserted = data.some(function(t) { return t.hasCard === true; });
    } else {
        var selected = data.find(function(t) { return String(t.id) === String(selectedTerminalId); });
        isCardInserted = selected ? (selected.hasCard === true) : false;
    }

    if (isCardInserted) {
        $badge.removeClass('alert-warning alert-danger alert-info')
              .addClass('alert-success')
              .html('<i class="fa fa-check-circle text-success"></i> <strong class="text-success">البطاقة مدرجة وجاهزة للقراءة</strong>');
    } else {
        $badge.removeClass('alert-success alert-danger alert-info')
              .addClass('alert-warning')
              .html('<i class="fa fa-id-card-o"></i> <span>يرجى إدراج البطاقة في القارئ...</span>');
    }
}

function isNfcReader(item) {
    if (!item) return false;
    if (item.type === 'contactless') return true;
    var name = (item.name || '').toLowerCase();
    return /cl|contactless|picc|nfc|rfid/.test(name);
}

function populateTerminals(data) {
    if (!data || !Array.isArray(data)) return;
    var $select = $('#terminalId');
    if (!$select.length) return;

    var currentVal = $select.val();
    var currentOptions = $select.find("option:not(.static-option)").map(function() {
        return $(this).val() + ':' + $(this).text();
    }).get().join('|');

    var newOptions = data.map(function(item) {
        var cardTag = item.hasCard ? ' [بطاقة مدرجة ✓]' : '';
        return item.id + ':' + item.name + cardTag;
    }).join('|');

    if (currentOptions !== newOptions) {
        $select.find("option:not(.static-option)").remove();
        data.forEach(function (item) {
            var cardTag = item.hasCard ? ' [بطاقة مدرجة ✓]' : '';
            var option = $('<option>', {
                value: item.id,
                text: item.name + cardTag
            });
            $select.append(option);
        });
    }

    var hasValidSelection = currentVal && currentVal !== 'auto' && currentVal !== '' && $select.find('option[value="' + currentVal + '"]').length > 0;

    if (!hasValidSelection) {
        var best = data.find(function(t) { return t.hasCard === true; })
                || data.find(function(t) { return isNfcReader(t); })
                || data[0];

        if (best) {
            $select.val(best.id);
            $select.trigger('change');
        }
    } else {
        var currentSelected = data.find(function(t) { return String(t.id) === String(currentVal); });
        if (currentSelected && !currentSelected.hasCard) {
            var readerWithCard = data.find(function(t) { return t.hasCard === true; });
            if (readerWithCard) {
                $select.val(readerWithCard.id);
                $select.trigger('change');
            }
        }
    }
}

function checkServiceStatus() {
    $.get("http://localhost:8020/", function (data) {
        if (String(data).toLowerCase() === "true") {
            $('#serviceStatus').show();
            $('#serviceStatusText').html('<span class="alert alert-success">الخدمة متاحة</span>');
            $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step2.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
            $.getJSON("http://localhost:8020/rest/id/terminalList", function (data) {
                populateTerminals(data);
                updateCardStatus(data);
                if (data.length === 0) {
                    $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step2.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
                } else {
                    $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step3.png').attr('alt', 'Terminals Found').addClass('img-fluid mt-2');
                    $('#serviceStatusText').html('<span class="alert alert-success">حدد القارئ واملئ الاستمارة</span>');
                    //////////////////
                    dateOfBirth = $('#dateOfBirth').val();
                    dateOfExpiry = $('#dateOfExpiry').val();
                    documentNumber = $('#documentNumber').val();
                    terminalId = $('#terminalId').val();
                    if (!dateOfBirth || !dateOfExpiry || !documentNumber || !terminalId) {
                        $('#serviceStatusText').html('<div class="alert alert-danger">إختر القارئ واملأ جميع الحقول المطلوبة</div>');
                        $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step3.png').attr('alt', 'Terminals Found').addClass('img-fluid mt-2');
                        return;
                    } else {
                        $('#serviceStatusText').html('<div class="alert alert-success">جميع الحقول مكتملة</div>');
                        $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step4.png').attr('alt', 'Terminals Found').addClass('img-fluid mt-2');
                        $('#serviceStatusSubmit').prop('disabled', false);
                    }
                }
            }).fail(function (_, textStatus) {
                console.error("Error fetching terminal list:", textStatus);
                updateCardStatus(null);
            });
        } else {
            $('#serviceStatus').show();
            $('#serviceStatus').removeClass('text-success').addClass('text-danger');
            $('#serviceStatusText').html('<span class="alert alert-danger">الخدمة غير متاحة</span>');
            $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step1.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
            updateCardStatus(null);
        }
    }).fail(function (jqXHR, textStatus) {
        console.error("Error fetching service status:", textStatus);
        $('#serviceStatus').removeClass('text-success').addClass('text-danger');
        updateCardStatus(null);
        if (jqXHR.status === 0 && textStatus === 'error') {
            $('#serviceStatus').show();
            $('#serviceStatusText').html('<span class="alert alert-danger">تعذر الاتصال بخدمة قارئ البطاقات الذكية. يرجى التحقق من تشغيل الخدمة</span>');
            $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step1.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
        } else {
            $('#serviceStatus').show();
            $('#serviceStatusText').html('<span class="alert alert-danger">تعذر التحقق من حالة الخدمة</span>');
            $('#serviceStatusImg').attr('src', 'assets/img/dutieservice/dutieservice-step1.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
        }
    });
}

function fetchTerminals() {
    checkServiceStatus(); // Check service status before fetching terminals
    $.getJSON("http://localhost:8020/rest/id/terminalList", function (data) {
        populateTerminals(data);
        updateCardStatus(data);
    }).fail(function (_, textStatus) {
        console.error("Error fetching terminal list:", textStatus);
        updateCardStatus(null);
    });
}

$(document).ready(function() {
    $('#terminalId').on('change', function() {
        var terminalName = $(this).find('option:selected').text();
        if (terminalName.includes("C9002_PCSC") || terminalName === "CARD READER C9002_PCSC 0") {
            $('#DocumentType, #documentNumber, #dateOfBirth, #dateOfExpiry').closest('.form-group').hide();
        } else {
            $('#DocumentType, #documentNumber, #dateOfBirth, #dateOfExpiry').closest('.form-group').show();
        }
        checkServiceStatus();
    });

    $('#form_reader').submit(function(e) {
        e.preventDefault(); // Prevent default form submission
        
        // Get form values
        const terminalId = $('#terminalId').val();
        const documentType = $('#DocumentType').val();
        const documentNumber = $('#documentNumber').val();
        const isPresume = $('#dob_presume_reader').is(':checked');
        let dateOfBirth = $('#dateOfBirth').val() ? $('#dateOfBirth').val().trim() : '';
        if (dateOfBirth) {
            if (isPresume || /^\d{4}$/.test(dateOfBirth)) {
                const year4 = dateOfBirth.length === 4 ? dateOfBirth : dateOfBirth.slice(-4);
                dateOfBirth = `${year4.slice(-2)}<<<<`;
            } else if (dateOfBirth.includes('-') || dateOfBirth.includes('/')) {
                const parts = dateOfBirth.split(/[\/\-]/);
                if (parts.length === 3) {
                    let day = parts[0].toUpperCase().replace(/[xX]/g, '<');
                    let month = parts[1].toUpperCase().replace(/[xX]/g, '<');
                    const year = parts[2];
                    if (day === '00' || isPresume) day = '<<';
                    if (month === '00' || isPresume) month = '<<';
                    dateOfBirth = `${year.slice(-2)}${month}${day}`;
                }
            }
        }
        let dateOfExpiry = $('#dateOfExpiry').val();
        if (dateOfExpiry) {
            const parts = dateOfExpiry.split(/[\/\-]/);
            if (parts.length === 3) {
                const day = parts[0];
                const month = parts[1];
                const year = parts[2];
                dateOfExpiry = `${year.slice(-2)}${month}${day}`;
            }
        }
        
        // Construct the API URL
        let terminalIdParam = '';
        const terminalName = $('#terminalId option:selected').text();
        
        if (terminalName === "CARD READER C9002_PCSC 0" || terminalName.includes("C9002")) {
            // ----------------------------------------
            // CRT SPECIFIC SEQUENCE
            // ----------------------------------------
            $('#serviceStatus').remove();
            $('#result').show();
            $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step5.png').attr('alt', 'Reading').addClass('img-fluid mt-2');
            $('#resultText').html('<div class="alert alert-info text-center"><i class="fa fa-spinner fa-spin"></i> جاري التهيئة والقراءة من الماسح الضوئي CRT...</div>');
            
            // 1. Init reader
            $.post("http://localhost:8020/api/reader/init").always(function() {
                
                // 2. Read MRZ (Optical)
                $.get("http://localhost:8020/api/reader/read", function(crtData) {
                    
                    let mrzStr = crtData.mrzCode || '';
                    let docNum = '';
                    let dob = '';
                    let doe = '';
                    
                    if (mrzStr) {
                        mrzStr = mrzStr.replace(/\r?\n|\r/g, ""); // strip newlines if any
                        if (mrzStr.length === 88) { // TD3
                            docNum = mrzStr.substring(44, 53).replace(/</g, '');
                            dob = mrzStr.substring(57, 63);
                            doe = mrzStr.substring(65, 71);
                        } else if (mrzStr.length === 90) { // TD1
                            docNum = mrzStr.substring(5, 14).replace(/</g, '');
                            dob = mrzStr.substring(30, 36);
                            doe = mrzStr.substring(38, 44);
                        }
                    }
                    
                    if (!docNum && crtData.idNumber) docNum = crtData.idNumber;
                    if (!dob && crtData.birthDate) dob = crtData.birthDate;
                    if (!doe && crtData.expiryDate) doe = crtData.expiryDate;
                    
                    if (!docNum || !dob || !doe) {
                        $('#resultText').html('<div class="alert alert-danger">فشل استخراج بيانات MRZ من الماسح الضوئي.</div>');
                        $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png');
                        $.post("http://localhost:8020/api/reader/close");
                        return;
                    }
                    
                    $('#documentNumber').val(docNum);
                    let dobFormatted = dob;
                    if(dob.length === 6) {
                        let year = parseInt(dob.substring(0,2), 10);
                        let fullYear = (year > 50 ? '19' : '20') + dob.substring(0,2);
                        dobFormatted = dob.substring(4,6) + '-' + dob.substring(2,4) + '-' + fullYear;
                        $('#dateOfBirth').val(dobFormatted);
                    }
                    let doeFormatted = doe;
                    if(doe.length === 6) {
                        doeFormatted = doe.substring(4,6) + '-' + doe.substring(2,4) + '-20' + doe.substring(0,2);
                        $('#dateOfExpiry').val(doeFormatted);
                    }
                    
                    // 3. Capture images while CRT is still open
                    $('#resultText').html('<div class="alert alert-info text-center"><i class="fa fa-spinner fa-spin"></i> جاري التقاط الصور من الماسح...</div>');
                    $.get("http://localhost:8020/api/reader/acquire?imgSave=63", function(acquireData) {
                        
                        // 4. Close CRT reader so PCSC can access the chip
                        $.post("http://localhost:8020/api/reader/close").always(function() {
                            
                            // 5. Read Chip (PCSC)
                            $('#resultText').html('<div class="alert alert-info text-center"><i class="fa fa-spinner fa-spin"></i> جاري قراءة الشريحة الإلكترونية...</div>');
                            const chipUrl = `http://localhost:8020/rest/id/read?documentNumber=${encodeURIComponent(docNum)}&dateOfBirth=${encodeURIComponent(dob)}&dateOfExpiry=${encodeURIComponent(doe)}&terminalId=0`;
                            
                            // Slight delay to ensure the OS has released the hardware lock
                            setTimeout(function() {
                                $.get(chipUrl, function(chipData) {
                                    if (chipData && (chipData.error || chipData.status == '204')) {
                                        $('#resultText').html('<div class="alert alert-danger">فشل قراءة الشريحة: ' + (chipData.messages || 'Unknown error') + '</div>');
                                        return;
                                    }
                                    
                                    // Combine data
                                    chipData.mrz = mrzStr;
                                    chipData.images = acquireData;
                                    
                                    // 6. Save
                                    $('#resultText').html('<div class="alert alert-info text-center"><i class="fa fa-spinner fa-spin"></i> جاري الحفظ...</div>');
                                    const postData = { type: 'ID', data: JSON.stringify(chipData, null, 2) };
                                    $.post('/api/readbio.php', postData, function(response) {
                                        if (response && response.last_id) {
                                            window.location.href = `/persons?page=person&id=${response.last_id}`;
                                        } else {
                                            $('#resultText').html('<div class="alert alert-danger">حدث خطأ أثناء الحفظ في قاعدة البيانات</div>');
                                        }
                                    }).fail(function(xhr) {
                                        let err = 'فشل في الإتصال بالخادم الداخلي /api/readbio.php';
                                        if(xhr.responseJSON && xhr.responseJSON.status_message) err = xhr.responseJSON.status_message;
                                        $('#resultText').html('<div class="alert alert-danger">' + err + '</div>');
                                    });
                                    
                                }).fail(function(xhr) {
                                    let err = "فشل في القراءة من الشريحة الذكية.";
                                    if (xhr.responseText) {
                                        try {
                                            let js = JSON.parse(xhr.responseText);
                                            if (js.messages) err = js.messages;
                                        } catch(e) {}
                                    }
                                    $('#resultText').html('<div class="alert alert-danger">' + err + '</div>');
                                    $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png');
                                });
                            }, 1000); // 1 sec delay to unlock hardware
                            
                        });
                        
                    }).fail(function() {
                        $('#resultText').html('<div class="alert alert-danger">فشل في التقاط الصور</div>');
                        $.post("http://localhost:8020/api/reader/close");
                    });
                    
                }).fail(function(xhr) {
                    let err = "فشل في قراءة MRZ من الماسح الضوئي.";
                    $('#resultText').html('<div class="alert alert-danger">' + err + '</div>');
                    $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png');
                    $.post("http://localhost:8020/api/reader/close");
                });
            });
            
            return; // Exit here, do not run standard PCSC reader code!
        }
        
        // Construct the API URL for STANDARD PCSC Reader
        terminalIdParam = '';
        if (terminalId && terminalId !== 'auto') {
            terminalIdParam = `&terminalId=${encodeURIComponent(terminalId)}`;
        }
        let typeParam = '';
        if (documentType) {
            let mappedType = documentType;
            if (documentType === 'DL') {
                mappedType = 'edl';
            } else if (documentType === 'ID') {
                mappedType = 'passport';
            }
            typeParam = `&type=${encodeURIComponent(mappedType)}`;
        }
        // Build candidate list for DOB (in case of presumed DOB card variants)
        const dobCandidates = [dateOfBirth];
        if (isPresume || dateOfBirth.includes('<')) {
            const yy = dateOfBirth.substring(0, 2);
            if (!dobCandidates.includes(yy + '<<<<')) dobCandidates.push(yy + '<<<<');
            if (!dobCandidates.includes(yy + '0101')) dobCandidates.push(yy + '0101');
            if (!dobCandidates.includes(yy + '0000')) dobCandidates.push(yy + '0000');
        }

        $('#serviceStatus').remove();
        $('#result').show();
        $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step5.png').attr('alt', 'Terminals Found').addClass('img-fluid mt-2');
        $('#resultText').html('<span class="alert alert-success text-center"><i class="fa fa-spinner fa-spin"></i> جاري التحميل...</span>');

        function attemptRead(attemptIndex) {
            const currentDob = dobCandidates[attemptIndex];
            const currentApiUrl = `http://localhost:8020/rest/id/read?documentNumber=${encodeURIComponent(documentNumber)}&dateOfBirth=${encodeURIComponent(currentDob)}&dateOfExpiry=${encodeURIComponent(dateOfExpiry)}${terminalIdParam}${typeParam}`;

            $.ajax({ 
                url: currentApiUrl,
                type: 'GET',
                dataType: 'json',
                success: function(data) {
                    // If error returned from terminal service
                    if (data && (data.error || data.status == '204')) {
                        if (attemptIndex + 1 < dobCandidates.length) {
                            console.warn("Attempt with DOB " + currentDob + " failed, retrying with " + dobCandidates[attemptIndex + 1]);
                            attemptRead(attemptIndex + 1);
                            return;
                        }
                        let errorMsg = data.messages || 'Unknown card reader error';
                        if (data.error === 'common_license_noFound') {
                            errorMsg = 'لا توجد رخصة صالحة مرتبطة بخدمة قارئ البطاقات الذكية. يرجى الحصول على رخصة صالحة.';
                            fetchPublicKey();
                            fetchLicence();
                        } else if (data.error === 'unknown_card_type') {
                            errorMsg = 'تعذر تحديد نوع الوثيقة (جواز سفر أو رخصة سياقة إلكترونية). يرجى التأكد من وضعها بشكل صحيح.';
                        }
                        $('#resultText').html('<div class="alert alert-danger">' + errorMsg + '</div>');
                        $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png').attr('alt', 'Error').addClass('img-fluid mt-2');
                        return;
                    }

                    // Display the result with pretty-printed JSON
                    const postData = {
                        type: documentType || 'ID', // Send the actual selected document type
                        data: JSON.stringify(data, null, 2) || '{}' // Provide a default empty object if 'data' is missing
                    };
                    $.post('/api/readbio.php', postData, function(response) {
                        console.log('Data successfully posted to /api/readbio.php:', response);
                        if (response && response.last_id) {
                            window.location.href = `/persons?page=person&id=${response.last_id}`;
                        } else {
                            console.error('last_id not found in the response:', response);
                        }
                    }).fail(function(error) {
                        console.error('Error posting data to /api/readbio.php:', error);
                        let errorMsg = 'حدث خطأ أثناء معالجة البيانات على الخادم.';
                        if (error.responseJSON && error.responseJSON.status_message) {
                            errorMsg = error.responseJSON.status_message;
                        } else if (error.responseText) {
                            try {
                                const resObj = JSON.parse(error.responseText);
                                if (resObj && resObj.status_message) {
                                    errorMsg = resObj.status_message;
                                }
                            } catch (e) {}
                        }
                        $('#resultText').html('<div class="alert alert-danger">' + errorMsg + '</div>');
                        $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png').attr('alt', 'Error').addClass('img-fluid mt-2');
                    });
                },
                error: function(xhr, status, error) {
                    if (attemptIndex + 1 < dobCandidates.length) {
                        console.warn("Attempt with DOB " + currentDob + " errored, retrying with " + dobCandidates[attemptIndex + 1]);
                        attemptRead(attemptIndex + 1);
                        return;
                    }
                    let errorMsg = 'Error: ' + error;
                    if (xhr.responseText) {
                        try {
                            const json = JSON.parse(xhr.responseText);
                            errorMsg = json.messages;
                            if (json.status == '204') {
                                errorMsg = json.messages;
                                if(json.error == 'common_license_noFound') {
                                    errorMsg = 'لا توجد رخصة صالحة مرتبطة بخدمة قارئ البطاقات الذكية. يرجى الحصول على رخصة صالحة.';
                                    fetchPublicKey();
                                    fetchLicence();
                                }
                            }
                        } catch (e) {}
                    }
                    $('#resultText').html('<div class="alert alert-danger">' + errorMsg + '</div>');
                    $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step0.png').attr('alt', 'No Terminals Found').addClass('img-fluid mt-2');
                }
            });
        }

        attemptRead(0);
    });
});


function fetchPublicKey() {
    // 1. fetch Public Key fom server http://localhost:8020/fetchPublicKey
    $.get("http://localhost:8020/fetchPublicKey", function (data) {
        return true;
    }).fail(function (jqXHR, textStatus) {
        console.error("Error fetching public key:", textStatus);
        return false;
    });
}

function fetchLicence() {
    $.confirm({
        title: 'تفعيل الرخصة',
        content: '' +
            '<form action="" class="formName">' +
            '<div class="form-group">' +
            '<label>يرجى ادخال رقم الهاتف المرتبط برخصة إستخدام الخدمة</label>' +
            '<input type="text" placeholder="رقم الهاتف" class="name form-control" required />' +
            '</div>' +
            '</form>',
        buttons: {
            formSubmit: {
                text: 'تأكيد',
                btnClass: 'btn-blue',
                action: function () {
                    var variableName = this.$content.find('.name').val();
                    if (!variableName) {
                        $.alert('رقم الهاتف مطلوب');
                        return false;
                    }
                    
                    // 2. fetch Licence from server http://localhost:8020/getLicence?clientId=*********
                    var url = "http://localhost:8020/getLicence?clientId=" + encodeURIComponent(variableName);
                    $.get(url, function (data) {
                        try {
                            const json = JSON.parse(data);
                            console.log(json.error);
                        } catch (e) {
                            // If not JSON, just log the raw data
                            $.alert("تم الحصول على الرخصة بنجاح");
                            $('#resultText').html('<div class="alert alert-success">تم الحصول على الرخصة بنجاح</div>');
                            $('#resultImg').attr('src', 'assets/img/dutieservice/dutieservice-step7.png').attr('alt', 'Success').addClass('img-fluid mt-2');
                            $('#serviceStatusSubmit').click();
                        }
                    }).fail(function (jqXHR, textStatus) {
                        console.error("Error fetching licence:", textStatus);
                        $.alert('تعذر جلب الرخصة');
                    });
                }
            },
            cancel: {
                text: 'إلغاء',
                action: function () {
                    // close
                }
            },
        },
        onContentReady: function () {
            // bind to events
            var jc = this;
            this.$content.find('form').on('submit', function (e) {
                // if the user submits the form by pressing enter in the field.
                e.preventDefault();
                jc.$$formSubmit.trigger('click'); // reference the button and click it
            });
        }
    });

    return true;
}


function fetchCurrentLicence() {
    $.get("http://localhost:8020/getCurrentLicence", function (data) {
        let json;
        try {
            json = typeof data === "object" ? data : JSON.parse(data);
        } catch (e) {
            $.alert("تعذر قراءة بيانات الرخصة: البيانات غير صالحة.");
            return;
        }
        let features = '';
        if (json.features) {
            features = Object.entries(json.features)
                .map(([key, value]) => `${key}: ${value ? 'مفعل' : 'غير مفعل'}`)
                .join('<br>');
        }
        // Helper function to format date to dd-mm-yyyy
        function formatDate(dateStr) {
            if (!dateStr) return '';
            // Try to parse ISO or yyyy-mm-dd
            const d = new Date(dateStr);
            if (!isNaN(d)) {
            const day = String(d.getDate()).padStart(2, '0');
            const month = String(d.getMonth() + 1).padStart(2, '0');
            const year = d.getFullYear();
            return `${day}-${month}-${year}`;
            }
            // If not a valid date, return as is
            return dateStr;
        }

        const message = 
            `<strong>الرخصة الحالية:</strong><br>` +
            `رقم الرخصة: ${json.license_id || ''}<br>` +
            `رقم العميل: ${json.client_id || ''}<br>` +
            `تاريخ الإصدار: ${formatDate(json.issued_at) || ''}<br>` +
            `تاريخ الانتهاء: ${formatDate(json.expires_at) || ''}<br>` +
            `<strong>الميزات:</strong><br>${features}`;
        $.alert({
            title: 'معلومات الرخصة',
            content: message,
            rtl: true
        });
    }).fail(function (textStatus) {
        $.alert("تعذر جلب الرخصة الحالية: " + textStatus);
    });
}



// Call the function on page load
$(document).ready(function() {
    if ($('#form_reader').length || (window.location.pathname === '/persons' && (new URLSearchParams(window.location.search).get('page') === 'person' || !new URLSearchParams(window.location.search).get('page')))) {

        fetchTerminals();
        setInterval(checkServiceStatus, 1000);
        
        $('#mrzInput').on('input', function() {
            let lines = $(this).val().split('\n').map(l => l.trim()).filter(l => l.length > 0);
            if (lines.length >= 2) {
                let mrzStr = lines.join('');
                let docNum = '';
                let dob = '';
                let doe = '';
                
                // TD3 (Passport) - 2 lines of 44 chars
                if (lines[0].length === 44 && lines[1].length === 44) {
                    docNum = lines[1].substring(0, 9).replace(/</g, '');
                    dob = lines[1].substring(13, 19);
                    doe = lines[1].substring(21, 27);
                }
                // TD1 (ID Card) - 3 lines of 30 chars
                else if (lines.length === 3 && lines[0].length === 30) {
                    docNum = lines[0].substring(5, 14).replace(/</g, '');
                    dob = lines[1].substring(0, 6);
                    doe = lines[1].substring(8, 14);
                }
                
                if(docNum) $('#documentNumber').val(docNum);
                
                if(dob && dob.match(/^\d{6}$/)) {
                    let year = parseInt(dob.substring(0,2), 10);
                    let fullYear = (year > 50 ? '19' : '20') + dob.substring(0,2);
                    $('#dateOfBirth').val(dob.substring(4,6) + '-' + dob.substring(2,4) + '-' + fullYear);
                }
                
                if(doe && doe.match(/^\d{6}$/)) {
                    $('#dateOfExpiry').val(doe.substring(4,6) + '-' + doe.substring(2,4) + '-20' + doe.substring(0,2));
                }
            }
        });
    }
});