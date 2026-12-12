import { publicProfileHref } from './targetes-connexio.js';
import { groupWeeklySlots, weeklyScheduleList } from './horari.js';

const user = requireUser();
renderNav('afins');

const filters = document.getElementById('activity-filters');
const list = document.getElementById('recommendations');
const retry = document.getElementById('retry');
const personPath = `/persons/${encodeURIComponent(user.id)}`;
const connectionStates = new Map();
let selectedActivity = '';
let latestRequest = 0;

function slotsBlock(groups) {
  if (!groups.length) return '';
  return `
    <div class="slot-list">
      <span class="slot-label">${icon('clock', 14)}Hores lliures en comú</span>
      ${weeklyScheduleList(groups)}
    </div>`;
}

function personCard(person) {
  const name = person.age == null ? person.name : `${person.name}, ${person.age}`;
  const heading = person.id
    ? `<a class="person-profile-link" href="${esc(publicProfileHref(person.id, 'afins'))}">${esc(name)}</a>`
    : esc(name);
  const activities = person.activities.map(activity => `<span class="chip">${esc(activity)}</span>`).join('');
  const sharedSlots = groupWeeklySlots(person.shared_slots);
  return `
    <article class="event-card person-card">
      <span class="avatar ${avatarClass(person.name)}" aria-hidden="true">${esc(initials(person.name))}</span>
      <div class="event-body">
        <h2 class="event-title" style="margin: 0; overflow-wrap: anywhere">${heading}</h2>
        <div class="event-meta">${esc(person.zone)}${person.nearby_zone ? ' · Zona propera' : ''}</div>
        <div class="event-tags person-interests">
          ${activities}
        </div>
        ${slotsBlock(sharedSlots)}
        ${person.id ? `
          <div class="event-tags" data-connection-id="${esc(person.id)}" data-name="${esc(person.name)}">
            ${connectionAction(person.id, person.name, person.connection_request)}
          </div>` : ''}
      </div>
    </article>`;
}

function connectionAction(id, name, initialStatus = null) {
  const state = connectionStates.get(id);
  const status = state ? state.status : initialStatus;
  if (status === 'sent') return '<span class="chip">Sol·licitud enviada</span>';
  if (status === 'received') {
    return '<a class="btn btn-small btn-secondary" href="perfil-llista.html?tipus=connexions&amp;vista=rebudes">Sol·licitud rebuda</a>';
  }
  const pending = state?.pending;
  return `<button class="btn btn-small btn-secondary" type="button" data-connection-action
    aria-label="Connectar ${esc(name)}"${pending ? ' disabled' : ''}>
    ${pending ? 'Connectant…' : 'Connectar'}
  </button>`;
}

function updateConnectionActions(id) {
  for (const action of list.querySelectorAll('[data-connection-id]')) {
    if (action.dataset.connectionId === id) {
      action.innerHTML = connectionAction(id, action.dataset.name);
    }
  }
}

function updateFilterSelection() {
  for (const button of filters.querySelectorAll('button')) {
    const active = button.dataset.activity === selectedActivity;
    button.classList.toggle('btn-primary', active);
    button.classList.toggle('btn-secondary', !active);
    button.setAttribute('aria-pressed', String(active));
  }
}

function renderFilters(people) {
  const activities = [...new Set(people.flatMap(person => person.activities))];
  activities.sort((first, second) => first.localeCompare(second, 'ca'));
  const buttons = ['', ...activities].map(activity => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-small';
    button.dataset.activity = activity;
    button.textContent = activity || 'Totes';
    return button;
  });
  filters.replaceChildren(...buttons);
  filters.hidden = !activities.length;
  updateFilterSelection();
}

async function loadRecommendations() {
  const request = ++latestRequest;
  const statesAtRequest = new Map(connectionStates);
  const query = new URLSearchParams({ include_connected: 'false' });
  if (selectedActivity) query.set('activity', selectedActivity);
  retry.hidden = true;
  list.innerHTML = '<div class="empty">Carregant…</div>';
  try {
    const people = (await api(`${personPath}/recommendations?${query}`)).filter(person => !person.connected);
    if (request !== latestRequest) return;
    // Keep changes that are pending or completed while this list was loading.
    for (const [id, state] of statesAtRequest) {
      if (!state.pending && connectionStates.get(id) === state) connectionStates.delete(id);
    }
    if (!selectedActivity) renderFilters(people);
    list.innerHTML = people.length
      ? people.map(personCard).join('')
      : '<div class="empty">Ara mateix no hi ha persones afins amb aquests criteris.</div>';
  } catch (err) {
    if (request !== latestRequest) return;
    list.innerHTML = `<div class="error">${esc(err.message)}</div>`;
    retry.hidden = false;
  }
}

filters.addEventListener('click', event => {
  const button = event.target.closest('button[data-activity]');
  if (!button || button.dataset.activity === selectedActivity) return;
  selectedActivity = button.dataset.activity;
  updateFilterSelection();
  loadRecommendations();
});
list.addEventListener('click', async event => {
  const button = event.target.closest('button[data-connection-action]');
  if (!button) return;
  const { connectionId: id } = button.closest('[data-connection-id]').dataset;
  if (connectionStates.get(id)?.pending) return;

  connectionStates.set(id, { status: null, pending: true });
  updateConnectionActions(id);
  try {
    const { status } = await api(`${personPath}/connections/${encodeURIComponent(id)}`, { method: 'POST' });
    connectionStates.set(id, { status });
    if (status === 'connected') {
      loadRecommendations();
      return;
    }
  } catch (err) {
    connectionStates.delete(id);
    toast(err.message);
  }
  updateConnectionActions(id);
});
retry.addEventListener('click', loadRecommendations);
window.addEventListener('pageshow', event => {
  if (event.persisted) loadRecommendations();
});
loadRecommendations();
