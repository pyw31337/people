const searchURL = new URL('../data/search.json', self.location.href);
let indexPromise;

function fold(text) {
  return text.normalize('NFKC').toLowerCase().trim().replace(/\s+/g, ' ');
}

function compact(text) {
  return text.replace(/[^\p{L}\p{N}]/gu, '');
}

function loadIndex() {
  indexPromise ??= fetch(searchURL).then((response) => {
    if (!response.ok) throw new Error('Search index unavailable');
    return response.json();
  }).then((rows) => rows.map(([id, name, category, aliases, context, rank]) => {
    const titles = [name, ...aliases].map(fold);
    const fullText = fold(context);
    return { id, name, category, context, rank, titles, compactTitles: titles.map(compact), fullText };
  })).catch((error) => {
    indexPromise = undefined;
    throw error;
  });
  return indexPromise;
}

function score(row, query, compressed, terms, categoryLabels) {
  if (!query) return row.rank;
  if (row.titles[0] === query) return 7000 + row.rank;
  if (row.titles.includes(query) || (compressed && row.compactTitles.includes(compressed))) return 6500 + row.rank;
  if (row.titles.some((title) => title.startsWith(query))) return 4500 + row.rank;
  if (row.titles.some((title) => title.includes(query))) return 3000 + row.rank;
  const fullText = row.fullText + ' ' + fold(categoryLabels[row.category] || '');
  return terms.every((term) => fullText.includes(term)) ? row.rank : -1;
}

let lastQuery;
let lastKey;
let latest = 0;

self.addEventListener('message', async ({ data }) => {
  const { id, query, category, categoryLabels, offset, size } = data;
  latest = id;
  try {
    const index = await loadIndex();
    if (id !== latest) return;
    const normalized = fold(query);
    const cacheKey = category + '\n' + normalized;
    if (cacheKey !== lastKey) {
      const compressed = compact(normalized);
      const terms = normalized.split(' ');
      lastQuery = [];
      for (const row of index) {
        if (category && row.category !== category) continue;
        const points = score(row, normalized, compressed, terms, categoryLabels);
        if (points >= 0) lastQuery.push({ row, points });
      }
      lastQuery.sort((a, b) => b.points - a.points || a.row.id.localeCompare(b.row.id));
      lastKey = cacheKey;
    }
    const items = lastQuery.slice(offset, offset + size).map(({ row }) => ({
      id: row.id, name: row.name, category: row.category, context: row.context.slice(0, 145)
    }));
    self.postMessage({ id, items, total: lastQuery.length, offset });
  } catch {
    if (id === latest) self.postMessage({ id, error: true, offset });
  }
});
