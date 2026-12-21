(function () {
  'use strict';

  const { esc, toast, fileToBase64 } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  let plaintextWarningAccepted = false;

  function renderAuthGate(st) {
    M.setChromeLocked(true);
    const root = document.getElementById('screenRoot');
    const needsSetup = !!(st && st.needsSetup);
    root.innerHTML = `
      <div class="ce-screen">
        <div class="ce-screen-inner" style="max-width:480px;margin:40px auto;">
          <div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('scales', 20)}<span>${needsSetup ? 'تأمين برنامج مَتْن على هذا الحاسوب' : 'فتح جلسة العمل المحلية'}</span></h2>
              <span class="ce-tag ${needsSetup ? 'warn' : 'ok'}">${needsSetup ? 'إعداد أول تشغيل' : 'جلسة محمية'}</span>
            </div>
            <p class="explain">
              ${
                needsSetup
                  ? 'يعمل البرنامج لمستخدم واحد على حاسوب واحد دون حسابات متعددة. عيّن كلمة مرور محلية لحماية الوصول إلى محرك العقود وقاعدة البيانات عبر الواجهة.'
                  : 'أدخل كلمة المرور المحلية لفتح الجلسة والوصول إلى ملفات المكتب.'
              }
            </p>
            <form id="authGateForm" style="display:flex;flex-direction:column;gap:12px;margin-top:14px;">
              <label class="formlabel">كلمة المرور *
                <input type="password" name="passcode" minlength="${needsSetup ? 12 : 1}" maxlength="128" autocomplete="${needsSetup ? 'new-password' : 'current-password'}" required placeholder="${needsSetup ? '12 محرفًا على الأقل' : 'أدخل كلمة المرور'}" />
              </label>
              ${
                needsSetup
                  ? `<label class="formlabel">تأكيد كلمة المرور *
                      <input type="password" name="confirm" minlength="12" maxlength="128" autocomplete="new-password" required placeholder="أعد كتابة كلمة المرور" />
                    </label>`
                  : ''
              }
              <div class="dialogError" id="authGateErr" hidden></div>
              <button class="btn primary" style="width:100%;justify-content:center;" type="submit">${needsSetup ? 'حفظ كلمة المرور والدخول' : 'فتح الجلسة'}</button>
            </form>
          </div>
        </div>
      </div>
    `;

    const form = root.querySelector('#authGateForm');
    const errBox = root.querySelector('#authGateErr');
    const passInput = form.querySelector('input[name="passcode"]');
    if (passInput) passInput.focus();

    form.onsubmit = async (ev) => {
      ev.preventDefault();
      errBox.hidden = true;
      const fd = new FormData(form);
      const passcode = String(fd.get('passcode') || '');
      try {
        if (needsSetup) {
          const confirmVal = String(fd.get('confirm') || '');
          if (passcode !== confirmVal) {
            throw new Error('كلمتا المرور غير متطابقتين');
          }
          await CE.setupAuth(passcode);
          toast('تم إعداد كلمة المرور المحلية بنجاح');
        } else {
          await CE.loginAuth(passcode);
          toast('تم فتح الجلسة');
        }
        await startUnlockedApp();
      } catch (err) {
        errBox.hidden = false;
        errBox.textContent = err.message || String(err);
      }
    };
  }

  async function startUnlockedApp() {
    const security = await CE.call('security_status');
    if (security.locked) {
      M.setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>فتح البيانات المشفّرة</h1>
          <p class="explain">${security.auto_managed ? 'تعذّر فتح مفتاح النظام تلقائيًا. أدخل رمز الاسترداد الذي حفظته لفتح البيانات؛ لن تُحوّل إلى بيانات غير مشفّرة.' : 'هذه البيانات محمية بعبارة مرور أُعدّت مسبقًا. أدخلها للوصول إلى ملفاتك.'}</p>
          <form id="legacyVaultUnlock" style="display:flex;flex-direction:column;gap:12px;">
            <label class="formlabel">عبارة المرور السابقة<input type="password" name="passphrase" required autocomplete="current-password" /></label>
            <div class="dialogError" id="legacyVaultError" hidden></div>
            <button class="btn primary" type="submit">فتح البيانات</button>
          </form>
        </div></div></div>`;
      const form = root.querySelector('#legacyVaultUnlock');
      form.onsubmit = async (event) => {
        event.preventDefault();
        const error = root.querySelector('#legacyVaultError');
        error.hidden = true;
        try {
          await CE.call('unlock_encryption', { passphrase: String(new FormData(form).get('passphrase') || '') });
          await startUnlockedApp();
        } catch (err) {
          error.hidden = false;
          error.textContent = err.message || String(err);
        }
      };
      form.querySelector('input').focus();
      return;
    }
    if (security.recovery_pending) {
      M.setChromeLocked(true);
      const result = await CE.call('auto_recovery_code');
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>احفظ رمز الاسترداد</h1>
          <p class="explain">يُفتح المكتب تلقائيًا بمفتاح النظام. لاستعادة النسخ المشفّرة عند فقدان الجهاز، احفظ هذا الرمز خارج الجهاز في مكان آمن. لا يمكن استعادة البيانات المشفّرة دونه إذا فُقد مفتاح النظام.</p>
          <p class="notice" dir="ltr" style="overflow-wrap:anywhere;user-select:all">${esc(result.recovery_code)}</p>
          <form id="recoveryConfirm"><label class="formlabel"><input type="checkbox" required /> حفظت رمز الاسترداد في مكان آمن</label>
          <div class="dialogError" id="recoveryError" hidden></div><button class="btn primary" type="submit">متابعة</button></form>
        </div></div></div>`;
      root.querySelector('#recoveryConfirm').onsubmit = async (event) => {
        event.preventDefault();
        try { await CE.call('ack_auto_recovery'); await startUnlockedApp(); }
        catch (err) { const box = root.querySelector('#recoveryError'); box.textContent = err.message || String(err); box.hidden = false; }
      };
      return;
    }
    if (!security.encryption.configured && !plaintextWarningAccepted) {
      M.setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card">
          <h1>تنبيه: البيانات غير مشفّرة</h1>
          <p class="explain">لم يتوفر مفتاح تلقائي في مخزن النظام أو أن المكتب أُنشئ سابقًا دون تشفير. ستُحفظ الملفات والبيانات والنسخ الاحتياطية دون تشفير. احمِ الجهاز والنسخ، وفَعّل تشفير القرص.</p>
          <button class="btn primary" type="button" id="continuePlain">فهمت، متابعة دون تشفير</button>
        </div></div></div>`;
      root.querySelector('#continuePlain').onclick = async () => {
        plaintextWarningAccepted = true;
        try { await startUnlockedApp(); } catch (err) { toast(err.message || String(err), 'error'); }
      };
      return;
    }
    M.setChromeLocked(false);
    M.state.meta = await CE.call('meta');
    M.renderNav();
    await M.renderCurrentScreen();
  }

  async function boot() {
    globalThis.UI.hydrateIcons(document);
    const features = globalThis.createMatnFeatures({
      state: M.state,
      refreshEditor: () => M.views.editor(document.getElementById('screenRoot')),
    });
    M.setFeatures(features);

    document.querySelectorAll('#mainNav button').forEach((btn) => {
      btn.onclick = () => M.navigate(btn.dataset.screen);
    });
    document.getElementById('topNewDepotBtn').onclick = () => M.modals.openNewDepotModal();

    const lockBtn = document.getElementById('topLockBtn');
    if (lockBtn) {
      lockBtn.onclick = async () => {
        await CE.logoutAuth();
        M.state.depotDetail = null;
        toast('تم قفل الجلسة');
        const st = await CE.authStatus();
        renderAuthGate(st);
      };
    }

    CE.setOnUnauthorized(async () => {
      try {
        const st = await CE.authStatus();
        renderAuthGate(st);
      } catch (_e) {
        renderAuthGate({ needsSetup: false });
      }
    });

    const attachInput = document.getElementById('ceAttachInput');
    attachInput.onchange = async () => {
      const file = attachInput.files && attachInput.files[0];
      const target = M.state.attachTarget;
      attachInput.value = '';
      if (!file || !target) return;
      try {
        const content_b64 = await fileToBase64(file);
        await CE.call('attach_document', {
          depot_id: target.depot_id,
          label: target.label,
          filename: file.name,
          content_b64,
          mime: file.type || '',
        });
        toast(`تم إرفاق «${file.name}» ببصمة SHA-256`);
        await M.views.editor(document.getElementById('screenRoot'));
      } catch (err) {
        toast(err.message, 'error');
      }
    };

    const docxInput = document.getElementById('ceDocxImportInput');
    if (docxInput) {
      docxInput.onchange = () => {
        const file = docxInput.files && docxInput.files[0];
        docxInput.value = '';
        if (file) features.handleDocxImportFile(file);
      };
    }

    const bkInput = document.getElementById('ceBackupVerifyInput');
    if (bkInput) {
      bkInput.onchange = () => {
        const file = bkInput.files && bkInput.files[0];
        bkInput.value = '';
        if (file) features.handleBackupVerifyFile(file);
      };
    }

    try {
      const st = await CE.authStatus();
      M.renderNav();
      if (!st.authenticated) {
        renderAuthGate(st);
        return;
      }
      await startUnlockedApp();
    } catch (err) {
      document.getElementById('screenRoot').innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card"><div class="notice warm">تعذّر الاتصال بمحرك Python: ${esc(err.message || String(err))}</div></div></div></div>`;
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
