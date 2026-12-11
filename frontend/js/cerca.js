import { publicProfileHref } from './targetes-connexio.js';

requireUser();
renderNav('cerca');
document.getElementById('search-icon').innerHTML = icon('search', 20);

const form = document.getElementById('search-form');
const input = document.getElementById('search-input');
const filters = document.getElementById('search-filters');
const buttons = [...filters.querySelectorAll('button[data-kind]')];
const status = document.getElementById('search-status');
const results = document.getElementById('search-results');
const retry = document.getElementById('search-retry');
const more = document.getElementById('search-more');
const params = new URLSearchParams(location.search);
let kind = buttons.find(button => button.dataset.kind === params.get('kind'))?.dataset.kind || 'people';
let timer;
let request;
let shown = 0;
input.value = (params.get('q') || '').slice(0, 96);

function paintFilters() {
  for (const button of buttons) {
    const active = button.dataset.kind === kind;
    button.setAttribute('aria-pressed', String(active));
    button.classList.toggle('btn-primary', active);
    button.classList.toggle('btn-secondary', !active);
  }
}

function resultCard(result, type) {
  const id = encodeURIComponent(result.id);
  const page = type === 'people' ? publicProfileHref(result.id, 'cerca')
    : type === 'communities' ? `detall-comunitats.html?id=${id}` : `quedada.html?id=${id}`;
  const name = [result.name, result.surname].filter(Boolean).join(' ');
  const date = result.date && /^\d{4}-\d{2}-\d{2}$/.test(result.date) ? shortDate(result.date) : '';
  const meta = [
    result.username ? '@' + result.username : '', date, result.start_time,
    result.place, result.place !== result.zone ? result.zone : null,
  ].filter(Boolean).map(esc).join(' · ');
  const marker = type === 'people' ? esc(initials(name)) : icon(type === 'communities' ? 'share' : 'flag', 19);
  const locationTag = { municipality: 'Mateix municipi', nearby: 'Zona veïna' }[result.proximity];
  return `<a class="event-card search-result" href="${esc(page)}">
    <span class="avatar ${avatarClass(name)}" aria-hidden="true">${marker}</span>
    <div class="event-body">
      <strong class="event-title">${esc(name)}</strong>
      ${meta ? `<span class="event-meta">${meta}</span>` : ''}
      <div class="event-tags">
        ${result.activities.map(activity => `<span class="chip">${esc(activity)}</span>`).join('')}
        ${locationTag ? `<span class="search-proximity">${locationTag}</span>` : ''}
        ${result.past ? '<span>Ja passada</span>' : ''}
      </div>
    </div>
  </a>`;
}

async function showResults(query, type, controller, offset = 0) {
  more.disabled = true;
  try {
    const search = new URLSearchParams({ q: query, kind: type, offset });
    const data = await api(`/search?${search}`, { signal: controller.signal });
    if (controller.signal.aborted) return;
    if (!data.total) {
      status.textContent = 'Cap resultat. Prova un altre nom, activitat o lloc.';
      return;
    }
    const label = data.location && data.location.name !== data.location.municipality
      ? `${data.location.name}, ${data.location.municipality}` : data.location?.name;
    shown = offset + data.results.length;
    const countText = data.total === 1 ? '1 resultat'
      : shown < data.total ? `${shown} de ${data.total} resultats` : `${shown} resultats`;
    status.textContent = label ? `${countText} · ${label} i voltants` : countText;
    const cards = data.results.map(result => resultCard(result, type)).join('');
    if (offset) results.insertAdjacentHTML('beforeend', cards);
    else results.innerHTML = cards;
    more.classList.toggle('hidden', shown >= data.total || !data.results.length);
  } catch (error) {
    if (controller.signal.aborted) return;
    status.textContent = error.message;
    if (!offset) retry.classList.remove('hidden');
  } finally {
    if (!controller.signal.aborted) more.disabled = false;
  }
}

function scheduleSearch(delay = 0) {
  clearTimeout(timer);
  request?.abort();
  retry.classList.add('hidden');
  more.classList.add('hidden');
  shown = 0;
  results.replaceChildren();
  const q = input.value.trim();
  const current = new URLSearchParams();
  if (q) current.set('q', q);
  if (kind !== 'people') current.set('kind', kind);
  history.replaceState(null, '', location.pathname + (current.size ? '?' + current : ''));
  if (q.length < 2) {
    status.textContent = 'Escriu almenys dos caràcters per cercar.';
    return;
  }
  status.textContent = 'Cercant…';
  const controller = new AbortController();
  request = controller;
  timer = setTimeout(() => showResults(q, kind, controller), delay);
}

input.addEventListener('input', () => scheduleSearch(240));
form.addEventListener('submit', event => { event.preventDefault(); scheduleSearch(); });
filters.addEventListener('click', event => {
  const button = event.target.closest('button[data-kind]');
  if (!button || kind === button.dataset.kind) return;
  kind = button.dataset.kind;
  paintFilters();
  scheduleSearch();
});
retry.addEventListener('click', () => scheduleSearch());
more.addEventListener('click', () => {
  if (shown && !more.disabled) showResults(input.value.trim(), kind, request, shown);
});
paintFilters();
scheduleSearch();
