/* 렛츠피플 마이페이지 전용 블록 ([data-ext]) — §24-1-4
   공통 SDK(lets-mypage.js)는 렛츠피플에 extra 블록이 없어 빈 자리로 둔다.
   이 스크립트가 서비스 저장소 안에서 렛츠피플 전용 블록을 그 서비스의 기록으로만 채운다.
   ① 관심 인물(♥ 좋아요 — 이 기기 + 계정) ② 최근 본 인물 ③ 지분 공시 요약 */
(function () {
  'use strict';
  var WATCH_KEY = 'lets-people.watch.v1';

  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function readWatch() {
    try {
      var rows = JSON.parse(localStorage.getItem(WATCH_KEY) || '[]');
      return Array.isArray(rows) ? rows.filter(function (r) { return r && r.id && r.name; }) : [];
    } catch (e) { return []; }
  }
  function dateOnly(v) {
    if (!v) return '';
    if (window.LdsDate) return window.LdsDate.dateOnly(v);
    var m = String(v).match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return String(v);
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return m[1] + '.' + m[2] + '.' + m[3] + ' (' + '일월화수목금토'[d.getUTCDay()] + ')';
  }
  function won(n) {
    n = Number(n || 0);
    if (!n) return '—';
    if (n >= 1e12) { var jo = n / 1e12; return (jo >= 10 ? Math.round(jo).toLocaleString('ko-KR') : jo.toFixed(1)) + '조 원'; }
    if (n >= 1e8) { var eok = n / 1e8; return (eok >= 10 ? Math.round(eok).toLocaleString('ko-KR') : eok.toFixed(1)) + '억 원'; }
    return Math.round(n).toLocaleString('ko-KR') + '원';
  }
  function pct(v) {
    v = Number(v || 0);
    return v ? v.toFixed(2).replace(/\.00$/, '') + '%' : '';
  }
  function watchRows() {
    var rows = readWatch().slice();
    var A = window.LetsAuth;
    if (A && A.likes) {
      Object.keys(A.likes).forEach(function (k) {
        if (k.indexOf('people:p:') !== 0) return;
        var id = k.slice(9);
        if (!id || rows.some(function (r) { return r.id === id; })) return;
        var m = A.likes[k] || {};
        rows.unshift({ id: id, name: m.title || id, note: m.subtitle || '', photo: m.image_url || '' });
      });
    }
    return rows.slice(0, 8);
  }
  function personHref(id) { return 'person.html?id=' + encodeURIComponent(id); }
  function cleanTitle(t) { return String(t || '').replace(/\s*·\s*렛츠피플\s*$/, '').trim(); }

  function ensureBlock() {
    var host = document.getElementById('lets-mypage');
    if (!host) return null;
    var wrap = host.querySelector('.mp-wrap');
    if (!wrap) return null;
    var box = wrap.querySelector('.lp-me-ext');
    if (!box) {
      box = document.createElement('section');
      box.className = 'mp-ext lp-me-ext';
      box.setAttribute('data-ext', '');
      box.setAttribute('aria-live', 'polite');
      var after = wrap.querySelector('.mp-stats') || wrap.querySelector('.mp-quick')
        || wrap.querySelector('.mp-guest') || wrap.querySelector('.mp-head');
      if (after && after.parentNode) after.parentNode.insertBefore(box, after.nextSibling);
      else wrap.appendChild(box);
    }
    return box;
  }

  function listHtml(rows) {
    if (!rows.length) return '';
    return '<ul class="mp-extlist">' + rows.map(function (r) {
      return '<li><a href="' + esc(r.href) + '"><span class="n">' + esc(r.name) + '</span>'
        + (r.note ? '<span class="c">' + esc(r.note) + '</span>' : '') + '</a></li>';
    }).join('') + '</ul>';
  }

  function render() {
    var box = ensureBlock();
    if (!box) return;
    var A = window.LetsAuth;
    var logged = !!(A && A.user);
    var watch = watchRows();
    var viewsP = (logged && A && A.myViews)
      ? A.myViews({ limit: 40 }).catch(function () { return []; })
      : Promise.resolve([]);
    var capP = fetch('data/capital_summary.json', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });

    Promise.all([viewsP, capP]).then(function (res) {
      var views = (res[0] || []).filter(function (v) {
        var u = String(v && v.target_url || '');
        return !v.app || v.app === 'people' || u.indexOf('/people/') >= 0;
      }).slice(0, 4).map(function (v) {
        return { href: v.target_url || './', name: cleanTitle(v.title) || '인물', note: dateOnly(v.viewed_at || v.at || v.created_at) };
      });
      var cap = res[1];
      var capHtml = '';
      if (cap && cap.totals) {
        var t = cap.totals;
        capHtml = '<div class="mp-extline"><b>' + Number(t.holding_companies || 0).toLocaleString('ko-KR') + '곳</b>'
          + '<span>지분 보고 기업 · 보유자 ' + Number(t.holders || 0).toLocaleString('ko-KR') + '명 · 평가액 ' + won(t.value_krw) + '</span></div>'
          + (cap.top && cap.top.length ? '<ul class="mp-extlist">' + cap.top.slice(0, 3).map(function (h) {
              return '<li><a href="' + esc(personHref(h.id)) + '"><span class="n">' + esc(h.name) + ' <small>' + esc(h.company) + '</small></span>'
                + '<span class="c">' + esc(pct(h.rate)) + '</span></a></li>';
            }).join('') + '</ul>' : '')
          + '<p class="mp-extnote">금융감독원 전자공시(DART) 임원 현황·보유 보고 기준'
          + (t.basis_latest ? ' · 최근 결산기준일 ' + esc(dateOnly(t.basis_latest)) : '')
          + (t.price_date ? ' · 종가 ' + esc(dateOnly(t.price_date)) : '') + '.</p>';
      }

      box.innerHTML = '<h2>렛츠피플 관심 기록</h2>'
        + '<div class="mp-extline"><b>' + watch.length + '명</b><span>하트로 모은 관심 인물' + (logged ? ' · 계정에 저장됨' : ' · 이 기기에 저장됨') + '</span></div>'
        + (watch.length
          ? listHtml(watch.slice(0, 5).map(function (r) { return { href: personHref(r.id), name: r.name, note: r.note }; }))
          : '<div class="mp-extline" style="margin-top:10px"><span>아직 하트한 인물이 없습니다 — 인물 화면에서 ♥를 누르면 여기에 모입니다.</span></div>')
        + (views.length
          ? '<p class="mp-extlabel">최근 본 인물</p>' + listHtml(views)
          : '')
        + '<p class="mp-extlabel">지분 공시 요약</p>'
        + (capHtml || '<div class="mp-extline"><span>지분 공시 요약을 불러오지 못했습니다.</span></div>')
        + '<div class="mp-quick" style="border:0;padding:12px 0 0">'
        + '<a href="./">렛츠피플 오늘 보기</a><a href="capital.html">지분 공시 전체 보기</a></div>';
    });
  }

  var last = 0;
  function schedule() {
    var now = Date.now();
    if (now - last < 80) return;
    last = now;
    render();
  }

  window.addEventListener('lets-watch-merged', schedule);
  window.addEventListener('lets-watch', schedule);
  window.addEventListener('storage', schedule);
  if (window.LetsAuth && window.LetsAuth.on) {
    ['ready', 'auth', 'likes'].forEach(function (k) { window.LetsAuth.on(k, schedule); });
  }

  var host = document.getElementById('lets-mypage');
  if (host && 'MutationObserver' in window) {
    new MutationObserver(function () {
      if (!host.querySelector('.lp-me-ext')) schedule();
    }).observe(host, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', schedule);
  else schedule();
  setTimeout(schedule, 1200);
})();
