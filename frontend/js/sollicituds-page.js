import { connectionIdentity } from './targetes-connexio.js';

const views = new Map([
  ['connexions', { source: 'perfil-connexions', empty: 'Encara no tens cap connexió.' }],
  ['rebudes', { source: 'perfil-rebudes', field: 'received', empty: 'No tens sol·licituds rebudes pendents.' }],
  ['enviades', { source: 'perfil-enviades', field: 'sent', empty: 'No tens sol·licituds enviades pendents.' }],
]);

export function mountConnections(personPath) {
  const tabs = document.getElementById('connection-views');
  const list = document.getElementById('profile-items');
  const status = document.getElementById('list-status');
  const errorBox = document.getElementById('list-error');
  const retry = document.getElementById('connection-retry');
  const requestsPath = `${personPath}/connection-requests`;
  const connectionsPath = `${personPath}/connections`;
  const pending = new Set();
  const params = new URLSearchParams(location.search);
  let view = views.has(params.get('vista')) ? params.get('vista') : 'connexions';
  let latestRequest = 0;

  document.title = 'Connexions · AFINIT';
  document.getElementById('list-title').textContent = 'Connexions';
  tabs.hidden = false;
  list.classList.add('profile-connection-items');

  function card(person, name) {
    const disabled = pending.has(person.id) ? ' disabled' : '';
    let actions = '';
    if (person.id && name === 'connexions') {
      actions = `<button class="btn btn-small btn-secondary" type="button" data-request-action="disconnect"${disabled}>Desconnectar</button>`;
    } else if (person.id && name === 'rebudes') {
      actions = `<button class="btn btn-small btn-primary" type="button" data-request-action="accept"${disabled}>Acceptar</button>
        <button class="btn btn-small btn-secondary" type="button" data-request-action="reject"${disabled}>Rebutjar</button>`;
    } else if (name === 'enviades') {
      actions = '<span class="chip">Pendent</span>';
    }
    return `<li><div class="event-card connection-card" data-request-id="${esc(person.id)}">
      ${connectionIdentity(person, views.get(name).source)}
      ${actions ? `<div class="connection-buttons">${actions}</div>` : ''}
    </div></li>`;
  }

  async function loadView() {
    const request = ++latestRequest;
    const name = view;
    const config = views.get(name);
    for (const button of tabs.querySelectorAll('button[data-view]')) {
      button.setAttribute('aria-pressed', String(button.dataset.view === name));
    }
    list.classList.add('hidden');
    errorBox.classList.add('hidden');
    retry.hidden = true;
    status.textContent = 'Carregant…';
    status.classList.remove('hidden');
    try {
      const result = await api(config.field ? requestsPath : connectionsPath);
      if (request !== latestRequest) return;
      const people = config.field ? result[config.field] : result;
      if (!people.length) {
        status.textContent = config.empty;
        return;
      }
      list.innerHTML = people.map(person => card(person, name)).join('');
      list.classList.remove('hidden');
      status.classList.add('hidden');
    } catch (error) {
      if (request !== latestRequest) return;
      status.classList.add('hidden');
      errorBox.textContent = error.message;
      errorBox.classList.remove('hidden');
      retry.hidden = false;
    }
  }

  tabs.addEventListener('click', event => {
    const button = event.target.closest('button[data-view]');
    if (!button || view === button.dataset.view) return;
    view = button.dataset.view;
    if (view === 'connexions') params.delete('vista');
    else params.set('vista', view);
    history.replaceState(null, '', `${location.pathname}?${params}`);
    loadView();
  });
  retry.addEventListener('click', loadView);

  list.addEventListener('click', async event => {
    const button = event.target.closest('button[data-request-action]');
    if (!button || button.disabled) return;
    const row = button.closest('[data-request-id]');
    const id = row.dataset.requestId;
    if (!id || pending.has(id)) return;
    const action = button.dataset.requestAction;
    const path = `${action === 'disconnect' ? connectionsPath : requestsPath}/${encodeURIComponent(id)}`;
    const controls = row.querySelectorAll('button');
    pending.add(id);
    for (const control of controls) control.disabled = true;
    try {
      const accept = action === 'accept';
      await api(accept ? `${path}/accept` : path, { method: accept ? 'POST' : 'DELETE' });
      toast(accept ? 'Sol·licitud acceptada.' : action === 'reject' ? 'Sol·licitud rebutjada.' : 'Connexió eliminada.');
      if (document.activeElement === button) tabs.querySelector('[aria-pressed="true"]')?.focus();
      loadView();
    } catch (error) {
      toast(error.message);
    } finally {
      pending.delete(id);
      for (const control of controls) control.disabled = false;
    }
  });

  window.addEventListener('pageshow', event => { if (event.persisted) loadView(); });
  loadView();
}
