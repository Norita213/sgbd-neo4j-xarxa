requireUser();

const query = new URLSearchParams(location.search);
const source = query.get('from');
const back = document.getElementById('back');
const backLinks = new Map([
  ['afins', 'afins.html'],
  ['cerca', 'cerca.html'],
  ['comunitat', 'comunitats.html'],
  ['quedada', 'quedades.html'],
  ['sollicituds', 'sollicituds.html'],
  ['perfil', 'perfil.html'],
]);
back.href = backLinks.get(source) || 'afins.html';
if (source === 'cerca' && document.referrer.startsWith(new URL('cerca.html?', location.href).href)) {
  back.href = document.referrer;
}
if (source === 'comunitat' && query.get('community')) {
  back.href = `detall-comunitats.html?${new URLSearchParams({ id: query.get('community'), tab: 'members' })}`;
  back.setAttribute('aria-label', 'Torna als participants de la comunitat');
}
if (source === 'quedada' && query.get('event')) {
  back.href = `quedada.html?${new URLSearchParams({ id: query.get('event'), assistents: '1' })}`;
  back.setAttribute('aria-label', 'Torna a la quedada');
}
back.innerHTML = icon('back');
const navSections = new Map([
  ['perfil', 'perfil'], ['cerca', 'cerca'], ['comunitat', 'comunitats'], ['quedada', 'quedades'],
]);
renderNav(navSections.get(source) || 'afins');

async function loadPublicProfile() {
  const status = document.getElementById('status');
  const errorBox = document.getElementById('error');
  try {
    const id = query.get('id');
    if (!id) throw new Error('No s’ha indicat quin perfil vols veure.');
    const person = await api(`/persons/${encodeURIComponent(id)}/public-profile`);
    const name = [person.name, person.surname].filter(Boolean).join(' ');
    const avatar = document.getElementById('avatar');
    avatar.textContent = initials(name);
    avatar.classList.add(avatarClass(name));
    document.getElementById('public-name').textContent = name;
    document.getElementById('username').textContent = person.username ? `@${person.username}` : '';
    document.getElementById('meta').textContent = [
      person.age == null ? '' : `${person.age} anys`, person.zone,
    ].filter(Boolean).join(' · ');
    document.getElementById('activities').innerHTML = person.activities.length
      ? person.activities.map(activity => `<span class="chip">${esc(activity)}</span>`).join('')
      : '<span class="muted">Encara no ha triat cap activitat.</span>';
    document.getElementById('public-profile').classList.remove('hidden');
    document.title = `${name} · AFINIT`;
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.classList.remove('hidden');
  } finally {
    status.classList.add('hidden');
  }
}

loadPublicProfile();
