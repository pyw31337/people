import { getJSON, normalize } from './people-common.js';

export const ROW = {
  ID: 0, NAME: 1, CATEGORY: 2, ALIASES: 3, ROLE: 4, EDU: 5, BIRTH: 6, RANK: 7, PHOTO: 8,
  YEAR: 9, ORG: 10, SCHOOLS: 11, PLACES: 12, JOBS: 13, POSITION: 14, AFFILIATION_YEARS: 15
};

function details(row) {
  return [row[ROW.ROLE], row[ROW.ORG], ...row[ROW.SCHOOLS], ...row[ROW.PLACES], ...row[ROW.JOBS], row[ROW.POSITION]];
}

export function score(row, query, includeDetails = true) {
  const name = normalize(row[ROW.NAME]);
  const aliases = row[ROW.ALIASES].map(normalize);
  if (name === query) return 5000;
  if (aliases.includes(query)) return 4200;
  if (name.startsWith(query)) return 3600;
  if (aliases.some((alias) => alias.startsWith(query))) return 3200;
  if (name.includes(query)) return 2600;
  if (aliases.some((alias) => alias.includes(query))) return 2200;
  return includeDetails && details(row).some((value) => normalize(value).includes(query)) ? 700 : 0;
}

export function matches(row, state, query, includeDetails = true) {
  if (state.categories.size && !state.categories.has(row[ROW.CATEGORY])) return false;
  if (state.photo && !row[ROW.PHOTO]) return false;
  if (state.birth && !row[ROW.PLACES].some((place) => normalize(place).includes(normalize(state.birth)))) return false;
  if (state.edu && !row[ROW.SCHOOLS].some((school) => normalize(school).includes(normalize(state.edu)))) return false;
  if (state.org && !normalize(row[ROW.ORG]).includes(normalize(state.org))) return false;
  if (state.orgYear && !row[ROW.AFFILIATION_YEARS].some(([start, end]) => start <= state.orgYear && state.orgYear <= end)) return false;
  return query ? score(row, query, includeDetails) : true;
}

export class SearchIndex {
  constructor() {
    this.meta = null;
    this.cache = new Map();
  }

  get(path) {
    if (!this.cache.has(path)) {
      this.cache.set(path, getJSON('data/search/' + path + '.json').catch((error) => {
        this.cache.delete(path);
        throw error;
      }));
    }
    return this.cache.get(path);
  }

  async route(kind, query, all) {
    if (!query) return all;
    const chars = Array.from(query);
    const grams = [chars.slice(0, 2).join(''), chars.slice(-2).join('')];
    const masks = await Promise.all([...new Set(grams)].map(async (gram) => {
      const bucket = (Array.from(gram).reduce((sum, ch) => sum + ch.codePointAt(0), 0) % 16).toString(16);
      if (!this.meta.routes[kind].includes(bucket)) return 0;
      const table = await this.get('routes/' + kind + '-' + bucket);
      return Object.hasOwn(table, gram) ? table[gram] : 0;
    }));
    return masks.reduce((mask, value) => mask & value, all);
  }

  async search(state, publish, canceled) {
    const query = normalize(state.q);
    if (query && !state.details) {
      const bucket = Array.from(query).reduce((number, char) => (number * 31 + char.codePointAt(0)) % 256, 0)
        .toString(16).padStart(2, '0');
      const table = await this.get('exact/' + bucket);
      if (canceled()) return;
      const rows = Object.hasOwn(table, query) ? table[query] : [];
      const exact = rows.map((row) => ({ row, points: matches(row, state, query, false) })).filter(({ points }) => points);
      if (exact.length) {
        publish(exact, true);
        return;
      }
    }
    this.meta ??= await this.get('meta');
    const shards = this.meta.shards;
    const all = (1 << shards.length) - 1;
    const categories = state.categories.size
      ? [...state.categories].reduce((mask, category) => mask | (this.meta.categories[category] || 0), 0)
      : all;
    const [byName, ...filters] = await Promise.all([
      this.route('name', query, all),
      ...[state.birth, state.edu, state.org].filter(Boolean).map((term) => this.route('detail', normalize(term), all))
    ]);
    const allowed = filters.reduce((mask, value) => mask & value, categories);
    const read = async (mask, includeDetails) => {
      const selected = shards.filter((_, i) => mask & (1 << i));
      const loaded = await Promise.all(selected.map(({key}) => this.get(key)));
      const rows = [];
      for (const shard of loaded) {
        for (const row of shard) {
          const points = matches(row, state, query, includeDetails);
          if (points) rows.push({row, points});
        }
      }
      return rows;
    };
    if (canceled()) return;
    const named = await read(allowed & byName, false);
    if (canceled()) return;
    if (!query || (named.length && !state.details)) {
      publish(named, Boolean(query && named.length));
      return;
    }
    if (named.length) publish(named, false, true);
    const byDetail = await this.route('detail', query, all);
    if (canceled()) return;
    const rows = await read(allowed & (byName | byDetail), true);
    if (!canceled()) publish(rows, false);
  }
}
