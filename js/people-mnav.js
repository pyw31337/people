/* 렛츠피플 — 320~768px ☰ 메뉴 (LDS §14.2)
   헤더의 .lp-menu-btn 이 .lp-head / header.top 의 is-open 을 토글하고,
   공용 메뉴(.lp-nav)가 그 아래 펼쳐진다. */
(function () {
  'use strict';
  function closeAll(except) {
    document.querySelectorAll('.lp-head.is-open, header.top.is-open').forEach(function (head) {
      if (head === except) return;
      head.classList.remove('is-open');
      var b = head.querySelector('.lp-menu-btn');
      if (b) b.setAttribute('aria-expanded', 'false');
    });
  }

  function init() {
    document.querySelectorAll('.lp-head, header.top').forEach(function (head) {
      var btn = head.querySelector('.lp-menu-btn');
      var nav = head.querySelector('.lp-nav, nav');
      if (!btn || !nav) return;
      if (!nav.id) nav.id = 'lp-mnav';
      btn.setAttribute('aria-controls', nav.id);
      btn.setAttribute('aria-expanded', 'false');

      function setOpen(open) {
        if (open) closeAll(head);
        head.classList.toggle('is-open', open);
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      }

      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        setOpen(!head.classList.contains('is-open'));
      });
      nav.addEventListener('click', function (e) {
        if (e.target.closest && e.target.closest('a')) setOpen(false);
      });
      document.addEventListener('click', function (e) {
        if (head.classList.contains('is-open') && !head.contains(e.target)) setOpen(false);
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && head.classList.contains('is-open')) {
          setOpen(false);
          btn.focus();
        }
      });
      window.addEventListener('resize', function () {
        if (window.innerWidth > 768 && head.classList.contains('is-open')) setOpen(false);
      });
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
