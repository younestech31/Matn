(function () {
  'use strict';

  const { esc, toast, fileToBase64 } = globalThis.UI;
  const ic = globalThis.ic;
  const CE = globalThis.CE;
  const M = globalThis.MatnUI;

  let plaintextWarningAccepted = false;
  let idleMinutes = 15;
  let lastActivityAt = Date.now();
  let isUnlocked = false;
  let lockingIdle = false;

  function syncSecurityState(security) {
    M.state.security = security || null;
    if (security && security.idle_lock_minutes != null) {
      const parsed = Number(security.idle_lock_minutes);
      idleMinutes = Number.isFinite(parsed) && parsed >= 0 ? parsed : 15;
    } else {
      idleMinutes = 15;
    }
    lastActivityAt = Date.now();
  }

  M.setSecurityListener(syncSecurityState);

  function markActivity() {
    lastActivityAt = Date.now();
  }

  async function performIdleLock() {
    if (!isUnlocked || lockingIdle || idleMinutes <= 0) return;
    if (Date.now() - lastActivityAt < idleMinutes * 60 * 1000) return;
    lockingIdle = true;
    isUnlocked = false;
    try {
      const sec = M.state.security;
      if (sec && sec.encryption && sec.encryption.configured) {
        try { await CE.call('lock_encryption'); } catch (_e) { /* ignore if already locked */ }
      }
      if (!CE.isQt()) {
        try { await CE.logoutAuth(); } catch (_e) { /* ignore */ }
      }
      M.state.depotDetail = null;
      toast('تم قفل الجلسة تلقائيًا لانتهاء مهلة الخمول');
      if (!CE.isQt()) {
        const st = await CE.authStatus().catch(() => ({ needsSetup: false }));
        renderAuthGate(st);
      } else {
        await startUnlockedApp();
      }
    } finally {
      lockingIdle = false;
    }
  }

  ['mousemove', 'keydown', 'click', 'input'].forEach((evName) => {
    document.addEventListener(evName, markActivity, { passive: true });
  });
  setInterval(() => {
    performIdleLock();
  }, 15000);

  function renderAuthGate(st) {
    isUnlocked = false;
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
      const submitBtn = form.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.disabled = true;
      try {
        if (needsSetup) {
          const confirmVal = String(fd.get('confirm') || '');
          if (passcode !== confirmVal) {
            throw new Error('كلمتا المرور غير متطابقتين');
          }
          await CE.setupAuth(passcode);
          await startUnlockedApp({ initialPasscode: passcode, justSetUp: true });
        } else {
          await CE.loginAuth(passcode);
          await startUnlockedApp({ initialPasscode: passcode, justLoggedIn: true });
        }
      } catch (err) {
        if (submitBtn) submitBtn.disabled = false;
        if (errBox.isConnected) {
          errBox.hidden = false;
          errBox.textContent = err.message || String(err);
        }
      }
    };
  }

  async function startUnlockedApp(opts) {
    const options = opts || {};
    let initialPasscode = typeof options.initialPasscode === 'string' ? options.initialPasscode : '';
    const justSetUp = Boolean(options.justSetUp);
    const justLoggedIn = Boolean(options.justLoggedIn);
    let security = await CE.call('security_status');
    syncSecurityState(security);

    if (security.locked && initialPasscode && (justLoggedIn || justSetUp)) {
      try {
        await CE.call('unlock_encryption', { passphrase: initialPasscode });
        security = await CE.call('security_status');
        syncSecurityState(security);
      } catch (_err) {
        // Vault uses a separate passphrase; fall through to the dedicated vault unlock screen.
      }
    }

    if (security.locked) {
      initialPasscode = '';
      isUnlocked = false;
      M.setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner" style="max-width:520px;margin:40px auto;"><div class="ce-card">
          <div class="ce-card-head">
            <h2>${ic('scales', 20)}<span>فتح خزنة البيانات المشفّرة</span></h2>
            <span class="ce-tag ok">تم فتح الجلسة</span>
          </div>
          <p class="explain">${security.auto_managed ? 'تم فتح جلسة العمل بنجاح، لكن تعذّر فتح مفتاح النظام تلقائيًا. أدخل رمز الاسترداد الذي حفظته لفتح البيانات؛ لن تُحوّل إلى بيانات غير مشفّرة.' : 'تم فتح جلسة العمل بنجاح. هذه البيانات محمية بعبارة مرور مستقلة أُعدّت مسبقًا؛ أدخلها للوصول إلى ملفات المكتب.'}</p>
          <form id="legacyVaultUnlock" style="display:flex;flex-direction:column;gap:12px;">
            <label class="formlabel">عبارة مرور الخزنة<input type="password" name="passphrase" required autocomplete="current-password" /></label>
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
          await startUnlockedApp({ justLoggedIn: true });
        } catch (err) {
          error.hidden = false;
          error.textContent = err.message || String(err);
        }
      };
      form.querySelector('input').focus();
      return;
    }

    if (security.recovery_pending) {
      initialPasscode = '';
      isUnlocked = false;
      M.setChromeLocked(true);
      const result = await CE.call('auto_recovery_code');
      const root = document.getElementById('screenRoot');
      root.innerHTML = `
        <div class="ce-screen"><div class="ce-screen-inner" style="max-width:560px;margin:40px auto;"><div class="ce-card">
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
      if (justSetUp && !security.allow_plaintext && security.can_setup_encryption && initialPasscode.length >= 8) {
        await CE.call('setup_encryption', { passphrase: initialPasscode });
        initialPasscode = '';
        toast('تم إعداد كلمة المرور وتفعيل تشفير الخزنة بنجاح');
        await startUnlockedApp();
        return;
      }

      isUnlocked = false;
      M.setChromeLocked(true);
      const root = document.getElementById('screenRoot');
      if (security.allow_plaintext) {
        initialPasscode = '';
        root.innerHTML = `
          <div class="ce-screen"><div class="ce-screen-inner" style="max-width:540px;margin:40px auto;"><div class="ce-card">
            <h1>تنبيه: وضع التشغيل غير المشفّر</h1>
            <p class="explain">لم يتوفر مفتاح تلقائي في مخزن النظام. تم السماح بالمتابعة دون تشفير صراحةً في وضع المعاينة أو التطوير فقط. احمِ الجهاز والنسخ الاحتياطية.</p>
            <button class="btn primary" type="button" id="continuePlain">فهمت، متابعة في الوضع غير المشفّر</button>
          </div></div></div>`;
        root.querySelector('#continuePlain').onclick = async () => {
          plaintextWarningAccepted = true;
          try { await startUnlockedApp(); } catch (err) { toast(err.message || String(err), 'error'); }
        };
      } else if (security.can_setup_encryption) {
        const canReuseSessionPass = initialPasscode.length >= 8;
        root.innerHTML = `
          <div class="ce-screen"><div class="ce-screen-inner" style="max-width:540px;margin:40px auto;"><div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('scales', 20)}<span>الخطوة 2 من 2: تفعيل تشفير خزنة المكتب</span></h2>
              <span class="ce-tag ok">تم فتح الجلسة</span>
            </div>
            <p class="explain">تم قبول كلمة مرور الجلسة بنجاح، لكن خزنة بيانات المكتب المشفّرة (AES-256-GCM) لم تُفعَّل بعد. فعّل التشفير مرة واحدة الآن للدخول مباشرةً إلى مساحة العمل.</p>
            ${
              canReuseSessionPass
                ? `<div style="margin:14px 0 10px;">
                    <button class="btn primary" style="width:100%;justify-content:center;" type="button" id="reuseSessionPassBtn">استخدام كلمة مرور الجلسة نفسها وتفعيل التشفير والمتابعة</button>
                    <div class="dialogError" id="reusePassErr" hidden style="margin-top:8px;"></div>
                  </div>
                  <div class="explain" style="text-align:center;margin:8px 0;">— أو عيّن عبارة مرور مستقلة للخزنة —</div>`
                : ''
            }
            <form id="vaultSetupForm" style="display:flex;flex-direction:column;gap:12px;margin-top:12px;">
              <label class="formlabel">عبارة مرور التشفير (8 محارف على الأقل) *
                <input type="password" name="passphrase" minlength="8" autocomplete="new-password" required placeholder="أدخل عبارة مرور قوية" />
              </label>
              <label class="formlabel">تأكيد عبارة المرور *
                <input type="password" name="confirm" minlength="8" autocomplete="new-password" required placeholder="أعد إدخال عبارة المرور" />
              </label>
              <div class="dialogError" id="vaultSetupErr" hidden></div>
              <button class="btn ${canReuseSessionPass ? 'ghost' : 'primary'}" style="width:100%;justify-content:center;" type="submit">تفعيل التشفير والمتابعة</button>
            </form>
          </div></div></div>`;

        const reuseBtn = root.querySelector('#reuseSessionPassBtn');
        const reuseErr = root.querySelector('#reusePassErr');
        if (reuseBtn) {
          reuseBtn.onclick = async () => {
            if (reuseErr) reuseErr.hidden = true;
            reuseBtn.disabled = true;
            const passToUse = initialPasscode;
            initialPasscode = '';
            try {
              await CE.call('setup_encryption', { passphrase: passToUse });
              toast('تم تفعيل تشفير الخزنة وفتح الجلسة بنجاح');
              await startUnlockedApp();
            } catch (err) {
              initialPasscode = passToUse;
              reuseBtn.disabled = false;
              if (reuseErr) {
                reuseErr.hidden = false;
                reuseErr.textContent = err.message || String(err);
              }
            }
          };
        }

        const vForm = root.querySelector('#vaultSetupForm');
        const vErr = root.querySelector('#vaultSetupErr');
        vForm.onsubmit = async (ev) => {
          ev.preventDefault();
          vErr.hidden = true;
          const fd = new FormData(vForm);
          const p1 = String(fd.get('passphrase') || '');
          const p2 = String(fd.get('confirm') || '');
          if (p1 !== p2) {
            vErr.hidden = false;
            vErr.textContent = 'عبارتا المرور غير متطابقتين';
            return;
          }
          initialPasscode = '';
          try {
            await CE.call('setup_encryption', { passphrase: p1 });
            toast('تم تفعيل التشفير لبيانات المكتب');
            await startUnlockedApp();
          } catch (err) {
            vErr.hidden = false;
            vErr.textContent = err.message || String(err);
          }
        };
        if (reuseBtn) {
          reuseBtn.focus();
        } else {
          vForm.querySelector('input').focus();
        }
      } else {
        initialPasscode = '';
        root.innerHTML = `
          <div class="ce-screen"><div class="ce-screen-inner" style="max-width:560px;margin:40px auto;"><div class="ce-card">
            <div class="ce-card-head">
              <h2>${ic('warn', 20)}<span>تعذّر بدء التشغيل: التشفير الإلزامي غير متاح</span></h2>
              <span class="ce-tag bad">محجوب أمنيًا</span>
            </div>
            <p class="explain">مكتبة التشفير القوي (<code>cryptography</code> AES-256-GCM) غير متوفرة في بيئة Python الحالية، ولذلك لا يمكن تهيئة الخزنة المشفّرة أو العمل بنص واضح افتراضيًا.</p>
            <div class="notice warm">ثبّت حزمة <code>cryptography</code> لبيئة التشغيل الإنتاجية، أو شغّل المعاينة عبر <code>verify.py --dev-fallback</code> أو وضع التطوير المصرح به فقط.</div>
          </div></div></div>`;
      }
      return;
    }

    initialPasscode = '';
    isUnlocked = true;
    lastActivityAt = Date.now();
    M.setChromeLocked(false);
    M.state.meta = await CE.call('meta');
    if (justLoggedIn) {
      toast('تم فتح الجلسة');
    } else if (justSetUp) {
      toast('تم إعداد كلمة المرور بنجاح');
    }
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
        isUnlocked = false;
        await CE.logoutAuth();
        M.state.depotDetail = null;
        toast('تم قفل الجلسة');
        const st = await CE.authStatus();
        renderAuthGate(st);
      };
    }

    CE.setOnUnauthorized(async () => {
      isUnlocked = false;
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
