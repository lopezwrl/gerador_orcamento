/* ==========================================================================
   OrçaTech · motion.js
   Camada ÚNICA de interações: tema claro/escuro, menu mobile, preservação de
   scroll da sidebar, spotlight nos cards, ripple nos botões e barra de
   progresso de navegação (SEM delay artificial de clique e SEM conflitos).
   ========================================================================== */
(function () {
  'use strict';

  var LUA =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="width:18px;height:18px;flex-shrink:0"><path d="M12 3a6.4 6.4 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';
  var SOL =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="width:18px;height:18px;flex-shrink:0"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>';

  function temaAtual() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }

  function pintarBotoesTema() {
    var t = temaAtual();
    document.querySelectorAll('.theme-btn').forEach(function (btn) {
      btn.innerHTML = t === 'dark' ? SOL : LUA;
      btn.setAttribute('aria-label', t === 'dark' ? 'Mudar para tema claro' : 'Mudar para tema escuro');
      btn.setAttribute('title', t === 'dark' ? 'Tema claro' : 'Tema escuro');
    });
  }

  window.toggleTheme = function () {
    var proximo = temaAtual() === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', proximo);
    try {
      localStorage.setItem('tema', proximo);
    } catch (e) {}
    pintarBotoesTema();
    document.querySelectorAll('.theme-btn').forEach(function (btn) {
      btn.classList.remove('spin');
      void btn.offsetWidth;
      btn.classList.add('spin');
      setTimeout(function () {
        btn.classList.remove('spin');
      }, 450);
    });
    window.dispatchEvent(new CustomEvent('temaAlterado', { detail: { tema: proximo } }));
  };

  window.toggleMenu = function () {
    var sb = document.getElementById('sidebar');
    var ov = document.getElementById('overlay');
    var hb = document.getElementById('hamburger');
    if (sb) sb.classList.toggle('open');
    if (ov) ov.classList.toggle('show');
    if (hb) hb.classList.toggle('open');
  };

  window.fecharMenu = function () {
    var sb = document.getElementById('sidebar');
    var ov = document.getElementById('overlay');
    var hb = document.getElementById('hamburger');
    if (sb) sb.classList.remove('open');
    if (ov) ov.classList.remove('show');
    if (hb) hb.classList.remove('open');
  };

  function preservarScrollSidebar() {
    var nav = document.querySelector('.sidebar-nav');
    if (!nav) return;
    try {
      var salvo = sessionStorage.getItem('ot:sidebarScroll');
      if (salvo !== null) nav.scrollTop = parseInt(salvo, 10) || 0;
      nav.addEventListener(
        'scroll',
        function () {
          try {
            sessionStorage.setItem('ot:sidebarScroll', String(nav.scrollTop));
          } catch (e) {}
        },
        { passive: true }
      );
    } catch (e) {}
  }

  function spotlight() {
    var raf = 0;
    var lastEvent = null;
    var targetCard = null;
    var SELETOR =
      '.card,.stat-card,.search-card,.lojas-card,.chart-card,.jobs-section,.table-card,.loja-item,.dica,.radar-container';
    document.addEventListener(
      'mousemove',
      function (e) {
        var c = e.target.closest && e.target.closest(SELETOR);
        if (!c) return;
        lastEvent = e;
        targetCard = c;
        if (raf) return;
        raf = requestAnimationFrame(function () {
          raf = 0;
          if (!targetCard || !lastEvent) return;
          var r = targetCard.getBoundingClientRect();
          targetCard.style.setProperty('--mx', lastEvent.clientX - r.left + 'px');
          targetCard.style.setProperty('--my', lastEvent.clientY - r.top + 'px');
        });
      },
      { passive: true }
    );
  }

  function ripple() {
    document.addEventListener('click', function (e) {
      var b = e.target.closest && e.target.closest('.btn,.btn-submit,.btn-sair');
      if (!b) return;
      var r = b.getBoundingClientRect();
      var d = Math.max(r.width, r.height) * 2;
      var s = document.createElement('span');
      s.className = 'ot-ripple';
      s.style.width = s.style.height = d + 'px';
      s.style.left = e.clientX - r.left - d / 2 + 'px';
      s.style.top = e.clientY - r.top - d / 2 + 'px';
      b.appendChild(s);
      setTimeout(function () {
        s.remove();
      }, 550);
    });
  }

  function barraProgresso() {
    var bar = document.createElement('div');
    bar.id = 'nav-progress';
    document.body.appendChild(bar);
    var timer;
    function iniciar() {
      clearTimeout(timer);
      bar.className = '';
      void bar.offsetWidth;
      bar.className = 'run';
      timer = setTimeout(function () {
        bar.className = 'done';
      }, 5000);
    }
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a[href]');
      if (!a || e.defaultPrevented) return;
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
      if (a.target === '_blank' || a.hasAttribute('download')) return;
      var u;
      try {
        u = new URL(a.href, location.href);
      } catch (_) {
        return;
      }
      if (u.origin !== location.origin || (u.pathname === location.pathname && u.search === location.search)) return;
      if (/pdf|exportar|csv|download/i.test(u.pathname)) return;
      iniciar();
    });
    document.addEventListener('submit', function (e) {
      if (e.defaultPrevented) return;
      var action = (e.target && e.target.getAttribute('action')) || '';
      if (/pdf|exportar|csv|download/i.test(action)) return;
      iniciar();
    });
    window.addEventListener('pageshow', function () {
      clearTimeout(timer);
      bar.className = '';
    });
  }

  function init() {
    pintarBotoesTema();
    preservarScrollSidebar();
    spotlight();
    ripple();
    barraProgresso();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
