// Aplica el tema (fosc o clar) abans de pintar la pàgina, per evitar un parpelleig.
// Va al <head> de totes les pàgines. Per defecte: clar.
(function () {
  var theme = 'light';
  try { if (localStorage.getItem('afinit.theme') === 'dark') theme = 'dark'; } catch (e) { /* sense emmagatzematge */ }
  document.documentElement.setAttribute('data-theme', theme);
})();
