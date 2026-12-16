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
