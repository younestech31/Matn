(function () {
  'use strict';

  const { esc, toast } = globalThis.UI;
  const CE = globalThis.CE;

  const state = {
    meta: null,
    screen: 'editor',
    depotId: null,
    depots: [],
    depotDetail: null,
    editorMode: 'paper', // 'paper' | 'markdown' | 'lifecycle'
    leftTab: 'vars', // 'vars' | 'audit'
    varSearch: '',
    dirtyMd: false,
    draftMd: '',
    zoom: 1,
    activeClausePos: 0,
    receptionFilter: { query: '', state: '', only_missing: false },
    modelsFilter: { query: '', type_label: '' },
    settingsAnchor: null,
    attachTarget: null,
    alignOptions: ['right', 'justify', 'center', 'left'],
    security: null,
    selectedPolicyType: '',
  };

  let featuresRef = null;
  let securityListener = null;

  function stateTagClass(key) {
    if (['APPROVED', 'EXPORTED', 'REGISTERED', 'PUBLISHED', 'DELIVERED', 'ARCHIVED'].includes(key)) return 'ok';
    if (key === 'DRAFTED' || key === 'INDEXED') return 'warn';
    return '';
  }

  function stateLabel(key) {
    const found = state.meta && state.meta.states.find((s) => s.key === key);
    return found ? found.label : key;
  }

  function renderNav() {
    document.querySelectorAll('#mainNav button').forEach((btn) => {
      btn.classList.toggle('on', btn.dataset.screen === state.screen);
    });
    const mode = document.getElementById('engineMode');
    if (mode) mode.textContent = CE.transportLabel();
  }

  function setChromeLocked(locked) {
    const mainNav = document.getElementById('mainNav');
    const newBtn = document.getElementById('topNewDepotBtn');
    const lockBtn = document.getElementById('topLockBtn');
    if (mainNav) {
      mainNav.querySelectorAll('button').forEach((b) => {
        b.disabled = !!locked;
      });
    }
    if (newBtn) newBtn.hidden = !!locked;
    if (lockBtn) lockBtn.hidden = CE.isQt() || !!locked;
  }

  const views = {};
  const modals = {};

  async function renderCurrentScreen() {
    const root = document.getElementById('screenRoot');
    if (!root) return;
    try {
      if (state.screen === 'library') {
        state.screen = 'settings';
        state.settingsAnchor = 'library';
        renderNav();
      }
      const renderer = views[state.screen];
      if (typeof renderer === 'function') {
        await renderer(root);
      }
    } catch (err) {
      root.innerHTML = `<div class="ce-screen"><div class="ce-screen-inner"><div class="ce-card"><div class="notice warm">${esc(err.message || String(err))}</div></div></div></div>`;
      toast(err.message || String(err), 'error');
    }
  }

  async function navigate(screen, depotId) {
    if (screen === 'library') {
      screen = 'settings';
      state.settingsAnchor = 'library';
    } else if (screen !== 'settings') {
      state.settingsAnchor = null;
    }
    if (state.dirtyMd && screen !== state.screen && !window.confirm('لديك تعديلات غير محفوظة في المسوّدة. هل تريد المتابعة دون حفظ؟')) {
      return;
    }
    if (depotId != null) {
      state.depotId = Number(depotId);
    }
    state.screen = screen;
    state.dirtyMd = false;
    renderNav();
    await renderCurrentScreen();
  }

  globalThis.MatnUI = {
    state,
    stateTagClass,
    stateLabel,
    renderNav,
    navigate,
    renderCurrentScreen,
    setChromeLocked,
    views,
    modals,
    setFeatures(f) { featuresRef = f; },
    getFeatures() { return featuresRef; },
    setSecurityListener(fn) { securityListener = fn; },
    notifySecurity(sec) {
      state.security = sec || null;
      if (typeof securityListener === 'function') securityListener(sec);
    },
  };
})();
