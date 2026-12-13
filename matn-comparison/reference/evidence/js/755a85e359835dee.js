function check(id) {
    document.getElementById(id).checked = true
}

function uncheck(id) {
    document.getElementById(id).checked = false
}

function toggleAlert(objId) {
    toggleDisabled(document.getElementById(objId));
}

function toggleDisabled(el) {
    try {
        el.disabled = el.disabled ? false : false;
    } catch (E) { }
    if (el.childNodes && el.childNodes.length > 0) {
        for (var x = 0; x < el.childNodes.length; x++) {
            toggleDisabled(el.childNodes[x]);
        }
    }
}


function toggleAlert2(objId) {
    toggleDisabled2(document.getElementById(objId));
}

function toggleDisabled2(el) {
    try {
        el.disabled = el.disabled ? true : true;
    } catch (E) { }
    if (el.childNodes && el.childNodes.length > 0) {
        for (var x = 0; x < el.childNodes.length; x++) {
            toggleDisabled2(el.childNodes[x]);
        }
    }
}

function ClearForm() {
    document.mainform.reset();
}

function MM_showHideLayers() { //v9.0
    var i, p, v, obj, args = MM_showHideLayers.arguments;
    for (i = 0; i < (args.length - 2); i += 3)
        with (document) if (getElementById && ((obj = getElementById(args[i])) != null)) {
            v = args[i + 2];
            if (obj.style) {
                obj = obj.style;
                v = (v == 'show') ? 'visible' : (v == 'hide') ? 'hidden' : v;
            }
            obj.visibility = v;
        }
}

function MM_showHideLayerstwo(idof) { //v9.0
    var yourUl = document.getElementById(idof);
    yourUl.style.display = yourUl.style.display === 'none' ? '' : 'none';
}

function MM_showHideLayersthree(idof) { //v9.0
    var yourUl = document.getElementById(idof);
    yourUl.style.display = yourUl.style.display === 'none' ? 'none' : 'none';
}

function MM_showHideLayersfour(divId, element, elementdepend) { //v9.0
    if (element.value == 0 && elementdepend.value == 0) {
        document.getElementById(divId).style.display = "none";
    } else {
        document.getElementById(divId).style.display = "";
    }
}

function hidereltables(elemID) {
    for (i = 1; i <= 6; i++) {
        stringConcatenated = elemID + i;
        document.getElementById(stringConcatenated).style.display = 'none';
    }
}

function showreltables(elemID) {
    for (i = 1; i <= 6; i++) {
        stringConcatenated = elemID + i;
        document.getElementById(stringConcatenated).style.display = '';
    }
}

function MM_setTextOfLayer(objId, x, newText) { //v9.0
    with (document) if (getElementById && ((obj = getElementById(objId)) != null)) with (obj) innerHTML = unescape(newText);
}

function MM_goToURL() { //v3.0
    var i, args = MM_goToURL.arguments;
    document.MM_returnValue = false;
    for (i = 0; i < (args.length - 1); i += 2) eval(args[i] + ".location='" + args[i + 1] + "'");
}


function boxchk(obj, max) {
    var box = obj.id.substr(0, obj.id.lastIndexOf('_') + 1);
    var cnt = 0,
        i = 1;
    while (obj.form[box + i]) {
        cnt += obj.form[box + i].checked;
        i++;
    }
    if (cnt > max) {
        obj.checked = false; //alert(' اختر حالة خاصة واحدة فقط .');
        MM_setTextOfLayer('halato', '', '')
    }
}

function fnchecked(blnchecked, idha) {
    if (blnchecked == 'show') {
        document.getElementById(idha).style.display = "inline";
    } else {
        document.getElementById(idha).style.display = "none";
    }

}

function printContent(id) {
    str = document.getElementById(id).innerHTML
    newwin = window.open('', 'printwin', 'left=100,top=100,menubar=yes,width=400,height=400,scrollbars=yes,resizable=yes')
    newwin.document.write('<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd"><HTML xmlns="http://www.w3.org/1999/xhtml">\n<HEAD><meta http-equiv="Content-Type" content="text/html; charset=utf-8" />\n')
    newwin.document.write('<TITLE>Print Page</TITLE>\n <link href="/tanseeq.css" rel="stylesheet" type="text/css" />\n<link href="/print.css" rel="stylesheet" type="text/css" media="print" />')
    newwin.document.write('<script>\n')
    newwin.document.write('function chkstate(){\n')
    newwin.document.write('if(document.readyState=="complete"){\n')
    newwin.document.write('}\n')
    newwin.document.write('else{\n')
    newwin.document.write('setTimeout("chkstate()",2000)\n')
    newwin.document.write('}\n')
    newwin.document.write('}\n')
    newwin.document.write('function print_win(){\n')
    newwin.document.write('window.print();\n')
    newwin.document.write('chkstate();\n')
    newwin.document.write('}\n')
    newwin.document.write('<\/script>\n')
    newwin.document.write('</HEAD>\n')
    newwin.document.write('<BODY onload="print_win()">\n<br><div style="text-align:right; float:right; margin-right:0px;">')
    newwin.document.write(str)
    newwin.document.write('</div></BODY>\n')
    newwin.document.write('</HTML>\n')
    newwin.document.close()
}



function changetd(howmuch) {
    var tr = document.getElementById("allshebak1");
    var tds = tr.getElementsByTagName("td");

    for (var i = 0; i < tds.length; i++) {
        tds[i].style.height = howmuch + 'px';
    }
}


var tt = new Array(18, 22, 30, 36, 44, 50, 60);
var px = new Array(8, 10, 14, 18, 22, 26, 30);
var size = 3;
function do_change_down(elemID, maxnum) {
    if (size > 0) {
        size--
        for (i = 1; i <= maxnum; i++) {
            stringConcatenated = elemID + i;
            document.getElementById(stringConcatenated).style.fontSize = px[size];
            changetd(tt[size]);
        }
    }
}

function do_change_up(elemID, maxnum) {
    if (size < 6) {
        size++
        for (i = 1; i <= maxnum; i++) {
            stringConcatenated = elemID + i;
            document.getElementById(stringConcatenated).style.fontSize = px[size];
            changetd(tt[size]);
        }
    }
}


function Moveallselect(from11, form22) {
    from = document.getElementById(from11).options;
    toall = document.getElementById(form22);

    toto = document.getElementById(form22);
    toto.options.length = 0;
    for (var zxc0 = 0; zxc0 < from.length; zxc0++) {
        toto.appendChild(from[zxc0].cloneNode(true));
    }
}

// Restricts input for the given textbox to the given inputFilter function.
function setInputFilter(textbox, inputFilter, errMsg) {
    if (!textbox) return;
    ["input", "keydown", "keyup", "mousedown", "mouseup", "select", "contextmenu", "drop", "focusout"].forEach(function (event) {
        textbox.addEventListener(event, function (e) {
            if (inputFilter(this.value)) {
                // Accepted value.
                if (["keydown", "mousedown", "focusout"].indexOf(e.type) >= 0) {
                    this.classList.remove("input-error");
                    this.setCustomValidity("");
                }

                this.oldValue = this.value;
                this.oldSelectionStart = this.selectionStart;
                this.oldSelectionEnd = this.selectionEnd;
            }
            else if (this.hasOwnProperty("oldValue")) {
                // Rejected value: restore the previous one.
                this.classList.add("input-error");
                this.setCustomValidity(errMsg);
                this.reportValidity();
                this.value = this.oldValue;
                this.setSelectionRange(this.oldSelectionStart, this.oldSelectionEnd);
            }
            else {
                // Rejected value: nothing to restore.
                this.value = "";
            }
        });
    });
}

///^-?\d*$/.test(value) //لو ريجولار اكسبريشن
setInputFilter(document.getElementById("floos"), function (value) { return !isNaN(value); }, "أدخل رقم صحيح أو عشرى بالإنجليزية");
setInputFilter(document.getElementById("dyoon"), function (value) { return !isNaN(value); }, "أدخل رقم صحيح أو عشرى بالإنجليزية");

function goFullScreen(temp) {
    var elem = document.getElementById(temp);

    if (elem.requestFullscreen) {
        elem.requestFullscreen();
    }
    else if (elem.mozRequestFullScreen) {
        elem.mozRequestFullScreen();
    }
    else if (elem.webkitRequestFullscreen) {
        elem.webkitRequestFullscreen();
    }
    else if (elem.msRequestFullscreen) {
        elem.msRequestFullscreen();
    }
}
function exitFullScreen() {

    if (document.exitFullscreen) {
        document.exitFullscreen();
    }
    else if (document.mozCancelFullScreen) {
        document.mozCancelFullScreen();
    }
    else if (document.webkitExitFullscreen) {
        document.webkitExitFullscreen();
    }
    else if (document.msExitFullscreen) {
        document.msExitFullscreen();
    }

}

function capture(idddiv) {
    const captureElement = document.querySelector(idddiv)
    html2canvas(captureElement, {
        scrollX: 0,
        scrollY: 0
    })
        .then(canvas => {

            canvas.style.display = 'none'
            document.body.appendChild(canvas)
            return canvas
        })
        .then(canvas => {
            const image = canvas.toDataURL('image/png').replace('image/png', 'image/octet-stream')
            const a = document.createElement('a')
            a.setAttribute('download', 'my-image.png')
            a.setAttribute('href', image)
            a.click()
            canvas.remove()
        })
}

function changeanyprop(element, newval) {
    document.getElementById(element).style.transform = newval;
}

function toDeci(fraction) {
    fraction = fraction.toString();
    var result, wholeNum = 0, frac, deci = 0;
    if (fraction.search('/') >= 0) {
        if (fraction.search('-') >= 0) {
            wholeNum = fraction.split('-');
            frac = wholeNum[1];
            wholeNum = parseInt(wholeNum, 10);
        } else {
            frac = fraction;
        }
        if (fraction.search('/') >= 0) {
            frac = frac.split('/');
            deci = parseInt(frac[0], 10) / parseInt(frac[1], 10);
        }
        result = wholeNum + deci;
    } else {
        result = 0
    }
    return result;
}

function summy() {
    var n = toDeci(document.getElementById("eradyya1").value)
    var nn = toDeci(document.getElementById("eradyya2").value)
    var nnn = toDeci(document.getElementById("eradyya3").value)
    sum = n + nn + nnn
    //console.log(sum);
    if (sum > 0.3333333333333333) { document.getElementById('egaza').style.display = 'flex' } else { document.getElementById('egaza').style.display = 'none' }
}

function summy22() {
    var n = toDeci(document.getElementById("eradyya1").value)
    var nn = toDeci(document.getElementById("eradyya2").value)
    var nnn = toDeci(document.getElementById("eradyya3").value)
    sum = n + nn + nnn
    //console.log(sum);
    if (sum > 0 && sum <= 0.3333333333333333) {
        document.getElementById('egaza22').style.display = 'inline-block'
        with (document) if (getElementById && ((obj = getElementById('wagbaeradya')) != null)) with (obj) innerHTML = '<select name="agazo" class="agazo"><option value="0">لا</option><option value="1">نعم</option></select>';
    } else {
        document.getElementById('egaza22').style.display = 'none'
    }
}

function summy33() {
    var n = toDeci(document.getElementById("eradyya1").value)
    var nn = toDeci(document.getElementById("eradyya2").value)
    var nnn = toDeci(document.getElementById("eradyya3").value)
    sum = n + nn + nnn
    //console.log(sum);
    if (sum > 0 && sum <= 0.3333333333333333) {
        document.getElementById('egaza22').style.display = 'inline-block'
        with (document) if (getElementById && ((obj = getElementById('wagbaeradya')) != null)) with (obj) innerHTML = '<select name="agazo" class="agazo"><option value="0">No</option><option value="1">Yes</option></select>';
    } else {
        document.getElementById('egaza22').style.display = 'none'
    }
}


function hidyy(divy) {
    document.getElementById(divy).style.display = 'none'
}

function openDiv() {
    let get = document.getElementById('iportantcont')
    get.style.display = 'block'
}
function CopyToClipboard(id) {
    var r = document.createRange();
    r.selectNode(document.getElementById(id));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(r);
    try {
        document.execCommand('copy');
        window.getSelection().removeAllRanges();
    } catch (err) {
    }
}

/*
(function (d, s, id) {
 var js, fjs = d.getElementsByTagName(s)[0];
 if (d.getElementById(id)) return;
 js = d.createElement(s);
 js.id = id;
 js.async = true;
 js.crossorigin = "anonymous";
 js.src = "https://connect.facebook.net/en_US/sdk.js#xfbml=1&version=v16.0";
 fjs.parentNode.insertBefore(js, fjs);
}(document, 'script', 'facebook-jssdk'));
*/
