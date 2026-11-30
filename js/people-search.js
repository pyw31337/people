/* Search index: sharded by the first character group of the name.
   A search downloads the shard that can hold its first character, then the
   remaining shards in the background so substring and school/place queries
   keep working without the 14 MB single-file download. */
import { getJSON, normalize } from './people-common.js';

const CHOSUNG = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
const CHOSUNG_SHARD = [0, 0, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 6, 6, 6, 7, 7, 7, 7];

export function shardKeyFor(text) {
  const first = Array.from((text || '').trim())[0];
  if (!first) return '';
  const code = first.codePointAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) return 'h' + CHOSUNG_SHARD[Math.floor((code - 0xac00) / 588)];
  const lower = first.toLowerCase();
  if (lower >= 'a' && lower <= 'i') return 'l0';
  if (lower >= 'j' && lower <= 'r') return 'l1';
  if (lower >= 's' && lower <= 'z') return 'l2';
  if (/\d/.test(first)) return 'num';
  return 'etc';
}

/* Row layout: [id, name, category, aliases, role, education, birthplace, rank, photo] */
export const ROW = { ID: 0, NAME: 1, CATEGORY: 2, ALIASES: 3, ROLE: 4, EDU: 5, BIRTH: 6, RANK: 7, PHOTO: 8 };

export class SearchIndex {
  constructor() {
    this.meta = null;
    this.shards = new Map();
    this.pending = new Map();
    this.failed = new Set();
    this.total = 0;
  }

  async init() {
    this.meta = await getJSON('data/search/meta.json');
    this.total = this.meta.total;
    return this.meta;
  }

  get keys() {
    return (this.meta?.shards || []).map((shard) => shard.key);
  }

  get loadedCount() {
    return this.shards.size;
  }

  get complete() {
    return Boolean(this.meta) && this.shards.size >= this.keys.length;
  }

  get rows() {
    const out = [];
    for (const rows of this.shards.values()) out.push(...rows);
    return out;
  }

  load(key) {
    if (!key || this.shards.has(key) || this.failed.has(key)) return Promise.resolve();
    if (this.pending.has(key)) return this.pending.get(key);
    const request = getJSON('data/search/' + key + '.json')
      .then((rows) => { this.shards.set(key, rows); })
      .catch((error) => { this.failed.add(key); throw error; })
      .finally(() => this.pending.delete(key));
    this.pending.set(key, request);
    return request;
  }

  /** Load the shard for the query's first character first; others follow. */
  async loadFor(query, onProgress) {
    const first = shardKeyFor(query);
    if (first && this.keys.includes(first)) {
      try { await this.load(first); } catch { /* reported through onProgress */ }
      onProgress?.(this);
    }
    for (const key of this.keys) {
      if (this.shards.has(key)) continue;
      try { await this.load(key); } catch { /* keep going: one bad shard must not stop search */ }
      onProgress?.(this);
    }
    onProgress?.(this);
  }
}

export function words(row) {
  const aliases = Array.isArray(row[ROW.ALIASES]) ? row[ROW.ALIASES] : [];
  return normalize([row[ROW.NAME], ...aliases].join(' '));
}

export function haystack(row) {
  return normalize([row[ROW.NAME], ...(row[ROW.ALIASES] || []), row[ROW.ROLE], row[ROW.EDU], row[ROW.BIRTH]].join(' '));
}

export function score(row, query) {
  const name = normalize(row[ROW.NAME]);
  const aliases = (row[ROW.ALIASES] || []).map(normalize);
  if (name === query) return 5000;
  if (aliases.includes(query)) return 4200;
  if (name.startsWith(query)) return 3600;
  if (aliases.some((alias) => alias.startsWith(query))) return 3200;
  if (name.includes(query)) return 2600;
  if (aliases.some((alias) => alias.includes(query))) return 2200;
  if (normalize(row[ROW.EDU]).includes(query)) return 1200;
  if (normalize(row[ROW.BIRTH]).includes(query)) return 1100;
  if (normalize(row[ROW.ROLE]).includes(query)) return 700;
  return 0;
}

export function matches(row, state, query) {
  if (state.categories.size && !state.categories.has(row[ROW.CATEGORY])) return false;
  if (state.photo && !row[ROW.PHOTO]) return false;
  if (state.birth && !normalize(row[ROW.BIRTH]).includes(normalize(state.birth))) return false;
  if (state.edu && !normalize(row[ROW.EDU]).includes(normalize(state.edu))) return false;
  if (query) {
    const hit = score(row, query);
    if (!hit) return false;
    return hit;
  }
  return true;
}
