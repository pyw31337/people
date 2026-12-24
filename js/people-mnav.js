/* 렛츠피플 — ☰ 전체 메뉴 (LDS §14.2)
   헤더의 .lp-menu-btn 이 .lp-head / header.top 의 is-open 을 토글하고,
   전체 메뉴(.lp-sheet)가 그 아래 펼쳐진다. 메뉴 구성은 이 파일의 MENU 하나로 정한다. */
(function () {
  'use strict';
  var MENU = [
    ['인물', 'people.html', [['분야마다 지금 오르는 사람', 'people.html#lead'], ['같은 학교·지역', 'people.html#clusters'], ['전체 인물 찾기', 'people.html#list']]],
    ['관계', 'relations.html', [['사람을 잇는 끈', 'relations.html#lead'], ['관계 지도', 'relations.html#rel-app'], ['접점 모아보기', 'explore.html'], ['판·검사 이력', 'relations.html#rel-careers']]],
    ['작품', 'work.html', [['함께 만든 사람들', 'work.html#lead'], ['작품 찾기', 'work.html#find']]],
    ['정치', 'politics.html', [['역대 대통령', 'politics.html#lead'], ['국정 지지율', 'politics.html#approval'], ['국회의원', 'politics.html#assembly'], ['차기 대선', 'politics.html#candidates']]],
    ['기업', 'orgs.html', [['기업·기관', 'orgs.html'], ['회사를 가진 사람들', 'capital.html'], ['기업별 지분', 'capital.html#cap-hold-companies']]],
    ['사건', 'crime.html', [['확정 판결', 'crime.html#cases'], ['심급별 추적', 'crime.html#trials'], ['이슈 사건', 'crime.html#issues']]]
  ];
  function make(tag, text, cls) {
    var node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function anchor(text, href) {
    var a = make('a', text);
    a.href = href;
    if (href.indexOf('#') < 0 && new URL(a.href).pathname === location.pathname) a.setAttribute('aria-current', 'page');
    return a;
  }
  function column(title, href, rows) {
    var box = make('div');
    var head = make('h2');
    if (href) head.append(anchor(title, href)); else head.textContent = title;
    var list = make('ul');
    rows.forEach(function (row) { var li = make('li'); li.append(anchor(row[0], row[1])); list.append(li); });
    box.append(head, list);
    return box;
  }
  /* 로그인 단추는 공용 SDK에 맡긴다(data-lauth="panel": 로그인 전에는 로그인 창, 뒤에는 마이페이지).
     me.html 로 가는 링크를 머리말에 직접 두면 SDK가 머리말의 로그인 단추를 중복으로 보고 숨긴다. */
  function sheet() {
    var box = make('div', '', 'lp-sheet'); // <nav>로 만들면 인물 페이지의 header nav 규칙이 닫힌 메뉴까지 펼친다
    box.setAttribute('role', 'navigation');
    box.setAttribute('aria-label', '전체 메뉴');
    MENU.forEach(function (row) { box.append(column(row[0], row[1], row[2])); });
    var mine = column('내 공간', '', [['내 취향', 'taste.html']]);
    mine.className = 'lp-mine';
    var button = make('button', '로그인', 'lp-my');
    button.type = 'button';
    button.setAttribute('data-lauth', 'panel');
    mine.insertBefore(button, mine.lastChild);
    box.append(mine);
    function label() { button.textContent = window.LetsAuth && window.LetsAuth.user ? '마이페이지' : '로그인'; }
    function hook() { label(); if (window.LetsAuth && window.LetsAuth.on) window.LetsAuth.on('auth', label); }
    if (window.LetsAuth) hook(); else window.addEventListener('load', hook, { once: true });
    return box;
  }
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
      if (!btn) return;
      var nav = sheet();
      nav.id = 'lp-sheet';
      (head.querySelector('.lp-head-in') || head).append(nav);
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
        if (e.target.closest && e.target.closest('a, .lp-my')) setOpen(false);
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
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
