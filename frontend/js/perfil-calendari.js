export function mountProfileCalendar(personPath) {
  const section = document.getElementById('calendari');
  const get = id => section.querySelector('#' + id);
  const grid = get('calendar-grid');
  const agendaTitle = get('calendar-agenda-title');
  const agenda = get('calendar-agenda');
  const upcomingControl = get('calendar-upcoming');
  const errorBox = get('calendar-error');
  const now = new Date();
  const today = toIso(now);
  const requestedDay = new URLSearchParams(location.search).get('dia');
  let selected = requestedDay && /^\d{4}-\d{2}-\d{2}$/.test(requestedDay)
    && toIso(parseDate(requestedDay)) === requestedDay ? requestedDay : null;
  let month = selected ? parseDate(selected) : now;
  const byDay = new Map();
  let upcoming = [];
  let loading = true;
  let failed = false;

  function toIso(date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
  }

  get('calendar-icon').innerHTML = icon('calendar');
  get('calendar-prev').innerHTML = icon('back', 20);
  get('calendar-next').innerHTML = icon('back', 20);
  get('calendar-weekdays').innerHTML = [...DOW_SHORT.slice(1), DOW_SHORT[0]]
    .map(day => `<span class="cal-head">${day}</span>`).join('');

  function renderMonth() {
    const year = month.getFullYear();
    const index = month.getMonth();
    const name = MONTH_LONG[index];
    get('calendar-month').textContent = `${name[0].toUpperCase()}${name.slice(1)} ${year}`;
    const offset = (new Date(year, index, 1).getDay() + 6) % 7;
    const days = new Date(year, index + 1, 0).getDate();
    const cells = Array(offset).fill('<span aria-hidden="true"></span>');
    for (let day = 1; day <= days; day++) {
      const iso = toIso(new Date(year, index, day));
      const count = byDay.get(iso)?.length || 0;
      const label = longDate(iso) + (count ? `, ${count} ${count === 1 ? 'quedada' : 'quedades'}` : '');
      cells.push(`<button type="button" class="cal-day${count ? ' has-events' : ''}${iso < today ? ' past' : ''}"
        data-date="${iso}" aria-pressed="${iso === (selected || today)}" aria-label="${esc(label)}"${iso === today ? ' aria-current="date"' : ''}>
        <span>${day}</span><span class="cal-dot" aria-hidden="true"></span>
      </button>`);
    }
    grid.innerHTML = cells.join('');
  }

  function agendaCard(event) {
    const date = dateParts(event.date);
    const meta = [event.start_time, event.place || event.zone].filter(Boolean).join(' · ');
    const href = event.id && `quedada.html?${new URLSearchParams({
      id: event.id, from: 'calendari', ...(selected ? { dia: selected } : {}),
    })}`;
    const tag = href ? 'a' : 'div';
    return `<li><${tag} class="profile-calendar-event"${href ? ` href="${esc(href)}"` : ''}>
      <span class="profile-calendar-date"><strong>${date.num}</strong><span>${date.mon.replace('.', '')}</span></span>
      <span class="profile-calendar-copy"><strong>${esc(event.title)}</strong><span>${esc(meta)}</span></span>
    </${tag}></li>`;
  }

  function renderAgenda() {
    agendaTitle.textContent = selected ? longDate(selected) : 'Pròximes quedades';
    upcomingControl.hidden = !selected;
    const events = selected ? byDay.get(selected) || [] : upcoming;
    if (failed) agenda.textContent = '';
    else if (loading) agenda.textContent = 'Carregant les quedades…';
    else if (events.length) agenda.innerHTML = `<ul class="profile-agenda-items" role="list">${events.map(agendaCard).join('')}</ul>`;
    else agenda.innerHTML = `<p class="muted calendar-empty">${selected
      ? 'No t’has apuntat a cap quedada per a aquest dia.'
      : 'No tens cap quedada prevista.'}</p>`;
  }

  function isUpcoming(event) {
    if (event.date !== today) return event.date > today;
    const [hour, minute] = (event.end_time || event.start_time || '').split(':').map(Number);
    return !Number.isFinite(minute) || hour * 60 + minute > now.getHours() * 60 + now.getMinutes();
  }

  async function loadCalendar() {
    loading = true;
    failed = false;
    errorBox.classList.add('hidden');
    renderAgenda();
    try {
      const items = await api(`${personPath}/events/attending`);
      const dated = items.filter(event => /^\d{4}-\d{2}-\d{2}$/.test(event.date))
        .sort((a, b) => a.date.localeCompare(b.date) || (a.start_time || '').localeCompare(b.start_time || ''));
      byDay.clear();
      for (const event of dated) {
        if (!byDay.has(event.date)) byDay.set(event.date, []);
        byDay.get(event.date).push(event);
      }
      upcoming = dated.filter(isUpcoming);
    } catch (error) {
      failed = true;
      errorBox.textContent = error.message;
      errorBox.classList.remove('hidden');
    } finally {
      loading = false;
      renderMonth();
      renderAgenda();
    }
  }

  function moveMonth(delta) {
    month = new Date(month.getFullYear(), month.getMonth() + delta, 1);
    selected = null;
    renderMonth();
    renderAgenda();
  }

  grid.addEventListener('click', event => {
    const day = event.target.closest('button[data-date]');
    if (!day) return;
    selected = day.dataset.date;
    for (const cell of grid.querySelectorAll('button[data-date]')) {
      cell.setAttribute('aria-pressed', String(cell === day));
    }
    renderAgenda();
  });
  get('calendar-prev').addEventListener('click', () => moveMonth(-1));
  get('calendar-next').addEventListener('click', () => moveMonth(1));
  upcomingControl.addEventListener('click', () => {
    selected = null;
    renderMonth();
    renderAgenda();
    get('calendar-next').focus();
  });
  window.addEventListener('pageshow', event => { if (event.persisted) loadCalendar(); });
  renderMonth();
  loadCalendar();
}
