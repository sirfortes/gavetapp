// Roda por trás da página. Faz duas coisas: abre a Gaveta sem internet
// e recebe o que vem do botão Compartilhar do Android.
const VERSAO = 'alpha 0.11'; // mudar junto com a do index.html
const CACHE = 'gaveta-' + VERSAO;
const RECEBIDO = 'gaveta-compartilhado';
const ARQUIVOS = ['./', 'editor/editor.js?v=' + VERSAO.split(' ')[1], 'manifest.webmanifest', 'icones/icone-192.png', 'icones/icone-512.png',
  'fonte/hanken-grotesk-latin-wght-normal.woff2', 'fonte/hanken-grotesk-latin-ext-wght-normal.woff2'];

self.addEventListener('install', e => e.waitUntil(
  caches.open(CACHE).then(c => c.addAll(ARQUIVOS.map(u => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting())));

// Ao atualizar, apaga só as versões antigas do app. As notas ficam no banco, que não é mexido aqui.
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('gaveta-') && k !== CACHE && k !== RECEBIDO).map(k => caches.delete(k)))).then(() => self.clients.claim())));

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (url.origin !== location.origin) return;
  if (e.request.method === 'POST' && url.pathname.endsWith('/compartilhar')) return e.respondWith(receber(e.request));
  if (e.request.method !== 'GET') return;
  if (e.request.mode === 'navigate') {
    if (url.pathname !== new URL('./', self.registration.scope).pathname) return;
    return e.respondWith(pagina());
  }
  e.respondWith(caches.open(CACHE).then(c => c.match(e.request)).then(r => r || fetch(e.request)));
});

// Página: busca a mais nova; sem internet, ou se demorar mais de 3 segundos, usa a guardada.
async function pagina() {
  const c = await caches.open(CACHE), guardada = await c.match('./');
  const rede = fetch('./', { cache: 'no-cache' }).then(r => { if (!r.ok) throw r; c.put('./', r.clone()); return r; });
  if (!guardada) return rede;
  return Promise.race([rede.catch(() => guardada), new Promise(ok => setTimeout(ok, 3000, guardada))]);
}

// Compartilhar: deixa o conteúdo separado e abre a página, que pergunta onde guardar.
async function receber(pedido) {
  try {
    const f = await pedido.formData(), arqs = f.getAll('arquivos').filter(a => a instanceof File && a.size);
    await caches.delete(RECEBIDO);
    const c = await caches.open(RECEBIDO), lista = [];
    for (const [n, a] of arqs.entries()) { await c.put('arquivo-' + n, new Response(a)); lista.push({ name: a.name, type: a.type, quando: a.lastModified }); }
    await c.put('dados', new Response(JSON.stringify({ titulo: f.get('titulo') || '', texto: f.get('texto') || '', link: f.get('link') || '', arquivos: lista })));
    return Response.redirect('./?compartilhado', 303);
  } catch { return Response.redirect('./?compartilhado=erro', 303); }
}
