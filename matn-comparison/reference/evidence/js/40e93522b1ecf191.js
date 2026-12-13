window.URL = window.URL || window.webkitURL;

document.addEventListener('DOMContentLoaded', function () {
    var th_container = document.getElementById("th_container"),
        btn_scan = document.getElementById("btn-scan"),
        download_app = document.getElementById("download-app"),
        btn_upload = document.getElementById("btn-upload"),
        btn_merge = document.getElementById("btn-merge");

    var i = 0;
    var uploading = false;
    var wsImpl = window.WebSocket || window.MozWebSocket;
    
    // Unsaved changes warning
    window.onbeforeunload = function() {
        if (document.querySelectorAll("img.th_img").length > 0 && !uploading) {
            return "لديك صور ممسوحة ضوئياً لم يتم حفظها بعد. هل أنت متأكد من مغادرة الصفحة؟";
        }
    };

    try {
        window.ws = new wsImpl('ws://localhost:8181/');
        
        ws.onmessage = function (e) {
            if (e.data instanceof Blob) {
                i++;
                var emptyMsg = document.getElementById("th_container_empty");
                if(emptyMsg) emptyMsg.style.display = 'none';
                if (btn_upload) {
                    btn_upload.style.display = 'block';
                    btn_upload.removeAttribute('disabled');
                }
                var th_img_id = "upl_image" + i;
                createThumbnail(th_container, th_img_id, "صفحة " + i);
                appendImage(e.data, th_img_id, i);
            }
        };

        ws.onopen = function () {
            if (btn_scan) btn_scan.removeAttribute('disabled');
            if (download_app) download_app.style.display = 'none';
        };

        ws.onerror = function (e) {
            if (btn_scan) btn_scan.setAttribute('disabled', '');
            if (download_app) download_app.style.display = 'block';
        }
    } catch(err) {
        console.error("Scanner WS Error:", err);
    }

    if (btn_scan) {
        btn_scan.addEventListener('click', function () {
            if (window.ws && ws.readyState === 1) {
                ws.send("1100");
            } else {
                if(download_app) download_app.style.display = 'block';
            }
        }, false);
    }

    if (btn_upload) {
        btn_upload.addEventListener('click', async function () {
            var images = document.querySelectorAll("img.th_img");
            if (images.length === 0) return;

            var act_id = this.getAttribute('data-act_id');
            var depotacte_id = this.getAttribute('data-depotacte_id');
            var file_type = this.getAttribute('data-file_type');
            var cheque_ref = this.getAttribute('data-cheque_ref');
            var max_order = parseInt(this.getAttribute('data-max_order') || 0);

            var self_btn = this;
            
            // Disable button instead of hiding to prevent "disappearing" without modal
            self_btn.setAttribute('disabled', 'disabled');
            if (btn_merge) btn_merge.setAttribute('disabled', 'disabled');

            $.confirm({
                title: 'حفظ الصور الممسوحة',
                content: '<div class="text-center">' +
                         '   <p id="upload-status-text">جاري حفظ الصور... يرجى الانتظار.</p>' +
                         '   <div class="progress progress-striped active" style="margin-bottom:10px;">' +
                         '       <div id="global-upload-bar" class="progress-bar progress-bar-success" style="width: 0%"></div>' +
                         '   </div>' +
                         '   <p><span id="upload-count">0</span> / ' + images.length + '</p>' +
                         '</div>',
                buttons: {
                    ok: {
                        text: 'موافق',
                        btnClass: 'btn-success',
                        isHidden: true,
                        action: function () {
                            location.reload();
                        }
                    },
                    cancel: {
                        text: 'إلغاء',
                        btnClass: 'btn-default',
                        action: function() {
                            self_btn.removeAttribute('disabled');
                            if (btn_merge) btn_merge.removeAttribute('disabled');
                            uploading = false;
                        }
                    }
                },
                rtl: true,
                onOpenBefore: async function () {
                    uploading = true;
                    var self_modal = this;
                    var completed = 0;
                    var total = images.length;

                    // Sequential uploads for reliable ordering
                    for (var k = 0; k < total; k++) {
                        try {
                            var current_order = max_order + k + 1;
                            var current_filename = "scan_" + current_order + ".jpg";
                            
                            await uploadImagePromise(images[k], act_id, depotacte_id, cheque_ref, file_type, current_order, current_filename);
                            
                            completed++;
                            var percent = Math.round((completed / total) * 100);
                            $('#global-upload-bar').css('width', percent + '%');
                            $('#upload-count').text(completed);
                            
                            if (completed === total) {
                                $('#upload-status-text').html('<i class="fa fa-check-circle fa-2x text-success"></i><br>تم حفظ ' + total + ' صور بنجاح');
                                self_modal.buttons.ok.show();
                                self_modal.buttons.cancel.hide();
                            }
                        } catch(err) {
                            console.error("Upload Error:", err);
                            $('#upload-status-text').html('<i class="fa fa-times-circle fa-2x text-danger"></i><br>حدث خطأ أثناء الحفظ');
                            self_modal.buttons.cancel.show();
                            break; // Stop on error to avoid further mess
                        }
                    }
                }
            });
        }, false);
    }
});

function createThumbnail(container, th_img_id, caption) {
    if (!container) return;
    var col = document.createElement("div");
    col.className = "col-md-3 thumb-wrapper";
    col.style.marginBottom = '15px';
    container.appendChild(col);

    var th = document.createElement("div");
    th.className = "card text-center thumbnail-card";
    th.style.padding = '10px';
    th.style.border = '1px solid #ddd';
    th.style.position = 'relative';
    col.appendChild(th);

    var th_img = document.createElement("img");
    th_img.style.width = '140px';
    th_img.className = "card-img-top th_img";
    th_img.id = th_img_id;
    th.appendChild(th_img);

    var th_rotate = document.createElement("div");
    th_rotate.className = "th_rotate";
    th_rotate.style.cursor = 'pointer';
    th_rotate.style.marginTop = '5px';
    th_rotate.innerHTML = '<i class="fa fa-refresh"></i> تدوير';
    th.appendChild(th_rotate);

    th_rotate.addEventListener("click", function () {
        var img = th.querySelector('img');
        var canvas = document.createElement('canvas');
        var ctx = canvas.getContext('2d');
        
        // Use a temporary image to ensure we get the full quality/natural size
        var tempImg = new Image();
        tempImg.src = img.src;
        tempImg.onload = function() {
            var w = tempImg.naturalWidth;
            var h = tempImg.naturalHeight;
            
            canvas.width = h;
            canvas.height = w;
            ctx.translate(h / 2, w / 2);
            ctx.rotate(90 * Math.PI / 180);
            ctx.drawImage(tempImg, -w / 2, -h / 2);
            
            canvas.toBlob(function (blob) {
                img.src = window.URL.createObjectURL(blob);
            }, "image/jpeg", 0.9);
        };
    }, false);

    var info = document.createElement("div");
    info.className = "card-body";
    info.style.fontSize = '12px';
    info.innerHTML = caption;
    th.appendChild(info);

    var prg = document.createElement("div");
    prg.className = "progress th_progress";
    prg.style.display = 'none';
    prg.style.height = '10px';
    prg.style.marginTop = '5px';
    prg.innerHTML = "<div class=\"progress-bar bg-warning\" role=\"progressbar\" style=\"width: 0%\"></div>";
    th.appendChild(prg);

    var th_remove = document.createElement("button");
    th_remove.className = "close text-danger th_remove";
    th_remove.setAttribute("type", "button");
    th_remove.style.position = 'absolute';
    th_remove.style.top = '0';
    th_remove.style.right = '5px';
    th_remove.innerHTML = "&times;";
    th.appendChild(th_remove);

    th_remove.addEventListener("click", function () {
        col.remove();
        if (document.querySelectorAll("img.th_img").length === 0) {
            var empty = document.getElementById("th_container_empty");
            if(empty) empty.style.display = 'block';
            var up = document.getElementById("btn-upload");
            if(up) up.style.display = 'none';
        }
    }, false);
}

function appendImage(file, img_id, order, maxSizeWH = 3000) {
    var img = new Image();
    img.src = window.URL.createObjectURL(file);
    img.onload = function () {
        var c = document.createElement('canvas');
        var w = this.naturalWidth;
        var h = this.naturalHeight;
        if (w > maxSizeWH || h > maxSizeWH) {
            var ratio = Math.min(maxSizeWH/w, maxSizeWH/h);
            w *= ratio; h *= ratio;
        }
        c.width = w; c.height = h;
        var ctx = c.getContext('2d');
        ctx.drawImage(this, 0, 0, w, h);
        c.toBlob(function (blob) {
            var target = document.getElementById(img_id);
            if (target) target.src = window.URL.createObjectURL(blob);
        }, "image/jpeg", 0.9);
    }
}

function uploadImagePromise(src_img, act_id, depotacte_id, cheque_ref, file_type, order, filename) {
    return new Promise(function(resolve, reject) {
        if (!src_img || !src_img.src) return reject("No image source");
        
        fetch(src_img.src).then(function(res) { return res.blob(); }).then(function(imageBlob) {
            var fd = new FormData();
            fd.append("img_order", order || 0);
            fd.append("act_id", act_id || 0);
            fd.append("depotacte_id", depotacte_id || 0);
            fd.append("cheque_ref", cheque_ref || "");
            fd.append("file_type", file_type || "");
            fd.append("filename", imageBlob, filename || "scan.jpg");

            var xhr = new XMLHttpRequest();
            var card = src_img.closest('.card');
            var localBar = card ? card.querySelector('.progress-bar') : null;
            var localProgress = card ? card.querySelector('.progress') : null;

            if (localProgress) localProgress.style.display = 'block';

            xhr.upload.addEventListener("progress", function (e) {
                if (e.lengthComputable && localBar) {
                    var percentage = Math.round((e.loaded * 100) / e.total);
                    localBar.style.width = percentage + '%';
                }
            });

            xhr.onreadystatechange = function () {
                if (xhr.readyState == 4) {
                    if (xhr.status == 200) {
                        try {
                            var r = JSON.parse(xhr.responseText);
                            src_img.classList.remove("th_img");
                            if (card) {
                                var prg = card.querySelector('.progress');
                                if (prg) prg.style.display = "none";
                                var rotate = card.querySelector('.th_rotate');
                                if (rotate) rotate.style.display = "none";
                                var info = card.querySelector('.card-body');
                                if (info) info.innerHTML = r.newname || "تم الحفظ";
                            }
                            resolve(r);
                        } catch(err) {
                            reject(new Error("Parse error: " + xhr.responseText));
                        }
                    } else {
                        reject(new Error("Upload failed: " + xhr.status));
                    }
                }
            };

            xhr.open("POST", "ajax/scanner-upload.php");
            xhr.send(fd);
        }).catch(reject);
    });
}