/* ============================================================
   people — 320px (i) 말풍선 런타임 클램프
   저장소 경로: js/mobile-320-p1p2.js  (신규 파일)
   대상: P-P1-1 (.info-tip-bubble 우측 잘림), 관계 .nb-tip 위치 클램프
   기준: mobile-320-review/review-people.md (2026-12-11)

   왜 JS가 필요한가:
   - .info-tip-bubble은 CSS만으로 left:50% + translateX(-50%) 중앙 정렬이라
     우측 끝 트리거에서는 CSS 변형만으로 모든 경우를 못 막는다.
     (css/mobile-320-p1p2.css가 우측 끝 트리거용 right:0 변형 + 최대폭
     축소는 이미 적용. 이 JS는 나머지 모든 트리거의 최종 안전망이다.)
   - .nb-tip은 left/top을 JS가 정하는데 해당 JS(assets/nbp/lib.js) 확인이
     안 됐다(리뷰 시점 조회 실패 + 이번 429). 이 파일은 nb-tip이 열린 뒤에
     위치만 클램프하고, 여는 로직은 건드리지 않는다.
     ※ 재대조 2026-12-11: lib.js showTip(L132)이 이미 클램프한다
     (L191 left, L193-197 위/아래 뒤집기). 이 파일의 clampNbTip은
     중복 안전망이다. .info-tip-bubble 쪽이 이 파일의 본목적이다.

   적용: 각 HTML의 </body> 직전에
         <script src="js/mobile-320-p1p2.js" defer></script> 추가.
         업로드 전, (i) 말풍선을 여는 기존 JS가 있는지 main에서 대조하고,
         중복 클램프가 있으면 이 파일 쪽을 끄거나 합칠 것.
         ※ 재대조: (i) 말풍선은 CSS :hover/:focus-within/.open으로 열리고
         (people.css L1122) 별도 위치 JS가 없어 중복 클램프는 없다.
   ============================================================ */
(function () {
  'use strict';

  var MARGIN = 8; // 뷰포트 가장자리 여백(px)

  // 말풍선을 뷰포트 안에 클램프 + 위/아래 뒤집기
  //
  // 주의: getBoundingClientRect()는 '뷰포트' 좌표인데, 말풍선에 넣는 left/top은
  // '절대 위치 기준 상자(offsetParent)' 기준 좌표다. 두 좌표계를 섞으면
  // (예전 구현) 기준 상자가 화면 왼쪽에서 떨어져 있을수록 말풍선이 오히려
  // 더 오른쪽으로 밀려나 화면 밖으로 나갔다. 그래서 항상 기준 상자의
  // 위치를 빼서 CSS 좌표로 되돌려 놓는다.
  function clampBubble(bubble) {
    if (!bubble) return;

    // 이전에 넣어 둔 인라인 위치를 지우고 CSS가 정한 원래 자리에서 다시 잰다.
    bubble.style.transform = '';
    bubble.style.left = '';
    bubble.style.top = '';
    bubble.style.bottom = '';

    var rect = bubble.getBoundingClientRect();
    if (!rect.width) return;
    var vw = window.innerWidth;
    var vh = window.innerHeight;
    var left = rect.left;
    var top = rect.top;

    // 좌우 클램프: 우단이 뷰포트를 넘으면 왼쪽으로, 좌단이 넘으면 오른쪽으로
    if (rect.right > vw - MARGIN) left -= (rect.right - (vw - MARGIN));
    if (left + rect.width > vw - MARGIN) left = vw - MARGIN - rect.width;
    if (left < MARGIN) left = MARGIN;
    // 세로: 아래가 넘치면 위로 뒤집고, 위가 넘치면 아래로
    if (rect.bottom > vh - MARGIN) top -= (rect.bottom - (vh - MARGIN));
    if (top < MARGIN) top = MARGIN;

    // 뷰포트 좌표 → 기준 상자(패딩 박스) 기준 CSS 좌표
    var parent = bubble.offsetParent || document.body;
    var origin = parent.getBoundingClientRect();
    var originLeft = origin.left + (parent.clientLeft || 0);
    var originTop = origin.top + (parent.clientTop || 0);

    bubble.style.transform = 'none';
    bubble.style.left = Math.round(left - originLeft) + 'px';
    bubble.style.top = Math.round(top - originTop) + 'px';
    bubble.style.bottom = 'auto';
  }

  // (i) 트리거가 클릭·터치·포커스로 말풍선을 연 직후 클램프
  function onOpen(event) {
    var trigger = event.target.closest
      ? event.target.closest('.info-tip, .info-tip-btn, [data-info-tip]')
      : null;
    if (!trigger) return;
    requestAnimationFrame(function () {
      var bubble = trigger.querySelector('.info-tip-bubble')
        || trigger.parentElement.querySelector('.info-tip-bubble')
        || document.querySelector('.info-tip-bubble.on, .info-tip-bubble[aria-hidden="false"]');
      clampBubble(bubble);
    });
  }

  // .nb-tip은 JS가 left/top을 정하므로, 나타난 뒤 위치만 클램프
  function clampNbTip() {
    var tip = document.querySelector('.nb-tip');
    if (!tip || tip.offsetParent === null) return;
    var rect = tip.getBoundingClientRect();
    var vw = window.innerWidth;
    var maxLeft = vw - rect.width - MARGIN;
    var left = Math.max(MARGIN, Math.min(rect.left, maxLeft));
    if (Math.abs(left - rect.left) > 1) tip.style.left = left + 'px';
  }

  document.addEventListener('click', onOpen, true);
  document.addEventListener('focusin', onOpen, true);
  // :hover 로만 열리는 말풍선도 마우스가 올라간 순간 자리를 잡게 한다.
  document.addEventListener('mouseover', onOpen, true);
  // .nb-tip 감시: style/class 변경으로 나타날 때 클램프
  if ('MutationObserver' in window) {
    var observer = new MutationObserver(function () { clampNbTip(); });
    observer.observe(document.documentElement, {
      attributes: true, attributeFilter: ['style', 'class'], subtree: true
    });
  }
  window.addEventListener('resize', clampNbTip);
})();


/* ============================================================
   2026-12-23 모바일 퍼스트 UI · 백드롭 바텀시트 선택기
   ============================================================ */
(function () {
  var CHEV_SVG = '<svg class="mob-pick-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';

  var sheetEl = null;
  var sheetTitleEl = null;
  var sheetBodyEl = null;
  var sheetResetBtn = null;
  var activeTrigger = null;

  function ensureSheet() {
    if (sheetEl) return sheetEl;
    sheetEl = document.createElement('div');
    sheetEl.id = 'mob-picker-sheet';
    sheetEl.className = 'mob-sheet';
    sheetEl.setAttribute('role', 'dialog');
    sheetEl.setAttribute('aria-modal', 'true');
    sheetEl.setAttribute('aria-labelledby', 'mob-sheet-title');
    sheetEl.innerHTML =
      '<div class="mob-sheet-scrim" data-mob-close></div>' +
      '<div class="mob-sheet-panel">' +
        '<div class="mob-sheet-grip" aria-hidden="true"></div>' +
        '<div class="mob-sheet-head">' +
          '<b class="mob-sheet-title" id="mob-sheet-title">선택</b>' +
          '<div class="mob-sheet-actions">' +
            '<button type="button" class="mob-sheet-reset" id="mob-sheet-reset" hidden>초기화</button>' +
            '<button type="button" class="mob-sheet-close" data-mob-close aria-label="닫기">✕</button>' +
          '</div>' +
        '</div>' +
        '<div class="mob-sheet-body" id="mob-sheet-body"></div>' +
      '</div>';
    document.body.appendChild(sheetEl);
    sheetTitleEl = sheetEl.querySelector('#mob-sheet-title');
    sheetBodyEl = sheetEl.querySelector('#mob-sheet-body');
    sheetResetBtn = sheetEl.querySelector('#mob-sheet-reset');

    sheetEl.addEventListener('click', function (e) {
      if (e.target && e.target.hasAttribute('data-mob-close')) closeSheet();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && sheetEl && sheetEl.classList.contains('open')) closeSheet();
    });
    return sheetEl;
  }

  function closeSheet() {
    if (!sheetEl) return;
    sheetEl.classList.remove('open');
    document.body.style.overflow = '';
    if (activeTrigger) {
      activeTrigger.setAttribute('aria-expanded', 'false');
      activeTrigger = null;
    }
  }

  function openSheet(opts) {
    ensureSheet();
    activeTrigger = opts.trigger || null;
    if (activeTrigger) activeTrigger.setAttribute('aria-expanded', 'true');
    sheetTitleEl.textContent = opts.title || '선택';
    if (opts.onReset) {
      sheetResetBtn.hidden = false;
      sheetResetBtn.textContent = opts.resetLabel || '전체 선택';
      sheetResetBtn.onclick = function () {
        opts.onReset();
        closeSheet();
      };
    } else {
      sheetResetBtn.hidden = true;
      sheetResetBtn.onclick = null;
    }
    sheetBodyEl.innerHTML = '';
    (opts.items || []).forEach(function (item) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'mob-opt' + (item.selected ? ' is-selected' : '');
      if (item.disabled) btn.disabled = true;

      var left = document.createElement('span');
      left.className = 'mob-opt-left';
      if (item.dotColor) {
        var dot = document.createElement('span');
        dot.className = 'mob-opt-dot';
        dot.style.setProperty('--opt-dot', item.dotColor);
        left.appendChild(dot);
      }
      var lbl = document.createElement('span');
      lbl.className = 'mob-opt-label';
      lbl.textContent = item.label;
      left.appendChild(lbl);

      var right = document.createElement('span');
      right.className = 'mob-opt-right';
      if (item.count !== undefined && item.count !== '') {
        var c = document.createElement('span');
        c.textContent = String(item.count);
        right.appendChild(c);
      }
      if (item.selected) {
        var chk = document.createElement('span');
        chk.className = 'mob-opt-check';
        chk.setAttribute('aria-hidden', 'true');
        chk.textContent = '✓';
        right.appendChild(chk);
      }
      btn.appendChild(left);
      btn.appendChild(right);
      btn.addEventListener('click', function () {
        if (item.disabled) return;
        item.onSelect();
        if (opts.closeOnSelect !== false) closeSheet();
      });
      sheetBodyEl.appendChild(btn);
    });
    sheetEl.classList.add('open');
    document.body.style.overflow = 'hidden';
    var closeBtn = sheetEl.querySelector('.mob-sheet-close');
    if (closeBtn) closeBtn.focus();
  }

  function makeTrigger(labelText, extraClass) {
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'mob-pick-btn' + (extraClass ? ' ' + extraClass : '');
    btn.setAttribute('aria-haspopup', 'dialog');
    btn.setAttribute('aria-expanded', 'false');
    btn.innerHTML = '<span class="mob-pick-label"></span>' + CHEV_SVG;
    btn.querySelector('.mob-pick-label').textContent = labelText;
    return btn;
  }

  function setTriggerLabel(btn, text, isActive) {
    var lbl = btn.querySelector('.mob-pick-label');
    if (lbl && lbl.textContent !== text) lbl.textContent = text;
    var active = Boolean(isActive);
    if (btn.classList.contains('is-active') !== active) btn.classList.toggle('is-active', active);
  }

  function chipText(el) {
    var clone = el.cloneNode(true);
    var nums = clone.querySelectorAll('.num, .c, span');
    nums.forEach(function (n) { n.remove(); });
    return (clone.textContent || '').trim();
  }

  function chipCount(el) {
    var n = el.querySelector('.num, .c, span');
    return n ? (n.textContent || '').trim() : '';
  }

  /* ── 1. people.html ── */
  function initPeoplePage() {
    var searchForm = document.getElementById('search');
    var heroCats = document.getElementById('hero-cats');
    var sortMenu = document.getElementById('sort-menu');
    var sortBtn = document.getElementById('sort-btn');
    var filterOpen = document.getElementById('filter-open');
    if (!searchForm || !heroCats) return;

    // 검색창 1줄 래핑 + 검색 버튼('검색') 노출 — 엔터·버튼 클릭 모두 폼 submit으로 검색
    if (!searchForm.parentElement.classList.contains('mob-search-row')) {
      var row = document.createElement('div');
      row.className = 'mob-search-row';
      searchForm.parentNode.insertBefore(row, searchForm);
      row.appendChild(searchForm);
    }
    var goBtn = searchForm.querySelector('.gosearch-go');
    if (goBtn && goBtn.textContent.trim() !== '검색') goBtn.textContent = '검색';

    // 정렬('추천순 ▾') 모바일 트리거 → 목록 상단 헤더(뷰 전환 우측)로 이동
    var headToolsForSort = document.querySelector('#directory .head-tools');
    var mobSortBtn = document.getElementById('mob-sort-trigger');
    if (!mobSortBtn) {
      mobSortBtn = makeTrigger('추천순', 'mob-sort-btn');
      mobSortBtn.id = 'mob-sort-trigger';

      var syncSort = function () {
        if (!sortMenu) return;
        var checked = sortMenu.querySelector('button[aria-checked="true"]');
        var label = checked ? checked.textContent.trim() : '추천순';
        var shortLabel = label === '이름 가나다순' ? '가나다순' : (label === '사진 있는 인물 먼저' ? '사진순' : label);
        setTriggerLabel(mobSortBtn, shortLabel, checked && checked.dataset.sort !== 'rank');
      };
      mobSortBtn.addEventListener('click', function () {
        if (!sortMenu) return;
        var btns = Array.prototype.slice.call(sortMenu.querySelectorAll('button[data-sort]'));
        openSheet({
          title: '정렬 기준',
          trigger: mobSortBtn,
          items: btns.map(function (b) {
            return {
              label: b.textContent.trim(),
              selected: b.getAttribute('aria-checked') === 'true',
              onSelect: function () { b.click(); setTimeout(syncSort, 30); }
            };
          })
        });
      });
      if (sortBtn) {
        new MutationObserver(syncSort).observe(sortBtn, { childList: true, subtree: true, characterData: true });
      }
      if (sortMenu) {
        new MutationObserver(syncSort).observe(sortMenu, { attributes: true, subtree: true, attributeFilter: ['aria-checked'] });
      }
      syncSort();
    }
    if (headToolsForSort && mobSortBtn.parentNode !== headToolsForSort) headToolsForSort.appendChild(mobSortBtn);

    // 1줄 접힘 분야 트리거 + 상세 필터 트리거
    var filterBar = document.createElement('div');
    filterBar.className = 'mob-filter-bar';
    var catTrigger = makeTrigger('모든 분야');
    catTrigger.id = 'mob-cat-trigger';
    var detailTrigger = makeTrigger('상세 필터', 'mob-pick-btn--compact');
    detailTrigger.id = 'mob-detail-filter-trigger';
    filterBar.appendChild(catTrigger);
    filterBar.appendChild(detailTrigger);
    // 대분류(모든 분야)·상세 필터를 검색창보다 위에 배치
    var searchAnchor = searchForm.closest('.mob-search-row') || searchForm;
    searchAnchor.parentNode.insertBefore(filterBar, searchAnchor);

    var syncCats = function () {
      var btns = Array.prototype.slice.call(heroCats.querySelectorAll('button'));
      var active = btns.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; });
      if (!active.length) {
        setTriggerLabel(catTrigger, '모든 분야', false);
      } else if (active.length === 1) {
        setTriggerLabel(catTrigger, chipText(active[0]), true);
      } else {
        setTriggerLabel(catTrigger, chipText(active[0]) + ' 외 ' + (active.length - 1), true);
      }
    };

    var syncDetailCount = function () {
      var badge = document.getElementById('filter-count');
      var cnt = badge ? (badge.textContent || '').trim() : '';
      if (cnt && cnt !== '0') {
        setTriggerLabel(detailTrigger, '필터 ' + cnt, true);
      } else {
        setTriggerLabel(detailTrigger, '상세 필터', false);
      }
    };

    // 디렉터리 건수('48명')를 리스트·그리드 뷰 전환 줄 좌측 끝으로 동기화
    var headTools = document.querySelector('#directory .head-tools');
    var countLineEl = document.getElementById('count-line');
    if (headTools && countLineEl && !document.getElementById('mob-dir-count')) {
      var dirCount = document.createElement('span');
      dirCount.id = 'mob-dir-count';
      dirCount.className = 'mob-dir-count num';
      headTools.insertBefore(dirCount, headTools.firstChild);
      var syncDirCount = function () {
        var txt = (countLineEl.textContent || '').trim();
        var noteEl = document.getElementById('count-note');
        var note = noteEl ? (noteEl.textContent || '').trim() : '';
        var key = txt + '\u0000' + note;
        if (dirCount.dataset.key !== key) {
          dirCount.dataset.key = key;
          dirCount.textContent = '';
          var main = document.createElement('span');
          main.className = 'mob-dir-count-main';
          main.textContent = txt;
          dirCount.appendChild(main);
          if (note) {
            var sub = document.createElement('span');
            sub.className = 'mob-dir-count-note';
            sub.textContent = note;
            dirCount.appendChild(sub);
          }
        }
      };
      new MutationObserver(syncDirCount).observe(countLineEl.parentNode, { childList: true, subtree: true, characterData: true });
      syncDirCount();
    }

    // 모바일 ☰ 메뉴 안에도 '상세 필터' 진입점 추가 (헤더 로고 우측 중복 필터 아이콘 대체)
    var lpNav = document.querySelector('.lp-head .lp-nav');
    if (lpNav && filterOpen && !lpNav.querySelector('.mob-nav-filter')) {
      var navFilterBtn = document.createElement('button');
      navFilterBtn.type = 'button';
      navFilterBtn.className = 'mob-nav-filter';
      navFilterBtn.textContent = '상세 필터';
      navFilterBtn.addEventListener('click', function () {
        var head = lpNav.closest('.lp-head');
        if (head) {
          head.classList.remove('is-open');
          var mbtn = head.querySelector('.lp-menu-btn');
          if (mbtn) mbtn.setAttribute('aria-expanded', 'false');
        }
        filterOpen.click();
      });
      lpNav.appendChild(navFilterBtn);
    }

    catTrigger.addEventListener('click', function () {
      var btns = Array.prototype.slice.call(heroCats.querySelectorAll('button'));
      var active = btns.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; });
      var heroCountEl = document.getElementById('hero-count');
      var totalCount = heroCountEl ? (heroCountEl.textContent || '').trim() : '';
      if (!totalCount || totalCount === '—') {
        var sum = btns.reduce(function (acc, b) {
          var n = parseInt(chipCount(b).replace(/[^0-9]/g, ''), 10);
          return acc + (isNaN(n) ? 0 : n);
        }, 0);
        totalCount = sum > 0 ? sum.toLocaleString('ko-KR') : '';
      }
      var items = [{
        label: '모든 분야',
        count: totalCount,
        selected: active.length === 0,
        onSelect: function () {
          active.forEach(function (b) { b.click(); });
          setTimeout(syncCats, 30);
        }
      }];
      btns.forEach(function (b) {
        items.push({
          label: chipText(b),
          count: chipCount(b),
          selected: b.getAttribute('aria-pressed') === 'true',
          onSelect: function () {
            b.click();
            setTimeout(syncCats, 30);
          }
        });
      });
      openSheet({
        title: '분야 선택',
        trigger: catTrigger,
        onReset: active.length ? function () { active.forEach(function (b) { b.click(); }); setTimeout(syncCats, 30); } : null,
        resetLabel: '전체 해제',
        items: items
      });
    });

    detailTrigger.addEventListener('click', function () {
      if (filterOpen) filterOpen.click();
    });

    new MutationObserver(syncCats).observe(heroCats, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-pressed'] });
    var filterCountEl = document.getElementById('filter-count');
    if (filterCountEl) {
      new MutationObserver(syncDetailCount).observe(filterCountEl, { childList: true, subtree: true, characterData: true, attributes: true });
    }
    syncCats();
    syncDetailCount();
  }

  /* ── 2. relations.html ── */
  function initRelationsPage() {
    var relTypes = document.getElementById('rel-types');
    if (!relTypes) return;

    var trigger = makeTrigger('전체 관계·유형');
    trigger.id = 'mob-rel-types-trigger';
    relTypes.parentNode.insertBefore(trigger, relTypes);

    var getButtons = function () {
      return Array.prototype.slice.call(relTypes.querySelectorAll('button[data-type]'));
    };

    var sync = function () {
      var btns = getButtons();
      var enabled = btns.filter(function (b) { return !b.disabled; });
      var pressed = enabled.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; });
      if (!enabled.length || pressed.length === enabled.length) {
        setTriggerLabel(trigger, '전체 관계·유형' + (enabled.length ? ' (' + enabled.length + ')' : ''), false);
      } else if (pressed.length === 0) {
        setTriggerLabel(trigger, '선택된 유형 없음', true);
      } else if (pressed.length === 1) {
        setTriggerLabel(trigger, chipText(pressed[0]), true);
      } else {
        setTriggerLabel(trigger, chipText(pressed[0]) + ' 외 ' + (pressed.length - 1), true);
      }
    };

    trigger.addEventListener('click', function () {
      var btns = getButtons();
      var enabled = btns.filter(function (b) { return !b.disabled; });
      var pressed = enabled.filter(function (b) { return b.getAttribute('aria-pressed') === 'true'; });
      var allActive = enabled.length > 0 && pressed.length === enabled.length;

      var selectAll = function () {
        enabled.forEach(function (b) {
          if (b.getAttribute('aria-pressed') !== 'true') b.click();
        });
        setTimeout(sync, 30);
      };

      var totalRelCount = enabled.reduce(function (acc, b) {
        var n = parseInt(chipCount(b).replace(/[^0-9]/g, ''), 10);
        return acc + (isNaN(n) ? 0 : n);
      }, 0);
      var items = [{
        label: '전체 관계·유형',
        count: totalRelCount > 0 ? totalRelCount.toLocaleString('ko-KR') : (enabled.length + '종'),
        selected: allActive,
        onSelect: selectAll
      }];

      enabled.forEach(function (b) {
        var dot = b.querySelector('i');
        var dotBg = dot ? getComputedStyle(dot).backgroundColor : '';
        var isSingleSelected = !allActive && b.getAttribute('aria-pressed') === 'true';
        items.push({
          label: chipText(b),
          count: chipCount(b),
          dotColor: dotBg || '#64748b',
          selected: isSingleSelected,
          onSelect: function () {
            if (allActive) {
              // 전체 활성 상태에서 하나를 고르면 그 유형만 집중 보기
              enabled.forEach(function (other) {
                if (other !== b && other.getAttribute('aria-pressed') === 'true') other.click();
              });
            } else if (pressed.length === 1 && pressed[0] === b) {
              // 단독 선택된 항목을 다시 누르면 전체 복원
              selectAll();
              return;
            } else {
              b.click();
            }
            setTimeout(sync, 30);
          }
        });
      });

      openSheet({
        title: '노드·관계 유형 선택',
        trigger: trigger,
        onReset: !allActive ? selectAll : null,
        resetLabel: '전체 보기',
        items: items
      });
    });

    new MutationObserver(sync).observe(relTypes, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-pressed', 'disabled'] });
    sync();
  }

  /* ── 3. 공용 섹션 점프(.pol-jump) 1줄 트리거 ── */
  function initJumpMenu() {
    var nav = document.querySelector('.pol-jump');
    if (!nav) return;
    var links = Array.prototype.slice.call(nav.querySelectorAll('a[href^="#"]'));
    if (links.length < 3) return;

    var wrap = document.createElement('div');
    wrap.className = 'mob-jump-wrap';
    var trigger = makeTrigger('섹션 바로가기 · ' + links[0].textContent.trim());
    trigger.id = 'mob-jump-trigger';
    wrap.appendChild(trigger);
    nav.parentNode.insertBefore(wrap, nav);

    trigger.addEventListener('click', function () {
      var currentHash = location.hash;
      openSheet({
        title: '섹션 바로가기',
        trigger: trigger,
        items: links.map(function (a) {
          var href = a.getAttribute('href');
          return {
            label: a.textContent.trim(),
            selected: currentHash === href,
            onSelect: function () {
              setTriggerLabel(trigger, '섹션 · ' + a.textContent.trim(), true);
              var target = document.querySelector(href);
              if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
              if (history.replaceState) history.replaceState(null, '', href);
            }
          };
        })
      });
    });
  }

  /* ── 4. politics.html: 대형 범례 1줄 접힘 + 860px 테이블 카드화 ── */
  function initPoliticsPage() {
    initJumpMenu();

    // 4-A. 860px 테이블에 data-label 부여 (모바일 카드 렌더링용)
    var annotateTables = function () {
      var tables = document.querySelectorAll('table.pol-table');
      tables.forEach(function (table) {
        var headers = Array.prototype.slice.call(table.querySelectorAll('thead th')).map(function (th) {
          return (th.textContent || '').replace(/\s+/g, ' ').trim();
        });
        if (!headers.length) return;
        table.querySelectorAll('tbody tr').forEach(function (tr) {
          Array.prototype.slice.call(tr.children).forEach(function (td, idx) {
            if (headers[idx] && !td.getAttribute('data-label')) {
              td.setAttribute('data-label', headers[idx]);
            }
          });
        });
      });
    };

    // 4-B. 버튼 5개 이상인 .pol-legend 1줄 접힘 트리거화
    var wireLegends = function () {
      var legends = document.querySelectorAll('.pol-legend');
      legends.forEach(function (legend) {
        var btns = Array.prototype.slice.call(legend.querySelectorAll('button.chip'));
        if (btns.length < 5) return;
        legend.classList.add('is-collapsed-mobile');
        var wrap = legend.previousElementSibling;
        if (!wrap || !wrap.classList.contains('mob-legend-wrap')) {
          wrap = document.createElement('div');
          wrap.className = 'mob-legend-wrap';
          var title = legend.getAttribute('aria-label') || '항목 선택';
          var trig = makeTrigger(title);
          wrap.appendChild(trig);
          legend.parentNode.insertBefore(wrap, legend);

          trig.addEventListener('click', function () {
            var curBtns = Array.prototype.slice.call(legend.querySelectorAll('button.chip'));
            var onBtns = curBtns.filter(function (b) { return b.classList.contains('on'); });
            var selectAll = function () {
              curBtns.forEach(function (b) { if (!b.classList.contains('on')) b.click(); });
              setTimeout(syncOne, 30);
            };
            openSheet({
              title: title,
              trigger: trig,
              onReset: onBtns.length !== curBtns.length ? selectAll : null,
              resetLabel: '전체 선택',
              items: curBtns.map(function (b) {
                var c = b.style.getPropertyValue('--c') || getComputedStyle(b).getPropertyValue('--c') || '#64748b';
                return {
                  label: b.textContent.trim(),
                  dotColor: c.trim() || '#64748b',
                  selected: b.classList.contains('on'),
                  onSelect: function () { b.click(); setTimeout(syncOne, 30); }
                };
              })
            });
          });
        }
        var trigBtn = wrap.querySelector('.mob-pick-btn');
        var syncOne = function () {
          var curBtns = Array.prototype.slice.call(legend.querySelectorAll('button.chip'));
          var onBtns = curBtns.filter(function (b) { return b.classList.contains('on'); });
          var base = legend.getAttribute('aria-label') || '항목 선택';
          if (onBtns.length === curBtns.length) {
            setTriggerLabel(trigBtn, base + ' · 전체 ' + curBtns.length + '개', false);
          } else if (onBtns.length === 1) {
            setTriggerLabel(trigBtn, onBtns[0].textContent.trim(), true);
          } else {
            setTriggerLabel(trigBtn, base + ' · ' + onBtns.length + '/' + curBtns.length + '개', true);
          }
        };
        syncOne();
      });
    };

    var main = document.getElementById('main');
    if (main) {
      var polBusy = false;
      var polTimer = 0;
      var polObs = new MutationObserver(function () {
        if (polBusy) return;
        clearTimeout(polTimer);
        polTimer = setTimeout(function () {
          polBusy = true;
          try {
            annotateTables();
            wireLegends();
          } finally {
            polBusy = false;
          }
        }, 60);
      });
      polObs.observe(main, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    }
    annotateTables();
    wireLegends();
  }

  /* ── 5. crime.html: 점프 + 사건 유형 1줄 트리거 ── */
  function initCrimePage() {
    initJumpMenu();
    var kinds = document.getElementById('crime-kinds');
    if (!kinds) return;

    var trigger = makeTrigger('모든 사건 유형');
    trigger.id = 'mob-crime-kind-trigger';
    kinds.parentNode.insertBefore(trigger, kinds);

    var sync = function () {
      var btns = Array.prototype.slice.call(kinds.querySelectorAll('button'));
      var active = btns.find(function (b) { return b.getAttribute('aria-pressed') === 'true' || b.classList.contains('on'); });
      if (!active || chipText(active) === '전체') {
        setTriggerLabel(trigger, '모든 사건 유형', false);
      } else {
        setTriggerLabel(trigger, chipText(active), true);
      }
    };

    trigger.addEventListener('click', function () {
      var btns = Array.prototype.slice.call(kinds.querySelectorAll('button'));
      openSheet({
        title: '사건 유형 선택',
        trigger: trigger,
        items: btns.map(function (b) {
          return {
            label: chipText(b),
            count: chipCount(b),
            selected: b.getAttribute('aria-pressed') === 'true' || b.classList.contains('on'),
            onSelect: function () { b.click(); setTimeout(sync, 30); }
          };
        })
      });
    });

    new MutationObserver(sync).observe(kinds, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-pressed', 'class'] });
    sync();
  }

  /* ── 6. orgs.html: 조직 유형 9개 칩 → 1줄 트리거 ── */
  function initOrgsPage() {
    var orgTypes = document.getElementById('org-types');
    if (!orgTypes) return;

    var trigger = makeTrigger('모든 조직 유형');
    trigger.id = 'mob-org-type-trigger';
    trigger.style.marginTop = '8px';
    orgTypes.parentNode.insertBefore(trigger, orgTypes);

    var isMoreBtn = function (b) {
      return b.classList.contains('chip-more') || b.classList.contains('herochip-more');
    };
    var sync = function () {
      var btns = Array.prototype.slice.call(orgTypes.querySelectorAll('button')).filter(function (b) {
        return !isMoreBtn(b);
      });
      var active = btns.find(function (b) { return b.getAttribute('aria-pressed') === 'true'; });
      if (!active || chipText(active) === '전체') {
        setTriggerLabel(trigger, '모든 조직 유형', false);
      } else {
        setTriggerLabel(trigger, chipText(active), true);
      }
    };

    trigger.addEventListener('click', function () {
      // 숨겨진 더보기 칩이 있으면 펼쳐서 전체 옵션을 시트에 표시
      var moreBtn = orgTypes.querySelector('button.chip-more, button.herochip-more');
      if (moreBtn && moreBtn.getAttribute('aria-expanded') !== 'true') moreBtn.click();
      var btns = Array.prototype.slice.call(orgTypes.querySelectorAll('button')).filter(function (b) {
        return !isMoreBtn(b);
      });
      openSheet({
        title: '조직 유형 선택',
        trigger: trigger,
        items: btns.map(function (b) {
          var rawCnt = b.dataset.count;
          var cnt = rawCnt !== undefined && rawCnt !== ''
            ? Number(rawCnt).toLocaleString('ko-KR')
            : chipCount(b);
          return {
            label: chipText(b),
            count: cnt,
            selected: b.getAttribute('aria-pressed') === 'true',
            onSelect: function () { b.click(); setTimeout(sync, 30); }
          };
        })
      });
    });

    new MutationObserver(sync).observe(orgTypes, { childList: true, subtree: true, attributes: true, attributeFilter: ['aria-pressed'] });
    sync();
  }

  function boot() {
    var page = document.body ? document.body.getAttribute('data-page') : '';
    if (page === 'people') initPeoplePage();
    else if (page === 'relations') initRelationsPage();
    else if (page === 'politics') initPoliticsPage();
    else if (page === 'crime') initCrimePage();
    else if (page === 'orgs') initOrgsPage();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
