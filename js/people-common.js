export function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

export function link(value, href, className) {
  const node = element('a', value, className);
  node.href = href;
  return node;
}

export function profileURL(id) {
  return 'person.html?' + new URLSearchParams({ id });
}

export function sourceLink(label, url) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' ? link(label, parsed.href) : null;
  } catch {
    return null;
  }
}

export function portrait(profile) {
  const frame = element('div', null, 'portrait');
  const initial = element('span', Array.from(profile.name)[0]);
  initial.setAttribute('aria-hidden', 'true');
  frame.append(initial);
  if (profile.photo_url) {
    const img = element('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('error', () => img.remove(), { once: true });
    img.src = profile.photo_url;
    frame.append(img);
  }
  return frame;
}

export async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error('Request failed: ' + response.status);
  return response.json();
}

export function workButton(work) {
  const button = element('button', work.title);
  button.type = 'button';
  button.addEventListener('click', () => openWork(work, button));
  return button;
}

const dialog = document.getElementById('work-dialog');
let workTrigger;
let workRequest = 0;
dialog.querySelector('.close-dialog').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => workTrigger?.focus());
dialog.addEventListener('click', (event) => {
  if (event.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) {
    dialog.close();
  }
});

async function openWork(work, trigger) {
  workTrigger = trigger;
  const request = ++workRequest;
  const area = document.getElementById('work-content');
  const heading = element('h2', work.title);
  heading.id = 'work-title';
  area.replaceChildren(heading, element('p', '작품 정보를 불러오는 중입니다.', 'secondary'));
  if (!dialog.open) dialog.showModal();

  try {
    const data = await getJSON('data/works/' + encodeURIComponent(work.id) + '.json');
    if (request !== workRequest || !dialog.open) return;
    const credits = element('ul', null, 'simple-list');
    for (const credit of data.credits) {
      const item = element('li');
      item.append(link(credit.name, profileURL(credit.id)), ' · ' + credit.role);
      credits.append(item);
    }
    area.replaceChildren(heading, element('p', data.type + ' · ' + data.year + ' · ' + data.title_en), credits);
    const source = sourceLink(data.source + ' 작품 원문', data.source_url);
    if (source) {
      const p = element('p');
      p.append(source);
      area.append(p);
    }
  } catch {
    if (request === workRequest) area.replaceChildren(heading, element('p', '작품 정보를 불러오지 못했습니다. 닫고 다시 열어 주세요.'));
  }
}
