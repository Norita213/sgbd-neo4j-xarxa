export function publicProfileHref(id, from, context = {}) {
  return `perfil-public.html?${new URLSearchParams({ id, from, ...context })}`;
}

export function connectionIdentity(person, from) {
  const href = person.id && from ? publicProfileHref(person.id, from) : '';
  const tag = href ? 'a' : 'div';
  return `<${tag} class="connection-identity${href ? ' person-profile-link' : ''}"${href ? ` href="${esc(href)}"` : ''}>
    <span class="avatar ${avatarClass(person.name)}" aria-hidden="true">${esc(initials(person.name))}</span>
    <div class="event-body">
      <strong class="event-title">${esc(person.name)}</strong>
      ${person.zone ? `<span class="event-meta">${esc(person.zone)}</span>` : ''}
    </div>
  </${tag}>`;
}
