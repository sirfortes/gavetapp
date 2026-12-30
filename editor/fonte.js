// Editor das Notas. Este arquivo é a fonte; o navegador usa o editor.js, gerado a partir dele (veja o README).
import { Editor, Extension, InputRule, Node, getSchema } from '@tiptap/core';
import StarterKit from '@tiptap/starter-kit';
import { TaskList, TaskItem } from '@tiptap/extension-list';
import { Placeholder } from '@tiptap/extensions';
import { NodeSelection } from '@tiptap/pm/state';
import { closeHistory } from '@tiptap/pm/history';

/* ---------- Texto simples <-> documento ----------
   O documento (JSON) guarda a formatação. O texto simples serve para busca, prévia, cópia e para quem muda de gaveta. */
function linhaParaNos(t) {
  const nos = [], re = /\*\*(\S(?:[^*\n]*\S)?)\*\*|(https?:\/\/[^\s<>"]+)/g; let p = 0, m;
  const texto = (s, marks) => s && nos.push(marks ? { type: 'text', text: s, marks } : { type: 'text', text: s });
  while ((m = re.exec(t))) { texto(t.slice(p, m.index)); m[1] ? texto(m[1], [{ type: 'bold' }]) : texto(m[2], [{ type: 'link', attrs: { href: m[2] } }]); p = m.index + m[0].length; }
  texto(t.slice(p)); return nos;
}
export function deTexto(t) {
  const blocos = [], par = s => { const c = linhaParaNos(s); return c.length ? { type: 'paragraph', content: c } : { type: 'paragraph' }; };
  const naLista = (tipo, item, attrs) => { const u = blocos[blocos.length - 1]; u && u.type === tipo ? u.content.push(item) : blocos.push({ type: tipo, ...(attrs ? { attrs } : {}), content: [item] }); };
  for (const l of String(t || '').split('\n')) {
    let m;
    if ((m = l.match(/^\s*[-*] \[( |x|X)\] (.*)$/))) naLista('taskList', { type: 'taskItem', attrs: { checked: m[1] !== ' ' }, content: [par(m[2])] });
    else if ((m = l.match(/^\s*[-*•] (.+)$/))) naLista('bulletList', { type: 'listItem', content: [par(m[1])] });
    else if ((m = l.match(/^\s*(\d{1,4})\. (.+)$/))) naLista('orderedList', { type: 'listItem', content: [par(m[2])] }, { start: +m[1] });
    else if ((m = l.match(/^(#{1,2}) (.+)$/))) blocos.push({ type: 'heading', attrs: { level: m[1].length }, content: linhaParaNos(m[2]) });
    else blocos.push(par(l));
  }
  return { type: 'doc', content: blocos.length ? blocos : [{ type: 'paragraph' }] };
}
export function paraTexto(doc) {
  const linhas = [];
  const dentro = n => (n.content || []).map(c => c.type === 'hardBreak' ? '\n' : c.text || '').join('');
  const bloco = (n, nivel = 0, marca = '') => {
    const rec = '  '.repeat(nivel);
    if (n.type === 'foto' || n.type === 'horizontalRule') return;
    if (n.type === 'heading') return linhas.push('#'.repeat(n.attrs?.level || 1) + ' ' + dentro(n));
    if (['bulletList', 'orderedList', 'taskList'].includes(n.type)) return (n.content || []).forEach((it, k) => {
      const m = n.type === 'taskList' ? (it.attrs?.checked ? '- [x] ' : '- [ ] ') : n.type === 'orderedList' ? (n.attrs?.start || 1) + k + '. ' : '- ';
      (it.content || []).forEach((c, j) => bloco(c, j && c.type === 'paragraph' ? nivel + 1 : c.type === 'paragraph' ? nivel : nivel + 1, j ? '' : m));
    });
    if (n.type === 'blockquote') return (n.content || []).forEach(c => bloco(c, nivel));
    linhas.push(rec + marca + dentro(n));
  };
  (doc?.content || []).forEach(n => bloco(n));
  return linhas.join('\n').replace(/\s+$/, '');
}
export function fotosDe(doc) { const l = []; const anda = n => { if (n?.type === 'foto' && n.attrs?.id) l.push(n.attrs.id); (n?.content || []).forEach(anda); }; anda(doc); return l; }

/* ---------- Foto no meio do texto ---------- */
const TAM = [['P', 33, 'Foto pequena'], ['M', 60, 'Foto média'], ['G', 100, 'Largura toda']];
const D = { esq: 'M4 6h16M4 12h9M4 18h13', centro: 'M4 6h16M8 12h8M6 18h12', dir: 'M4 6h16M11 12h9M7 18h13', sobe: 'M12 19V5M6 11l6-6 6 6', desce: 'M12 5v14M6 13l6 6 6-6', abre: 'M4 9V4h5M20 15v5h-5M4 4l6 6M20 20l-6-6', tira: 'M5 7h14M10 11v6M14 11v6M7 7l1 13h8l1-13M9 7V4h6v3' };
const ico = d => `<svg width="19" height="19" viewBox="0 0 24 24" aria-hidden="true"><path d="${D[d]}"/></svg>`;
const limita = w => Math.max(15, Math.min(100, Math.round(Number(w) || 60)));
const Foto = Node.create({
  name: 'foto', group: 'block', atom: true, draggable: true, selectable: true,
  addOptions: () => ({ carrega: async () => '', abre: () => {} }),
  addAttributes: () => ({ id: { default: '' }, w: { default: 60 }, a: { default: 'esq' } }),
  parseHTML: () => [{ tag: 'figure[data-foto]', getAttrs: e => /^[\w-]{1,60}$/.test(e.dataset.foto) ? { id: e.dataset.foto, w: limita(e.dataset.w), a: ['esq', 'centro', 'dir'].includes(e.dataset.lado) ? e.dataset.lado : 'esq' } : false }],
  renderHTML: ({ node }) => ['figure', { 'data-foto': node.attrs.id, 'data-w': node.attrs.w, 'data-lado': node.attrs.a }],
  addNodeView() {
    return ({ node, editor, getPos }) => {
      const op = this.options, dom = document.createElement('figure'); dom.className = 'foto';
      dom.innerHTML = `<span class="fQuadro"><img alt="Foto da nota" draggable="false"><i class="puxa" aria-hidden="true"></i></span><div class="fBar" role="toolbar" aria-label="Foto">${TAM.map(([l, w, n]) => `<button type="button" data-w="${w}" aria-label="${n}">${l}</button>`).join('')}<button type="button" data-al="esq" aria-label="À esquerda">${ico('esq')}</button><button type="button" data-al="centro" aria-label="No centro">${ico('centro')}</button><button type="button" data-al="dir" aria-label="À direita">${ico('dir')}</button><button type="button" data-f="sobe" aria-label="Mover para cima">${ico('sobe')}</button><button type="button" data-f="desce" aria-label="Mover para baixo">${ico('desce')}</button><button type="button" data-f="abre" aria-label="Ver grande">${ico('abre')}</button><button type="button" data-f="tira" aria-label="Tirar foto">${ico('tira')}</button></div>`;
      const quadro = dom.firstChild, img = quadro.firstChild, puxa = quadro.lastChild, bar = dom.lastChild; let id = null, vivo = true;
      const pinta = n => {
        quadro.style.width = limita(n.attrs.w) + '%'; dom.dataset.lado = n.attrs.a;
        bar.querySelectorAll('button').forEach(b => { if (b.dataset.w) b.setAttribute('aria-pressed', +b.dataset.w === n.attrs.w); if (b.dataset.al) b.setAttribute('aria-pressed', b.dataset.al === n.attrs.a); });
        if (n.attrs.id !== id) { id = n.attrs.id; const este = id; op.carrega(id).then(u => { if (!vivo || este !== id) return; if (u) img.src = u; dom.classList.toggle('falta', !u); }); }
      };
      const muda = at => { const p = getPos(); if (typeof p !== 'number') return; const { state, view } = editor, tr = state.tr.setNodeMarkup(p, undefined, { ...node.attrs, ...at }); view.dispatch(tr.setSelection(NodeSelection.create(tr.doc, p))); };
      const move = d => {
        const p = getPos(), { state, view } = editor, $p = state.doc.resolve(p), k = $p.index(), pai = $p.parent, viz = pai.maybeChild(k + d); if (!viz) return;
        const alvo = d < 0 ? p - viz.nodeSize : p + viz.nodeSize, tr = closeHistory(state.tr).delete(p, p + node.nodeSize).insert(alvo, node); view.dispatch(tr.setSelection(NodeSelection.create(tr.doc, alvo)).scrollIntoView());
      };
      bar.addEventListener('mousedown', e => e.preventDefault());
      bar.addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; e.preventDefault(); if (b.dataset.w) muda({ w: +b.dataset.w }); else if (b.dataset.al) muda({ a: b.dataset.al }); else if (b.dataset.f === 'sobe') move(-1); else if (b.dataset.f === 'desce') move(1); else if (b.dataset.f === 'abre') op.abre(node.attrs.id); else { const p = getPos(); editor.view.dispatch(closeHistory(editor.state.tr).delete(p, p + node.nodeSize)); } });
      puxa.addEventListener('pointerdown', e => {
        e.preventDefault(); e.stopPropagation(); puxa.setPointerCapture(e.pointerId); const x0 = e.clientX, l0 = quadro.offsetWidth, tot = dom.clientWidth, lado = node.attrs.a === 'dir' ? -1 : node.attrs.a === 'centro' ? 2 : 1; let w = node.attrs.w;
        const anda = m => { w = limita((l0 + (m.clientX - x0) * lado) / tot * 100); quadro.style.width = w + '%'; };
        const fim = () => { puxa.removeEventListener('pointermove', anda); puxa.removeEventListener('pointerup', fim); puxa.removeEventListener('pointercancel', fim); if (w !== node.attrs.w) muda({ w }); };
        puxa.addEventListener('pointermove', anda); puxa.addEventListener('pointerup', fim); puxa.addEventListener('pointercancel', fim);
      });
      pinta(node);
      // a barra some enquanto a foto é levada, para não ficar na frente do lugar onde ela vai cair
      dom.addEventListener('dragstart', () => setTimeout(() => dom.classList.add('leva'))); dom.addEventListener('dragend', () => dom.classList.remove('leva'));
      // só depois do clique: rolar ao selecionar tiraria a foto do lugar no meio de um arraste
      dom.querySelector('img').addEventListener('click', () => requestAnimationFrame(() => vivo && dom.classList.contains('sel') && bar.scrollIntoView({ block: 'nearest' })));
      return { dom, update: n => { if (n.type.name !== 'foto') return false; node = n; pinta(n); return true; }, selectNode: () => dom.classList.add('sel'), deselectNode: () => dom.classList.remove('sel'), stopEvent: e => bar.contains(e.target) || e.target === puxa, ignoreMutation: () => true, destroy: () => { vivo = false; } };
    };
  }
});

// '- [ ] ' no jeito do Markdown: o '- ' já virou lista comum, então troca pela lista de marcar
const Caixinha = Extension.create({
  name: 'caixinha', priority: 1000,
  addInputRules() { return [new InputRule({ find: /^\[( |x|X)?\]\s$/, handler: ({ state, range, match, chain }) => {
    const $p = state.doc.resolve(range.from); if ($p.depth < 2 || $p.node($p.depth - 1).type.name !== 'listItem') return null;
    let c = chain().deleteRange(range).toggleTaskList(); if (/x/i.test(match[1] || '')) c = c.updateAttributes('taskItem', { checked: true }); c.run();
  } })]; }
});

/* ---------- Editor ---------- */
export function criar({ onde, doc, texto, mudou, selecao, carrega, abre, arquivos }) {
  const temTexto = d => !!d?.getData('text/plain')?.trim();
  const extensions = [StarterKit.configure({ trailingNode: { notAfter: ['paragraph', 'heading', 'bulletList', 'orderedList', 'taskList'] }, heading: { levels: [1, 2] }, underline: false, dropcursor: { color: '#EBB454', width: 3 }, link: { openOnClick: true, autolink: true, linkOnPaste: true, defaultProtocol: 'https', protocols: ['http', 'https', 'mailto', 'tel'], HTMLAttributes: { rel: 'noopener noreferrer', target: '_blank' } } }),
      Caixinha, TaskList, TaskItem.configure({ nested: true }), Placeholder.configure({ placeholder: 'Escreva aqui' }), Foto.configure({ carrega, abre })];
  // Documento que não confere com o formato é trocado pelo texto simples, para a nota nunca abrir vazia
  let content = deTexto(texto); if (doc) try { getSchema(extensions).nodeFromJSON(doc).check(); content = doc; } catch (e) { console.warn('formato estranho, abrindo pelo texto', e); }
  const ed = new Editor({
    element: onde, content, extensions,
    editorProps: {
      attributes: { 'aria-label': 'Texto da nota', role: 'textbox', 'aria-multiline': 'true', spellcheck: 'true' },
      handlePaste: (v, e) => { const f = [...(e.clipboardData?.files || [])]; if (!f.length || temTexto(e.clipboardData)) return false; arquivos(f); return true; },
      handleDrop: (v, e, s, movido) => { const f = [...(e.dataTransfer?.files || [])]; if (movido || !f.length) return false; e.preventDefault(); arquivos(f, v.posAtCoords({ left: e.clientX, top: e.clientY })?.pos); return true; }
    },
    onUpdate: () => mudou(), onTransaction: () => selecao()
  });
  const acoes = { negrito: c => c.toggleBold(), italico: c => c.toggleItalic(), titulo: c => c.toggleHeading({ level: 1 }), subtitulo: c => c.toggleHeading({ level: 2 }), lista: c => c.toggleBulletList(), numeros: c => c.toggleOrderedList(), marcar: c => c.toggleTaskList(), desfaz: c => c.undo(), refaz: c => c.redo() };
  const ativo = { negrito: ['bold'], italico: ['italic'], titulo: ['heading', { level: 1 }], subtitulo: ['heading', { level: 2 }], lista: ['bulletList'], numeros: ['orderedList'], marcar: ['taskList'] };
  return {
    editor: ed, doc: () => ed.getJSON(), foco: p => ed.commands.focus(p),
    faz: a => acoes[a]?.(ed.chain().focus()).run(), ativo: a => !!ativo[a] && ed.isActive(...ativo[a]),
    pode: a => a === 'desfaz' ? ed.can().undo() : a === 'refaz' ? ed.can().redo() : true,
    // Põe fotos no cursor, no ponto indicado ou no fim, sempre entre blocos
    foto(lista, pos, fim) {
      const { state, view } = ed, nos = lista.map(x => state.schema.nodes.foto.create(x)); let p = fim ? state.doc.content.size : pos ?? state.selection.to, tr = fim ? state.tr : closeHistory(state.tr);
      const $p = state.doc.resolve(Math.min(p, state.doc.content.size));
      if ($p.depth) { const raiz = $p.node(1), vazio = $p.depth === 1 && raiz.isTextblock && !raiz.content.size; if (vazio && !fim) { tr = tr.delete($p.before(1), $p.after(1)); p = $p.before(1); } else p = $p.parentOffset === 0 && $p.depth === 1 && raiz.isTextblock ? $p.before(1) : $p.after(1); }
      tr = tr.insert(p, nos); if (tr.doc.lastChild?.type.name === 'foto') tr = tr.insert(tr.doc.content.size, state.schema.nodes.paragraph.create());
      if (fim) tr.setMeta('addToHistory', false).setMeta('preventUpdate', true); view.dispatch(fim ? tr : tr.scrollIntoView()); if (!fim) ed.commands.focus();
    },
    trocaFoto(de, para) { const tr = ed.state.tr; ed.state.doc.descendants((n, p) => { if (n.type.name === 'foto' && n.attrs.id === de) tr.setNodeMarkup(p, undefined, { ...n.attrs, id: para }); }); if (tr.docChanged) ed.view.dispatch(tr.setMeta('addToHistory', false)); },
    largura: () => ed.view.dom.clientWidth, fim: () => { ed.destroy(); onde.innerHTML = ''; }
  };
}
