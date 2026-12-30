"""Testador da Gaveta, versao alpha 0.11.

Abre a Gaveta num navegador de verdade (Chromium) e faz os testes da planilha,
clicando e digitando. Cada teste comeca com o app vazio, uma vez em tamanho de
PC e outra em tamanho de celular.

Instalar:  pip install playwright  &&  playwright install chromium
Rodar:     python testador_gaveta_alpha_0.11.py caminho/do/index.html
"""
import functools, http.server, json, re, sys, tempfile, threading, traceback
from datetime import datetime, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

PAGINA = Path(sys.argv[1]).resolve()
FOTO = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cfc0f01f00050001ff56c72f0d0000000049454e44ae426082")
TESTES = []
expect.set_options(timeout=3000)


def teste(numero, nome, onde=("pc", "celular")):
    def guarda(f):
        TESTES.append((numero, nome, onde, f))
        return f
    return guarda


class App:
    """Os gestos que uma pessoa faz na Gaveta."""
    def __init__(self, pagina, celular):
        self.p, self.celular = pagina, celular
        self.vista = pagina.locator("#vista")

    def ir(self, gaveta):
        gaveta = "Tarefas" if gaveta in ("Casa", "Carro") else gaveta
        if self.celular:
            if self.p.locator("#voltar").is_visible(): self.p.click("#voltar")
            if gaveta == "Inicio": return
        self.p.locator(f"[data-a=ir][data-g={gaveta}]:visible").first.click()

    def novo_item(self, gaveta="Notas"):
        """Toca no + e, se a tela perguntar, escolhe a gaveta."""
        self.p.locator("[data-a=mais]:visible").click()
        assunto = gaveta.lower() if gaveta in ("Casa", "Carro") else ""; gaveta = "Tarefas" if assunto else gaveta
        if self.p.locator("#escolher").is_visible(): self.p.locator(f"#escolher [data-g={gaveta}]").click()
        if assunto: self.p.click(f"#eAss [data-t={assunto}]"); self.p.focus("#eText")
        expect(self.p.locator("#nText, #eText").locator("visible=true")).to_be_focused()

    def na_nota(self): return not self.p.locator("#editor").is_visible()
    def titulo(self): return self.p.locator("#nText" if self.na_nota() else "#eText")
    def corpo(self): return self.p.locator(".ProseMirror")
    def digitar(self, *linhas):
        """Escreve no texto da nota, tecla por tecla. Lista vazia de linhas so da Enter."""
        self.corpo().focus()
        for n, l in enumerate(linhas):
            if n: self.p.keyboard.press("Enter")
            self.p.keyboard.type(l)
    def pronto(self):
        if self.na_nota():
            if self.celular: self.p.click("#nVolta"); expect(self.p.locator("#nota")).to_be_hidden()
            else: self.p.wait_for_timeout(500)
        else: self.p.click("#ePronto"); expect(self.p.locator("#editor")).to_be_hidden()
    def texto_salvo(self, titulo):
        """O texto simples que ficou no banco, para o item com esse titulo."""
        self.p.wait_for_timeout(450)
        return self.p.evaluate("""t => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { r.result.transaction('itens').objectStore('itens').getAll().onsuccess = e => { r.result.close(); ok(e.target.result.find(i => i.text === t)); }; }; })""", titulo)

    def arquivos(self, *arqs): self.p.set_input_files("#arquivos", [dict(name=n, mimeType=t, buffer=b) for n, t, b in arqs], timeout=20000)

    def guardar(self, texto="", botao="A fazer", gaveta="Notas", arqs=()):
        """+, gaveta, escreve, Pronto. Se saiu do Inicio, entra na gaveta para conferir."""
        no_inicio = self.p.locator("#titulo").inner_text() == "Início"
        self.novo_item(gaveta)
        if texto: self.titulo().fill(texto)
        if arqs:
            self.arquivos(*arqs); fotos = sum(m.startswith("image/") for _, m, _ in arqs)
            if gaveta == "Notas" and self.na_nota(): expect(self.p.locator("#nDoc .foto")).to_have_count(fotos); expect(self.p.locator("#nAnexos .anexo")).to_have_count(len(arqs) - fotos)
            else: expect(self.p.locator("#eAnexos .anexo")).to_have_count(len(arqs))
        if botao == "Já fiz": self.p.click("[data-a=eFiz]")
        self.pronto()
        if no_inicio: self.ir(gaveta)

    def item(self, texto): return self.vista.locator("[data-a=abrir]", has_text=texto).first
    def abrir(self, texto): self.item(texto).click(); expect(self.p.locator("#editor, #nota:not(.vazia)").locator("visible=true").first).to_be_visible()
    def fechar(self):
        if self.na_nota(): self.pronto()
        else: self.p.locator("[data-a=fechar]").first.click(); expect(self.p.locator("#editor")).to_be_hidden()
    def apagar(self):
        if self.na_nota(): self.p.click("#nMais"); self.p.click("#nApaga")
        else: self.p.click("[data-a=apagar]")
    def mudar_gaveta(self, g):
        if self.na_nota(): self.p.click("#nMais"); self.p.select_option("#nGav", g)
        else: self.p.select_option("#eGav", g)
    def filtra(self, tag): self.p.locator("[data-a=tagsFiltra]:visible").click(); self.p.locator("#tagPanel [data-a=filtra]", has_text=tag).click(); expect(self.p.locator("#tagPanel")).to_be_hidden()
    def tags_do_filtro(self):
        b = self.p.locator("[data-a=tagsFiltra]:visible")
        if not b.count(): return []
        b.click(); t = self.p.locator("#tagPanel [data-a=filtra] span").all_inner_texts(); self.p.keyboard.press("Escape"); expect(self.p.locator("#tagPanel")).to_be_hidden(); return t
    def feito(self): self.vista.locator("[data-k=feito]").click()
    def tem(self, texto): expect(self.vista).to_contain_text(texto)
    def nao_tem(self, texto): expect(self.vista).not_to_contain_text(texto)

    def buscar(self, texto):
        if not self.p.locator("#busca").is_visible(): self.p.click("#lupa")
        self.p.fill("#busca", texto)

    def calendario(self):
        if self.celular: self.ir("Inicio"); self.p.click("#agenda")
        return self.p.locator("#vista .cal" if self.celular else "#calPC .cal")

    def opcoes(self): self.p.locator("[data-a=opcoes]:visible").click()
    def baixar(self, clique):
        with self.p.expect_download() as d: clique()
        return Path(d.value.path()), d.value.suggested_filename
    def itens(self): return self.vista.locator('[data-a=abrir]')
    def backup(self):
        self.opcoes(); arq, nome = self.baixar(lambda: self.p.click("[data-a=backup]")); assert re.fullmatch(r"gaveta-alpha-[\d.]+-backup-[\d-]+\.json", nome), nome; self.p.click("[data-a=fechaOp]"); return arq
    def restaurar(self, arq): self.opcoes(); self.p.set_input_files("#restaura", arq)
    def por_tag(self, *tags):
        self.p.click("#nTag")
        for x in tags: self.p.fill("#pTag", x); self.p.press("#pTag", "Enter")
        self.p.keyboard.press("Escape"); expect(self.p.locator("#tagPanel")).to_be_hidden()
    def lixeira(self):
        if self.celular: self.opcoes(); self.p.click("#lixCel")
        else: self.p.click("#lixPC")
        expect(self.p.locator("#titulo")).to_have_text("Lixeira")
    def lembrar(self, d): self.p.fill("#eLemb", d.strftime("%Y-%m-%d"))
    def recarregar(self): self.p.wait_for_timeout(300); self.p.reload(); self.p.wait_for_timeout(300)


HOJE = datetime.now()
FOTO_ARQ, NOTA_ARQ = ("foto da festa.png", "image/png", FOTO), ("relatorio.txt", "text/plain", b"conteudo original")

# ---------------------------------------------------------------- planilha
@teste(1, "Guardar uma nota no Tudo")
def _(a): a.guardar("Minha nota"); a.tem("Minha nota"); a.ir("Inicio"); a.nao_tem("Minha nota")

@teste(2, "Continua depois de recarregar")
def _(a):
    a.guardar("Minha nota"); a.recarregar(); a.tem("Minha nota"); expect(a.p.locator("#aviso")).to_be_hidden()

@teste(4, "Primeira linha vira titulo")
def _(a):
    a.guardar("Lista\npao\nleite"); a.abrir("Lista"); expect(a.titulo()).to_have_value("Lista"); assert a.texto_salvo("Lista")["body"] == "pao\nleite"

@teste(5, "Salva sozinha")
def _(a):
    a.guardar("Nota"); a.abrir("Nota"); a.digitar("texto novo"); a.fechar(); a.recarregar(); a.ir("Notas"); a.abrir("Nota"); expect(a.corpo()).to_contain_text("texto novo")

@teste(6, "Link clicavel no texto")
def _(a):
    a.novo_item(); a.titulo().fill("Links"); a.digitar("Ver https://example.com/pagina?x=1 agora"); l = a.corpo().locator("a"); expect(l).to_have_attribute("href", "https://example.com/pagina?x=1"); expect(l).to_have_attribute("target", "_blank"); expect(l).to_have_css("color", "rgb(235, 180, 84)")
    a.p.context.route("https://example.com/**", lambda r: r.fulfill(body="ok"))
    with a.p.context.expect_page() as n: l.click()
    assert n.value.url.startswith("https://example.com/pagina")

@teste(7, "Trocar de gaveta, ida e volta")
def _(a):
    a.guardar("Muda"); a.abrir("Muda"); a.digitar("- [ ] um", "dois"); a.p.wait_for_timeout(450); a.mudar_gaveta("Tarefas"); a.nao_tem("Muda"); a.ir("Tarefas"); a.tem("Muda")
    a.abrir("Muda"); expect(a.p.locator("#editor")).to_be_visible(); a.mudar_gaveta("Notas"); expect(a.p.locator("#editor")).to_be_hidden(); expect(a.titulo()).to_have_value("Muda"); expect(a.corpo().locator("li[data-type=taskItem], ul[data-type=taskList] li")).to_have_count(2)

@teste(8, "Apagar e desfazer, com anexo")
def _(a):
    a.guardar("Com foto", arqs=[FOTO_ARQ]); a.abrir("Com foto"); a.apagar(); a.nao_tem("Com foto")
    a.p.click("#toast button"); a.tem("Com foto"); a.recarregar(); a.ir("Notas"); a.abrir("Com foto"); foto_abre(a, "#nDoc img")

@teste(9, "Casa: a fazer")
def _(a):
    a.guardar("Trocar torneira", gaveta="Casa"); expect(a.vista.locator(".todo")).to_contain_text("Trocar torneira"); a.tem("Sem data"); a.tem("casa"); a.ir("Inicio"); a.nao_tem("Trocar torneira"); a.tem("Nada para hoje"); a.vista.get_by_text("Ver a outra tarefa").click(); a.tem("Trocar torneira")

@teste(10, "Carro: ja fiz")
def _(a):
    a.guardar("Troquei o oleo", "Já fiz", "Carro"); expect(a.vista.locator(".todo")).to_have_count(0); a.feito(); expect(a.item("Troquei o oleo")).to_contain_text("Hoje")

def feito(a):
    a.guardar("Limpar filtro", gaveta="Casa"); a.p.click("#vista .todo [data-a=feito]")

@teste(11, "Marcar como feito")
def _(a): feito(a); expect(a.vista.locator(".todo")).to_have_count(0); a.tem("Lembrar de novo?")

@teste(12, "Lembrar em 6 meses")
def _(a):
    feito(a); a.vista.get_by_text("Em 6 meses").click(); a.nao_tem("Lembrar de novo?"); a.feito()
    m = (HOJE.month + 5) % 12; nomes = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(); a.tem("lembrar em"); a.tem(nomes[m])

def lembrete(a):
    a.guardar("Revisao", gaveta="Carro"); a.abrir("Revisao"); a.lembrar(HOJE); a.fechar(); a.ir("Inicio")

@teste(13, "Lembrete de hoje no topo")
def _(a): lembrete(a); a.tem("Para hoje"); expect(a.vista.locator(".todo")).to_contain_text("Revisao")

@teste(14, "Adiar 7 dias")
def _(a):
    lembrete(a); a.p.click("#vista [data-a=adiar]"); a.nao_tem("Para hoje"); a.ir("Tarefas"); a.tem("Com data")
    d = HOJE + timedelta(7); a.calendario()
    if d.month != HOJE.month: a.p.locator("[data-a=mesDepois]:visible").click()
    a.p.locator(f"[data-d='{d:%Y-%m-%d}']:visible").click(); a.tem("Revisao")

@teste(15, "Tocar num dia do calendario")
def _(a):
    a.guardar("De ontem"); a.abrir("De ontem"); ontem = HOJE - timedelta(1); a.p.click("#nMais"); a.p.fill("#nDia", f"{ontem:%Y-%m-%d}"); a.p.click("#nMais"); a.fechar(); a.guardar("De hoje"); a.ir("Inicio"); a.calendario()
    if ontem.month != HOJE.month: a.p.locator("[data-a=mesAntes]:visible").click()
    b = a.p.locator(f"[data-d='{ontem:%Y-%m-%d}']:visible"); expect(b).to_have_class(re.compile("tem")); b.click(); a.tem("De ontem"); a.nao_tem("De hoje"); a.abrir("De ontem"); expect(a.titulo()).to_have_value("De ontem")

@teste(16, "Trocar de mes")
def _(a):
    a.calendario(); t = a.p.locator("[data-a=mesHoje]:visible"); nome = t.inner_text(); a.p.locator("[data-a=mesDepois]:visible").click()
    expect(t).not_to_have_text(nome); t.click(); expect(t).to_have_text(nome)

@teste(17, "Contatos antigos viram nota com a tag contato, e Casa e Carro viram Tarefas")
def _(a):
    r = Path(tempfile.mkdtemp()) / "x.json"; base = dict(date="2026-12-01", created=1, updated=1)
    r.write_text(json.dumps(dict(app="gaveta", v=1, itens=[dict(base, id="c1", d="Contatos", text="Ze", phone="67 90000-0000", body="veio rapido"), dict(base, id="c2", d="Contatos", text="So nome"), dict(base, id="k1", d="Casa", text="Pia", todo=True, remind=f"{HOJE:%Y-%m-%d}"), dict(base, id="k2", d="Carro", text="Oleo", todo=False), dict(base, id="k3", d="Casa", text="Na lixeira", lixo=int(HOJE.timestamp() * 1000))], arquivos=[])))
    a.restaurar(r); a.ir("Inicio"); a.tem("Pia"); a.tem("casa"); a.ir("Tarefas"); a.tem("Pia"); a.feito(); a.tem("Oleo"); a.tem("carro"); a.ir("Notas"); assert a.tags_do_filtro() == ["contato"]; a.tem("67 90000-0000"); a.tem("veio rapido"); a.tem("So nome"); a.lixeira(); a.tem("Na lixeira"); a.tem("Tarefas")

@teste(18, "Banco da 0.10 atualizado no lugar: nada some e a troca fica gravada")
def _(a):
    a.p.evaluate("""() => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { const t = r.result.transaction('itens', 'readwrite'), o = t.objectStore('itens'), b = { body: '', phone: '', date: '2026-12-01', todo: true, remind: '', tags: [], files: [], created: 1, updated: 1, exp: 0 };
      o.put({ ...b, id: 'a', d: 'Casa', text: 'Calha' }); o.put({ ...b, id: 'b', d: 'Carro', text: 'Pneu', todo: false }); o.put({ ...b, id: 'c', d: 'Contatos', text: 'Ana', phone: '67 91111-1111', todo: false }); o.put({ ...b, id: 'd', d: 'Carro', text: 'Velho', lixo: Date.now() }); t.oncomplete = () => { r.result.close(); ok(); }; }; })""")
    a.recarregar(); a.ir("Tarefas"); a.tem("Calha"); a.filtra("casa"); a.tem("Calha"); a.ir("Notas"); a.tem("Ana"); a.tem("67 91111-1111")
    d = a.p.evaluate("new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => r.result.transaction('itens').objectStore('itens').getAll().onsuccess = e => { r.result.close(); ok(e.target.result.map(i => [i.id, i.d, i.tags])); }; })"); assert sorted(d) == [["a", "Tarefas", ["casa"]], ["b", "Tarefas", ["carro"]], ["c", "Notas", ["contato"]], ["d", "Tarefas", ["carro"]]], d

@teste(19, "Busca sem acento")
def _(a): a.guardar("Trocar lâmpada"); a.guardar("Outra"); a.ir("Inicio"); a.buscar("lampada"); a.tem("lâmpada"); a.nao_tem("Outra")

@teste(20, "Busca por texto e arquivo")
def _(a):
    a.guardar("Ze 67 98888-1234"); a.ir("Inicio"); a.guardar("Documento", arqs=[NOTA_ARQ]); a.ir("Inicio")
    a.buscar("98888"); a.tem("Ze"); a.nao_tem("Documento"); a.buscar("relatorio"); a.tem("Documento"); a.nao_tem("Ze")

def foto_abre(a, sel):
    expect(a.p.locator(sel)).to_have_attribute("src", re.compile("^blob:")); a.p.wait_for_function("s => document.querySelector(s).naturalWidth > 0", arg=sel, timeout=3000)

@teste(21, "Foto pelo clipe")
def _(a): a.guardar("Festa", arqs=[FOTO_ARQ]); foto_abre(a, "#vista .mini"); a.abrir("Festa"); foto_abre(a, "#nDoc img")

SOLTA = """([tipo, alvo]) => { const d = new DataTransfer(); d.items.add(new File(['abc'], 'print.png', {type:'image/png'}));
 const e = tipo === 'paste' ? new ClipboardEvent('paste', {clipboardData:d, bubbles:true, cancelable:true}) : new DragEvent(tipo, {dataTransfer:d, bubbles:true, cancelable:true});
 document.querySelector(alvo).dispatchEvent(e); }"""

@teste(22, "Colar print fora de uma nota vai para a Galeria", ("pc",))
def _(a): a.p.evaluate(SOLTA, ["paste", "#vista"]); a.p.wait_for_timeout(300); a.recarregar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1); a.ir("Notas"); a.nao_tem("print.png")

@teste(23, "Arrastar arquivo", ("pc",))
def _(a):
    a.ir("Casa"); a.p.evaluate(SOLTA, ["dragover", "#vista"]); expect(a.p.locator("#solte")).to_be_visible(); a.p.evaluate(SOLTA, ["drop", "#vista"])
    expect(a.p.locator("#solte")).to_be_hidden(); expect(a.p.locator("#eAnexos .anexo")).to_contain_text("print.png"); a.p.click("#ePronto"); a.recarregar(); a.ir("Casa"); a.tem("print.png")

@teste(24, "Baixar anexo")
def _(a):
    a.guardar("Doc", arqs=[NOTA_ARQ]); a.abrir("Doc"); arq, nome = a.baixar(lambda: a.p.locator("[data-a=baixar]:visible").click()); assert nome == "relatorio.txt" and arq.read_bytes() == NOTA_ARQ[2]

def transfer(a): a.guardar(gaveta="Transfer", arqs=[NOTA_ARQ]); a.tem("relatorio.txt")

@teste(25, "Transfer fica separado")
def _(a):
    transfer(a); a.tem("some em 7 dias"); a.ir("Inicio"); a.nao_tem("relatorio.txt"); expect(a.calendario().locator(".tem")).to_have_count(0)

@teste(26, "Guardar do Transfer")
def _(a): transfer(a); a.p.locator("#vista [data-a=deVez]").click(); a.nao_tem("relatorio.txt"); a.ir("Documentos"); a.tem("relatorio.txt"); a.ir("Notas"); a.nao_tem("relatorio.txt"); a.ir("Transfer"); a.guardar("So texto", gaveta="Transfer"); a.p.locator("#vista [data-a=deVez]").first.click(); a.ir("Notas"); expect(a.itens()).not_to_have_count(0)

@teste(27, "Transfer some em 7 dias (adiantando o relogio)")
def _(a):
    transfer(a); a.p.wait_for_timeout(300); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=6, hours=23)); a.p.reload(); a.ir("Transfer"); a.tem("relatorio.txt")
    a.p.clock.set_fixed_time(datetime.now() + timedelta(days=7, minutes=5)); a.p.reload(); a.p.wait_for_timeout(300); a.ir("Inicio"); a.ir("Transfer"); a.nao_tem("relatorio.txt")

@teste(28, "Trabalho virou tag: dados da 0.4 no banco passam para Notas")
def _(a):
    a.guardar("Comum"); a.p.evaluate("""() => new Promise((ok, erro) => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { const t = r.result.transaction('itens', 'readwrite');
      t.objectStore('itens').put({id: 'velho', d: 'Trabalho', text: 'Oficio antigo', body: '', phone: '', date: '2026-12-01', todo: false, remind: '', files: [], created: 1, updated: 1, exp: 0}); t.oncomplete = () => { r.result.close(); ok(); }; t.onerror = erro; }; })""")
    a.recarregar(); a.ir("Notas"); a.tem("Oficio antigo"); a.tem("trabalho"); a.filtra("trabalho"); a.nao_tem("Comum"); expect(a.itens()).to_have_count(1)
    assert a.p.evaluate("""() => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { r.result.transaction('itens').objectStore('itens').get('velho').onsuccess = e => { r.result.close(); ok(e.target.result.d + ' ' + e.target.result.tags); }; }; })""") == "Notas trabalho"

@teste(29, "Trabalho virou tag: backup da 0.4")
def _(a):
    r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text(json.dumps(dict(app="gaveta", v=1, itens=[dict(id="t1", d="Trabalho", text="Reuniao", date="2026-12-01", created=1, updated=1)], arquivos=[]))); a.restaurar(r); a.ir("Notas"); a.tem("Reuniao"); a.tem("trabalho")
    for g in ("Trabalho",): expect(a.p.locator(f"[data-g={g}]")).to_have_count(0)
    expect(a.p.get_by_text("Modo trabalho")).to_have_count(0)

def povoar(a):
    a.guardar("Com foto", arqs=[FOTO_ARQ]); a.guardar("Outra nota"); a.ir("Inicio"); a.guardar("Reparo", gaveta="Casa"); a.ir("Inicio")

@teste(30, "Backup e restaurar sem repetir")
def _(a):
    povoar(a); b = a.backup(); a.ir("Notas"); a.abrir("Com foto"); a.apagar(); a.nao_tem("Com foto"); a.restaurar(b); a.p.wait_for_timeout(300); a.tem("Com foto"); expect(a.itens()).to_have_count(2); foto_abre(a, "#vista .mini")

@teste(31, "Backup do PC no celular", ("celular",))
def _(a):
    with a.novo(False) as pc: povoar(pc); b = json.loads(pc.backup().read_text("utf-8"))
    arq = Path(tempfile.mkdtemp()) / "b.json"; arq.write_text(json.dumps(b), "utf-8"); a.restaurar(arq); a.ir("Tarefas"); a.tem("Reparo"); a.ir("Notas"); a.tem("Outra nota"); expect(a.itens()).to_have_count(2); foto_abre(a, "#vista .mini")

@teste(32, "Apagar tudo pede confirmacao")
def _(a):
    povoar(a); a.opcoes(); a.p.click("#limpar"); expect(a.p.locator("#limpar")).to_contain_text("Toque de novo"); a.p.click("#limpar"); a.recarregar(); expect(a.itens()).to_have_count(0); a.ir("Notas"); expect(a.itens()).to_have_count(0)

@teste(33, "Botao voltar do celular", ("celular",))
def _(a): a.ir("Casa"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início"); expect(a.p.locator("#tiles")).to_be_visible()

@teste(34, "Cinco seguidas, um toque cada")
def _(a):
    for n in range(5): a.guardar(f"Item {n}")
    expect(a.itens()).to_have_count(5); a.recarregar(); expect(a.itens()).to_have_count(5)

# ---------------------------------------------------------------- casos dificeis, fora da planilha
@teste("X1", "Nota que parece codigo aparece como texto")
def _(a): a.guardar("<img src=x onerror=alert(1)> <b>oi</b>"); a.tem("<b>oi</b>"); assert not a.vista.locator("b b, img[src=x]").count()

@teste("X2", "Fechar a pagina logo depois de digitar")
def _(a):
    a.guardar("Nota"); a.abrir("Nota"); a.digitar("digitei e sai"); a.p.reload(); a.p.wait_for_timeout(300); a.ir("Notas"); a.abrir("Nota"); expect(a.corpo()).to_contain_text("digitei e sai")

@teste("X3", "Arquivo que nao e backup")
def _(a):
    a.guardar("Fica"); r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text('{"oi":1}'); a.restaurar(r); expect(a.p.locator("#toast")).to_contain_text("não é um backup"); a.p.click("[data-a=fechaOp]"); a.tem("Fica")

@teste("X4", "Arquivo acima de 25 MB")
def _(a): a.novo_item("Casa"); a.arquivos(("grande.bin", "application/octet-stream", b"0" * (26 * 1048576))); expect(a.p.locator("#toast")).to_contain_text("25 MB"); expect(a.p.locator("#eAnexos .anexo")).to_have_count(0)

@teste("X5", "Duas abas abertas", ("pc",))
def _(a):
    b = App(a.p.context.new_page(), False); b.p.goto(a.p.url); b.ir("Notas"); a.guardar("Da primeira"); b.tem("Da primeira"); b.guardar("Da segunda"); a.tem("Da segunda"); a.recarregar(); a.tem("Da primeira"); a.tem("Da segunda")

@teste("X6", "Botao voltar com uma nota aberta", ("celular",))
def _(a): a.guardar("Nota"); a.ir("Notas"); a.abrir("Nota"); a.p.go_back(); expect(a.p.locator("#nota")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Notas")

@teste("X7", "Voltar depois de fechar a nota pela seta", ("celular",))
def _(a):
    a.guardar("Nota"); a.ir("Notas"); a.abrir("Nota"); a.fechar(); a.p.go_back(); a.p.wait_for_timeout(300); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("X8", "Tarefa so com assunto, sem texto, nao fica guardada")
def _(a): a.novo_item("Casa"); a.p.click("#ePronto"); a.ir("Tarefas"); a.tem("Tudo em dia"); a.recarregar(); a.ir("Tarefas"); expect(a.itens()).to_have_count(0)

@teste("X9", "Item novo fechado sem escrever nao guarda nada")
def _(a): a.novo_item(); a.pronto(); a.ir("Notas"); expect(a.itens()).to_have_count(0); a.recarregar(); expect(a.itens()).to_have_count(0)

@teste("X10", "Item novo sobrevive a recarregar no meio da escrita")
def _(a): a.novo_item("Casa"); a.p.fill("#eText", "ainda escrevendo"); a.p.reload(); a.ir("Tarefas"); a.tem("ainda escrevendo"); a.recarregar(); a.ir("Tarefas"); expect(a.itens()).to_have_count(1)

@teste("X11", "300 itens continuam rapidos")
def _(a):
    itens = [dict(id=f"i{n}", d="Notas", text=f"Nota {n}", body="texto", date=f"{HOJE - timedelta(n // 5):%Y-%m-%d}", created=n, updated=n) for n in range(300)]
    r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text(json.dumps(dict(app="gaveta", v=1, itens=itens, arquivos=[]))); a.restaurar(r); expect(a.p.locator("#toast")).to_contain_text("300")
    ms = a.p.evaluate("""async () => { const b = document.querySelector('#busca'), t = performance.now(); b.value = 'nota 299'; b.dispatchEvent(new Event('input')); document.body.offsetHeight; return performance.now() - t }"""); assert ms < 200, f"busca levou {ms:.0f} ms"

@teste("X12", "Dentro de uma moldura restrita, como no Claude")
def _(a):
    url = a.p.url; a.p.goto(url.split("#")[0] + "moldura"); f = a.p.frame_locator("iframe"); f.locator("[data-a=mais]:visible").click(); f.locator("#escolher [data-g=Tarefas]").click(); f.locator("#eText").fill("Na moldura"); f.locator("#ePronto").click(); f.get_by_text("Ver a outra tarefa").click(); expect(f.locator("#vista")).to_contain_text("Na moldura")
    a.p.reload(); f.get_by_text("Ver a outra tarefa").click(); expect(f.locator("#vista")).to_contain_text("Na moldura"); expect(f.locator("#aviso")).to_be_hidden()


@teste("X13", "Marcar como feito dentro da nota aberta")
def _(a):
    a.guardar("Pintar", gaveta="Casa"); a.abrir("Pintar"); a.p.click("[data-a=eFiz]"); a.fechar(); a.tem("Lembrar de novo?"); expect(a.vista.locator(".todo")).to_have_count(0); expect(a.p.locator("#titulo")).to_have_text("Tarefas")
    a.p.wait_for_timeout(600); assert a.p.url.endswith("#tarefas"), a.p.url

@teste("X14", "Marcar ja fiz sem querer e voltar mantem o lembrete")
def _(a):
    a.guardar("Pintar", gaveta="Casa"); a.abrir("Pintar"); d = HOJE + timedelta(20); a.lembrar(d); a.p.click("[data-a=eFiz]"); a.p.click("[data-a=eFazer]"); expect(a.p.locator("#eLemb")).to_have_value(f"{d:%Y-%m-%d}"); a.fechar(); a.nao_tem("Lembrar de novo?"); expect(a.vista.locator(".todo")).to_have_count(1)

@teste("X15", "Colar varias linhas no titulo separa titulo e texto")
def _(a): a.novo_item(); a.titulo().fill("Lista\nA\n- B"); expect(a.titulo()).to_have_value("Lista"); assert a.texto_salvo("Lista")["body"] == "A\n- B"

@teste("X16", "Fechar uma nota e trocar de gaveta na mesma hora")
def _(a):
    a.guardar("Um"); a.abrir("Um"); a.p.evaluate("document.querySelector('[data-a=nFecha]').click(); document.querySelector('[data-a=ir][data-g=Links]').click()")
    a.p.wait_for_timeout(600); expect(a.p.locator("#titulo")).to_have_text("Links"); assert a.p.url.endswith("#links"), a.p.url


# ---------------------------------------------------------------- Inicio (novo na 0.4)
@teste("I1", "Ordem: para hoje, com data, sem data")
def _(a):
    for nome, dias in (("Sem prazo", None), ("Mes que vem", 30), ("Vencido", 0), ("Semana que vem", 7)):
        a.guardar(nome, gaveta="Casa")
        if dias is not None: a.abrir(nome); a.lembrar(HOJE + timedelta(dias)); a.fechar()
    a.tem("Sem prazo"); assert [x.split("\n")[0] for x in a.itens().all_inner_texts()] == ["Vencido", "Semana que vem", "Mes que vem", "Sem prazo"]; a.ir("Inicio"); assert [x.split("\n")[0] for x in a.itens().all_inner_texts()] == ["Vencido"]; a.tem("Ver as outras 3 tarefas")

@teste("I2", "Marcar como feito sem sair do Inicio")
def _(a):
    a.guardar("Trocar torneira", gaveta="Casa"); a.abrir("Trocar torneira"); a.lembrar(HOJE); a.fechar(); a.ir("Inicio"); a.p.click("#vista [data-a=feito]"); expect(a.p.locator("#tiles" if a.celular else "#nav [data-g=Inicio][aria-current]")).to_be_visible(); a.tem("Lembrar de novo?")
    a.vista.get_by_text("Em 1 ano").click(); a.nao_tem("Trocar torneira"); a.ir("Casa"); a.feito(); a.tem("Trocar torneira"); a.tem(str(HOJE.year + 1))

@teste("I3", "Lembrete de algo ja feito volta no dia, e fazer de novo guarda os dois registros")
def _(a):
    a.novo_item("Carro"); a.p.fill("#eText", "Troca de oleo"); a.p.click("[data-a=eFiz]"); a.p.click("#ePronto"); a.vista.get_by_text("Em 6 meses").click(); a.p.wait_for_timeout(300); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=190)); a.p.reload(); a.ir("Inicio"); a.tem("Troca de oleo"); a.tem("fazer de novo")
    a.p.click("#vista [data-a=deNovo]"); a.vista.get_by_text("Não", exact=True).click(); a.nao_tem("Troca de oleo"); a.ir("Carro"); a.feito(); expect(a.itens()).to_have_count(2); assert a.vista.locator(".tg", has_text="carro").count() == 2

@teste("I4", "Dentro da gaveta, o + abre direto nela")
def _(a): a.ir("Tarefas"); a.p.locator("[data-a=mais]:visible").click(); expect(a.p.locator("#escolher")).to_be_hidden(); expect(a.p.locator("#eGav")).to_have_value("Tarefas"); expect(a.p.locator("#eText")).to_be_focused()

@teste("I5", "Calendario: abrir pelo icone e voltar", ("celular",))
def _(a): a.calendario(); expect(a.p.locator("#titulo")).to_have_text("Calendário"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início"); expect(a.p.locator("#agenda")).to_be_visible()

@teste("I6", "Colar texto solto: nas gavetas abre nota nova, no Inicio abre a janelinha", ("pc",))
def _(a):
    colar(a, "Colado\nresto"); expect(a.p.locator("#rTexto")).to_have_value("Colado\nresto"); a.p.keyboard.press("Escape"); a.ir("Documentos")
    a.p.evaluate("() => { const d = new DataTransfer(); d.setData('text/plain', 'Colado\\nresto'); document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }")
    expect(a.titulo()).to_have_value("Colado"); a.pronto(); a.ir("Notas"); a.tem("resto")

@teste("I7", "Apagar item novo ainda vazio")
def _(a): a.novo_item("Casa"); a.apagar(); expect(a.p.locator("#editor")).to_be_hidden(); a.ir("Notas"); a.novo_item(); a.apagar(); a.ir("Notas"); expect(a.itens()).to_have_count(0)

# ---------------------------------------------------------------- novidades da 0.5
@teste("T1", "Tags: criar, filtrar e mostrar tudo de novo")
def _(a):
    a.guardar("Sem tag"); a.novo_item(); a.titulo().fill("Pao"); a.por_tag("Receitas", "#cozinha"); a.pronto(); a.tem("receitas"); a.tem("cozinha")
    a.filtra("receitas"); a.nao_tem("Sem tag"); a.tem("Pao"); a.filtra("receitas"); a.tem("Sem tag"); a.filtra("receitas"); a.nao_tem("Sem tag"); a.p.locator("[data-a=tiraFiltro]:visible").click(); a.tem("Sem tag"); a.recarregar(); a.ir("Notas"); a.tem("receitas")

@teste("T2", "Tags: nota nova dentro do filtro ja nasce com a tag")
def _(a):
    a.ir("Notas"); a.novo_item(); a.titulo().fill("Um"); a.por_tag("jogos"); a.pronto(); a.filtra("jogos"); a.novo_item(); expect(a.p.locator("#nTag")).to_contain_text("jogos"); a.titulo().fill("Dois"); a.pronto(); expect(a.itens()).to_have_count(2)

@teste("T3", "Tags: sugestao, repetida e sem acento")
def _(a):
    a.ir("Notas"); a.novo_item(); a.titulo().fill("Um"); a.por_tag("música"); a.pronto(); a.novo_item(); a.titulo().fill("Dois"); a.p.click("#nTag"); a.p.locator("#pLista [data-a=marca]", has_text="música").click(); a.p.keyboard.press("Escape"); a.por_tag("MUSICA", "musica"); expect(a.p.locator("#nTag")).to_have_text("música")
    a.pronto(); assert a.tags_do_filtro() == ["música"]

@teste("T4", "Tags: digitada sem Enter tambem vale, e tirar a ultima some com ela")
def _(a):
    a.guardar("Nota"); a.abrir("Nota"); a.por_tag("viagem"); a.fechar(); a.tem("viagem"); a.recarregar(); a.ir("Notas"); a.abrir("Nota"); a.p.click("#nTag"); a.p.click("#pLista [data-a=marca]"); expect(a.p.locator("#pLista [data-a=marca]")).to_have_count(1); a.p.keyboard.press("Escape"); expect(a.p.locator("#nTag")).to_have_text("Tags"); a.fechar(); assert a.tags_do_filtro() == []; a.recarregar(); a.ir("Notas"); a.nao_tem("viagem")

@teste("T5", "Tags: busca e backup")
def _(a):
    a.ir("Notas"); a.novo_item(); a.titulo().fill("Praia"); a.por_tag("viagem"); a.pronto(); a.guardar("Outra"); a.ir("Inicio"); a.buscar("#viagem"); a.tem("Praia"); a.nao_tem("Outra"); a.p.click("#lupa"); b = a.backup(); a.opcoes(); a.p.click("#limpar"); a.p.click("#limpar"); a.restaurar(b); a.ir("Notas"); a.tem("viagem")

FOTO2, FOTO3 = ("b.png", "image/png", FOTO), ("c.png", "image/png", FOTO)
@teste("G1", "Galeria junta fotos de todas as gavetas, menos Transfer")
def _(a):
    a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ, NOTA_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2, FOTO3]); a.ir("Inicio"); a.guardar(gaveta="Transfer", arqs=[FOTO_ARQ]); a.ir("Galeria")
    expect(a.vista.locator("[data-a=verFoto]")).to_have_count(3); a.p.wait_for_function("[...document.querySelectorAll('.fotos img')].every(i => i.naturalWidth > 0)", timeout=4000); a.ir("Transfer"); a.p.locator("#vista [data-a=deVez]").click(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(4)

@teste("G2", "Galeria: abrir, passar e ir ate o item")
def _(a):
    a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").first.click(); expect(a.p.locator("#fConta")).to_have_text("1 de 2"); expect(a.p.locator("#fDe")).to_contain_text("Festa"); expect(a.p.locator("#fAntes")).to_be_hidden()
    a.p.click("#fDepois"); expect(a.p.locator("#fDe")).to_contain_text("Geladeira"); a.p.click("#fDe"); expect(a.p.locator("#foto")).to_be_hidden(); expect(a.titulo()).to_have_value("Geladeira"); a.fechar(); expect(a.p.locator("#titulo")).to_have_text("Galeria")
    a.p.wait_for_timeout(500); assert a.p.url.endswith("#galeria"), a.p.url

@teste("G3", "Galeria: + guarda fotos soltas")
def _(a):
    a.ir("Galeria"); a.tem("Nenhuma foto ainda")
    with a.p.expect_file_chooser() as c: a.p.locator("[data-a=mais]:visible").click()
    c.value.set_files([dict(name=n, mimeType=t, buffer=b) for n, t, b in (FOTO_ARQ, FOTO2)]); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2); a.ir("Notas"); expect(a.itens()).to_have_count(0); a.recarregar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2)

@teste("G4", "Galeria: apagar o item tira a foto, e baixar funciona")
def _(a):
    a.guardar("Festa", arqs=[FOTO_ARQ]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").click(); arq, nome = a.baixar(lambda: a.p.click("#fBaixar")); assert nome == FOTO_ARQ[0] and arq.read_bytes() == FOTO; a.p.click("[data-a=fFecha]"); a.ir("Notas"); a.abrir("Festa"); a.apagar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(0)

@teste("G5", "Galeria: voltar do celular fecha a foto", ("celular",))
def _(a): a.guardar("Festa", arqs=[FOTO_ARQ]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").click(); a.p.go_back(); expect(a.p.locator("#foto")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Galeria"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("G6", "Galeria: busca pelo nome do item")
def _(a): a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2]); a.ir("Galeria"); a.buscar("gelad"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1)

@teste("P1", "Menu do Novo abre grudado no botao, com teclado", ("pc",))
def _(a):
    a.p.click("#novo"); b, m = a.p.locator("#novo").bounding_box(), a.p.locator("#escolher").bounding_box(); assert abs(m["x"] - b["x"]) < 2 and 0 < m["y"] - b["y"] - b["height"] < 12, (b, m)
    a.p.keyboard.press("ArrowDown"); a.p.keyboard.press("Enter"); expect(a.p.locator("#eGav")).to_have_value("Tarefas"); a.fechar(); a.p.click("#novo"); a.p.keyboard.press("Escape"); expect(a.p.locator("#escolher")).to_be_hidden(); a.p.click("#novo"); a.p.mouse.click(b["x"] + 20, b["y"] + 20); expect(a.p.locator("#escolher")).to_be_hidden()

@teste("P2", "Lupa: abre, fecha e atalho /", ("pc",))
def _(a):
    a.guardar("Nota"); a.ir("Casa"); b = a.p.locator("#busca"); expect(b).to_be_hidden(); a.p.click("#lupa"); expect(b).to_be_focused(); a.p.keyboard.press("Escape"); expect(b).to_be_hidden(); a.p.keyboard.press("/"); expect(b).to_be_focused(); expect(b).to_have_value(""); a.p.locator("#titulo").click(); expect(b).to_be_hidden()
    a.ir("Notas"); a.digitar("1/2"); expect(a.corpo()).to_contain_text("1/2"); expect(b).to_be_hidden()

@teste("L1", "Todas as telas usam a largura inteira, sem barra de lado", ("pc",))
def _(a):
    a.guardar("Um nome de nota bem comprido para testar a quebra de linha em telas estreitas"); a.ir("Inicio"); a.guardar("Reparo", gaveta="Casa")
    for larg, alt in ((320, 640), (360, 740), (600, 800), (768, 1024), (844, 390), (1000, 700), (1080, 1920), (1279, 800), (1366, 768), (1920, 1080), (3440, 1440)):
        a.p.set_viewport_size(dict(width=larg, height=alt))
        for g in ("Inicio", "Tarefas", "Links", "Notas", "Galeria", "Transfer", "Lixeira"):
            a.p.evaluate("g => { location.hash = g.toLowerCase() }", g); a.p.wait_for_timeout(60); m = a.p.evaluate("""() => { const e = document.documentElement, f = [...document.querySelectorAll('#lado, #meio, #direita, #nota')].filter(x => x.offsetWidth).map(x => x.getBoundingClientRect()); return [e.scrollWidth, Math.min(...f.map(x => x.left)), innerWidth - Math.max(...f.map(x => x.right))] }""")
            assert m[0] <= larg and m[1] <= 24 and m[2] <= 24, (larg, g, m)

@teste("L2", "Monitor em pe: calendario vai para o icone", ("pc",))
def _(a): a.p.set_viewport_size(dict(width=1080, height=1920)); expect(a.p.locator("#direita")).to_be_hidden(); a.p.click("#agenda"); expect(a.p.locator("#vista .cal")).to_be_visible(); a.p.set_viewport_size(dict(width=1600, height=900)); expect(a.p.locator("#calPC .cal")).to_be_visible(); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("L3", "Texto do lembrete em Casa")
def _(a):
    a.guardar("Hoje", gaveta="Casa"); a.abrir("Hoje"); a.lembrar(HOJE); a.fechar(); expect(a.item("Hoje")).to_contain_text("Para hoje"); a.abrir("Hoje"); a.lembrar(HOJE - timedelta(2)); a.fechar(); expect(a.item("Hoje")).to_contain_text("Era para"); a.nao_tem("Lembrar em")

# ---------------------------------------------------------------- editor de notas (novo na 0.6)
def tipos(a): return [n["type"] for n in a.p.evaluate("t => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { r.result.transaction('itens').objectStore('itens').getAll().onsuccess = e => { r.result.close(); ok(e.target.result.find(i => i.text === t).doc.content); }; }; })", "N")]

def nota(a, *linhas): a.ir("Notas"); a.novo_item(); a.titulo().fill("N"); a.digitar(*linhas); a.p.wait_for_timeout(450)

@teste("N1", "Markdown vira formatacao e continua depois de recarregar")
def _(a):
    nota(a, "# Titulo", "um **forte** aqui", "- item", "dois", "", "1. primeiro"); c = a.corpo(); expect(c.locator("h1")).to_have_text("Titulo"); expect(c.locator("strong")).to_have_text("forte"); expect(c.locator("ul li")).to_have_count(2); expect(c.locator("ol li")).to_have_count(1); expect(c).not_to_contain_text("**")
    a.recarregar(); a.ir("Notas"); a.abrir("N"); expect(a.corpo().locator("strong")).to_have_text("forte"); expect(a.corpo().locator("h1")).to_have_text("Titulo")

@teste("N2", "Lista de marcar")
def _(a):
    nota(a, "[ ] caixas", "fita"); a.corpo().locator("input").first.click(); a.fechar(); a.tem("✓ caixas"); a.recarregar(); a.ir("Notas"); a.abrir("N"); expect(a.corpo().locator("input").first).to_be_checked(); expect(a.corpo().locator("input").nth(1)).not_to_be_checked()

@teste("N3", "Botoes de formatacao")
def _(a):
    nota(a, "abc"); a.p.keyboard.press("Control+a")
    for f, sel in (("negrito", "strong"), ("italico", "em"), ("titulo", "h1"), ("subtitulo", "h2"), ("lista", "ul li"), ("numeros", "ol li"), ("marcar", "ul[data-type=taskList] li")):
        a.p.click(f"#nBarra [data-f={f}]"); expect(a.corpo().locator(sel)).to_have_count(1); expect(a.p.locator(f"#nBarra [data-f={f}]")).to_have_attribute("aria-pressed", "true"); a.p.click(f"#nBarra [data-f={f}]"); expect(a.corpo().locator(sel)).to_have_count(0)

@teste("N4", "Desfazer nao mistura notas")
def _(a):
    a.ir("Notas"); a.guardar("Um"); a.abrir("Um"); a.digitar("texto do um"); a.fechar(); a.guardar("Dois"); a.abrir("Dois"); a.digitar("dois"); a.p.wait_for_timeout(600)
    for _ in range(5): a.p.keyboard.press("Control+z")
    expect(a.corpo()).not_to_contain_text("um"); a.fechar(); a.abrir("Um"); expect(a.corpo()).to_have_text("texto do um")

@teste("N5", "Foto entra onde esta o cursor, com tamanho e posicao guardados")
def _(a):
    nota(a, "antes", "depois"); a.p.keyboard.press("ArrowUp"); a.p.keyboard.press("End"); a.arquivos(FOTO_ARQ); expect(a.corpo().locator(".foto")).to_have_count(1); a.p.wait_for_timeout(500); assert tipos(a)[:3] == ["paragraph", "foto", "paragraph"], tipos(a)
    a.corpo().locator(".foto img").click(); a.p.click(".fBar [data-w='33']"); a.p.click(".fBar [data-al=centro]"); a.p.wait_for_timeout(500); a.recarregar(); a.ir("Notas"); a.abrir("N"); foto_abre(a, "#nDoc .foto img"); expect(a.corpo().locator(".fQuadro")).to_have_attribute("style", re.compile("33%")); expect(a.corpo().locator(".foto")).to_have_attribute("data-lado", "centro")

@teste("N6", "Foto: puxar o canto muda o tamanho")
def _(a):
    nota(a, "x"); a.arquivos(FOTO_ARQ); f = a.corpo().locator(".foto"); f.locator("img").click(); a.p.click(".fBar [data-w='33']"); q = f.locator(".fQuadro"); antes = q.bounding_box()["width"]; h = f.locator(".puxa").bounding_box(); a.p.mouse.move(h["x"] + 12, h["y"] + 12); a.p.mouse.down(); a.p.mouse.move(h["x"] + 90, h["y"] + 40, steps=5); a.p.mouse.up(); dep = q.bounding_box()["width"]; assert dep > antes + 50, (antes, dep)
    a.p.wait_for_timeout(500); a.recarregar(); a.ir("Notas"); a.abrir("N"); assert abs(a.corpo().locator(".fQuadro").bounding_box()["width"] - dep) < 4

@teste("N7", "Foto: mover com as setas e arrastando")
def _(a):
    nota(a, "um", "dois", "tres"); a.arquivos(FOTO_ARQ); a.corpo().locator(".foto img").click(); a.p.click(".fBar [data-f=sobe]"); a.p.click(".fBar [data-f=sobe]"); a.p.wait_for_timeout(500); assert tipos(a).index("foto") == 1, tipos(a)
    if not a.celular: a.corpo().locator(".foto img").drag_to(a.corpo().locator("p", has_text="tres"), target_position=dict(x=200, y=20)); a.p.wait_for_timeout(500); assert tipos(a).index("foto") == 3 and tipos(a).count("foto") == 1, tipos(a)

@teste("N8", "Tirar foto, desfazer e a Galeria acompanha")
def _(a):
    nota(a, "x"); a.arquivos(FOTO_ARQ); a.corpo().locator(".foto img").click(); a.p.click(".fBar [data-f=tira]"); expect(a.corpo().locator(".foto")).to_have_count(0); a.p.wait_for_timeout(500); a.p.click("#nBarra [data-f=desfaz]"); expect(a.corpo().locator(".foto")).to_have_count(1); foto_abre(a, "#nDoc .foto img"); a.p.wait_for_timeout(500); a.fechar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1)
    a.ir("Notas"); a.abrir("N"); a.corpo().locator(".foto img").click(); a.p.click(".fBar [data-f=tira]"); a.p.wait_for_timeout(500); a.fechar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(0)
    assert a.p.evaluate("() => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { r.result.transaction('arquivos').objectStore('arquivos').count().onsuccess = e => { r.result.close(); ok(e.target.result); }; }; })") == 0

@teste("N9", "Foto copiada para outra nota tem vida propria", ("pc",))
def _(a):
    nota(a, "x"); a.arquivos(FOTO_ARQ); a.corpo().locator(".foto img").click(); a.p.keyboard.press("Control+c"); a.novo_item(); a.titulo().fill("Copia"); a.corpo().focus(); a.p.keyboard.press("Control+v"); expect(a.corpo().locator(".foto")).to_have_count(1); a.p.wait_for_timeout(700); a.abrir("N"); a.apagar(); a.lixeira(); a.p.click("[data-a=esvazia]"); a.p.click("[data-a=esvazia]"); a.recarregar(); a.ir("Notas"); a.abrir("Copia"); foto_abre(a, "#nDoc .foto img")

@teste("N10", "Colar print e arrastar arquivo dentro da nota", ("pc",))
def _(a):
    nota(a, "um", "dois"); a.p.evaluate(SOLTA.replace("'abc'", "Uint8Array.from(atob('%s'), c => c.charCodeAt(0))" % __import__("base64").b64encode(FOTO).decode()), ["paste", ".ProseMirror"]); expect(a.corpo().locator(".foto")).to_have_count(1); a.arquivos(NOTA_ARQ); expect(a.p.locator("#nAnexos .anexo")).to_contain_text("relatorio.txt"); a.p.wait_for_timeout(500); a.recarregar(); a.ir("Notas"); a.abrir("N"); foto_abre(a, "#nDoc .foto img"); a.p.click("#nAnexos [data-a=tiraAnexo]"); expect(a.p.locator("#nAnexos .anexo")).to_have_count(0); a.p.click("#toast button"); expect(a.p.locator("#nAnexos .anexo")).to_have_count(1); a.digitar("z"); assert len(a.texto_salvo("N")["files"]) == 2

@teste("N11", "Fixar no topo")
def _(a):
    a.guardar("Primeira"); a.guardar("Segunda"); assert a.itens().first.inner_text().startswith("Segunda"); a.abrir("Primeira"); a.p.click("#nMais"); a.p.click("[data-a=nFixa]"); a.fechar(); expect(a.itens().first).to_contain_text("Primeira"); a.recarregar(); a.ir("Notas"); expect(a.itens().first).to_contain_text("Primeira"); expect(a.vista.locator(".pino")).to_have_count(1)

@teste("N12", "Nota da 0.5: abre igual, sem salvar nada so por abrir")
def _(a):
    r = Path(tempfile.mkdtemp()) / "x.json"; corpo = "Levar:\n- [ ] um\n1. a\n2. b\n\n**nao** 2*3 <b>"; r.write_text(json.dumps(dict(app="gaveta", v=1, itens=[dict(id="v5", d="Notas", text="Velha", body=corpo, date="2026-12-01", created=1, updated=1, files=[dict(id="f1", name="f.png", type="image/png", size=70)])], arquivos=[dict(id="f1", name="f.png", type="image/png", size=70, data=__import__("base64").b64encode(FOTO).decode())])))
    a.restaurar(r); a.ir("Notas"); a.abrir("Velha"); foto_abre(a, "#nDoc .foto img"); expect(a.corpo()).to_contain_text("2*3 <b>"); expect(a.corpo().locator("input")).to_have_count(1); assert a.texto_salvo("Velha")["body"] == corpo and a.texto_salvo("Velha")["updated"] == 1; a.fechar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1)

@teste("N13", "Tres colunas no PC: abre a primeira e troca sem janela", ("pc",))
def _(a):
    a.guardar("Um"); a.guardar("Dois"); a.ir("Inicio"); a.ir("Notas"); expect(a.titulo()).to_have_value("Dois"); expect(a.p.locator("#direita")).to_be_hidden(); a.abrir("Um"); expect(a.titulo()).to_have_value("Um"); expect(a.vista.locator(".sel")).to_contain_text("Um"); a.ir("Casa"); expect(a.p.locator("#nota")).to_be_hidden(); expect(a.p.locator("#direita")).to_be_visible()

@teste("N14", "Duas abas com a mesma nota", ("pc",))
def _(a):
    a.guardar("N"); b = App(a.p.context.new_page(), False); b.p.goto(a.p.url); b.ir("Notas"); expect(b.titulo()).to_have_value("N"); a.digitar("da primeira"); expect(b.corpo()).to_contain_text("da primeira"); b.p.wait_for_timeout(300); b.digitar(""); b.p.keyboard.press("End"); b.p.keyboard.type(" e segunda"); expect(a.corpo()).to_contain_text("da primeira e segunda")

@teste("N15", "Ver a foto grande e voltar para a nota")
def _(a):
    nota(a, "x"); a.arquivos(FOTO_ARQ); a.corpo().locator(".foto img").click(); a.p.click(".fBar [data-f=abre]"); expect(a.p.locator("#foto")).to_be_visible(); expect(a.p.locator("#fConta")).to_have_text("1 de 1")
    a.p.go_back() if a.celular else a.p.click("[data-a=fFecha]"); expect(a.p.locator("#foto")).to_be_hidden(); expect(a.titulo()).to_have_value("N"); expect(a.p.locator("#nota")).to_be_visible(); a.p.wait_for_timeout(500)
    if a.celular: a.p.go_back(); expect(a.p.locator("#nota")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Notas")

@teste("N16", "Link perigoso colado nao vira link", ("pc",))
def _(a):
    nota(a, "x"); a.p.evaluate("""() => { const d = new DataTransfer(); d.setData('text/html', '<a href="javascript:alert(1)">clique</a><img src=x onerror="window.furou=1"><script>window.furou=1<\\/script>'); d.setData('text/plain', 'clique'); document.querySelector('.ProseMirror').dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }"""); expect(a.corpo()).to_contain_text("clique"); expect(a.corpo().locator("a, img, script")).to_have_count(0); assert not a.p.evaluate("window.furou")

# ---------------------------------------------------------------- lixeira
@teste("Z1", "Lixeira: some das telas, restaura com foto")
def _(a):
    a.guardar("Festa", arqs=[FOTO_ARQ]); a.abrir("Festa"); a.apagar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(0); a.ir("Inicio"); a.buscar("Festa"); expect(a.itens()).to_have_count(0); a.recarregar(); a.lixeira(); a.tem("some em 30 dias"); a.p.click("[data-a=devolve]"); a.nao_tem("Festa"); a.ir("Notas"); a.abrir("Festa"); foto_abre(a, "#nDoc .foto img")

@teste("Z2", "Lixeira: vale para Casa, apagar de vez pede confirmacao")
def _(a):
    a.guardar("Pia", gaveta="Casa"); a.abrir("Pia"); a.apagar(); a.ir("Inicio"); a.nao_tem("Pia"); a.lixeira(); a.tem("Tarefas"); a.p.click("[data-a=deVezMesmo]"); a.tem("Apagar mesmo?"); a.tem("Pia"); a.p.click("[data-a=deVezMesmo]"); a.nao_tem("Pia"); a.recarregar(); a.lixeira(); a.tem("vazia")

@teste("Z3", "Lixeira: some sozinho em 30 dias")
def _(a):
    a.guardar("Velho", gaveta="Casa"); a.abrir("Velho"); a.apagar(); a.p.wait_for_timeout(300); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=29)); a.p.reload(); a.lixeira(); a.tem("Velho"); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=30, minutes=5)); a.p.reload(); a.p.wait_for_timeout(300); a.lixeira(); a.nao_tem("Velho")

@teste("Z4", "Lixeira entra no backup e continua lixeira")
def _(a):
    a.guardar("Fica"); a.guardar("Vai"); a.abrir("Vai"); a.apagar(); b = a.backup(); a.opcoes(); a.p.click("#limpar"); a.p.click("#limpar"); a.restaurar(b); a.ir("Notas"); a.tem("Fica"); a.nao_tem("Vai"); a.lixeira(); a.tem("Vai")

# ---------------------------------------------------------------- app instalado
def pronto(a): a.p.evaluate("navigator.serviceWorker.ready.then(() => new Promise(r => navigator.serviceWorker.controller ? r() : navigator.serviceWorker.addEventListener('controllerchange', r)))")

JOGA = """([tipo, alvo, fs]) => { const d = new DataTransfer(); fs.forEach(([n, t, b]) => d.items.add(new File([Uint8Array.from(atob(b), c => c.charCodeAt(0))], n, { type: t })));
 const e = tipo === 'paste' ? new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true }) : new DragEvent(tipo, { dataTransfer: d, bubbles: true, cancelable: true }); document.querySelector(alvo).dispatchEvent(e); }"""
PDF_ARQ, DOCX_ARQ = ("conta de luz.pdf", "application/pdf", b"%PDF-1.4 teste"), ("ata.docx", "", b"PK teste")
def jogar(a, *arqs, tipo="drop", alvo="body"): a.p.evaluate(JOGA, [tipo, alvo, [[n, t, __import__("base64").b64encode(b).decode()] for n, t, b in arqs]])
def aviso(a, texto): expect(a.p.locator("#toast")).to_contain_text(texto)
def sem_janela(a): expect(a.p.locator("dialog[open]")).to_have_count(0)

@teste("D1", "Jogar um PDF no Inicio: vai para Documentos sem abrir nada")
def _(a):
    jogar(a, PDF_ARQ); aviso(a, "Guardado em Documentos"); sem_janela(a); expect(a.p.locator("#titulo")).to_have_text("Início"); a.ir("Documentos"); a.tem("conta de luz.pdf"); a.recarregar(); a.tem("conta de luz.pdf"); a.ir("Notas"); a.nao_tem("conta de luz"); a.ir("Transfer"); a.nao_tem("conta de luz")

@teste("D2", "Colar um print: vai para a Galeria com nome")
def _(a):
    jogar(a, ("image.png", "image/png", FOTO), tipo="paste"); aviso(a, "Guardada na Galeria"); sem_janela(a); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1); a.vista.locator("[data-a=verFoto]").click(); expect(a.p.locator("#fDe")).to_contain_text("Print " + datetime.now().strftime("%d-%m")); a.p.click("#fDe"); expect(a.p.locator("#doc")).to_be_visible(); foto_abre(a, "#dImg"); a.p.click("[data-a=dFecha]"); sem_janela(a); a.ir("Documentos"); a.nao_tem("Print")

@teste("D3", "Varios de uma vez: cada um no seu lugar, tag em todos e desfazer")
def _(a):
    jogar(a, PDF_ARQ, DOCX_ARQ, FOTO_ARQ); aviso(a, "2 em Documentos, 1 na Galeria"); a.p.locator("#toast button", has_text="Pôr tag").click(); expect(a.p.locator("#dTit")).to_have_text("3 arquivos"); expect(a.p.locator("#dTag")).to_be_focused(); a.p.fill("#dTag", "Casa Nova"); a.p.press("#dTag", "Enter"); a.p.click("[data-a=dFecha]"); a.ir("Documentos"); expect(a.vista.locator(".doc", has_text="casa nova")).to_have_count(2)
    jogar(a, ("outro.pdf", "application/pdf", b"x")); a.tem("outro.pdf"); a.p.locator("#toast button", has_text="Desfazer").click(); a.nao_tem("outro.pdf"); a.filtra("casa nova"); expect(a.itens()).to_have_count(2); a.recarregar(); a.nao_tem("outro.pdf"); a.lixeira(); a.nao_tem("outro.pdf")

@teste("D4", "Baixar direto da lista e renomear")
def _(a):
    jogar(a, PDF_ARQ); a.ir("Documentos"); arq, nome = a.baixar(lambda: a.vista.locator("[data-a=baixar]").click()); assert nome == "conta de luz.pdf" and arq.read_bytes() == PDF_ARQ[2]
    a.itens().first.click(); expect(a.p.locator("#dNome")).to_have_value("conta de luz"); a.p.fill("#dNome", "luz dezembro"); arq, nome = a.baixar(lambda: a.p.click("#dBaixar")); assert nome == "luz dezembro.pdf", nome; a.p.click("[data-a=dFecha]"); a.tem("luz dezembro.pdf"); a.recarregar(); a.tem("luz dezembro.pdf"); a.itens().first.click(); a.p.fill("#dNome", ""); a.p.click("[data-a=dFecha]"); a.tem("luz dezembro.pdf")

@teste("D5", "Tags de Documentos separadas das de Notas, e arquivo novo no filtro ja nasce com a tag")
def _(a):
    a.novo_item(); a.titulo().fill("N"); a.por_tag("danota"); a.pronto(); a.ir("Documentos"); jogar(a, PDF_ARQ); a.itens().first.click(); a.p.focus("#dTag"); expect(a.p.locator("#dSug .tag")).to_have_count(0); a.p.fill("#dTag", "contas"); a.p.click("[data-a=dFecha]"); a.tem("contas"); a.filtra("contas"); jogar(a, DOCX_ARQ); a.tem("ata.docx"); expect(a.itens()).to_have_count(2); a.ir("Notas"); assert a.tags_do_filtro() == ["danota"]

@teste("D14", "Fechar a janela no primeiro clique, mesmo com sugestoes de tag abertas")
def _(a):
    jogar(a, PDF_ARQ, DOCX_ARQ); a.ir("Documentos"); a.itens().first.click(); a.por_doc = [a.p.fill("#dTag", t) or a.p.press("#dTag", "Enter") for t in ("contas", "garantia de compra", "imposto de renda", "escola", "igreja nova")]; a.p.click("[data-a=dFecha]"); a.itens().last.click(); a.p.focus("#dTag"); expect(a.p.locator("#dSug .tag")).to_have_count(5); a.p.click("[data-a=dFecha]"); sem_janela(a)

@teste("D6", "Imagem jogada em Documentos vai para a Galeria")
def _(a):
    a.ir("Documentos"); a.p.set_input_files("#docsIn", [dict(name="rg.png", mimeType="image/png", buffer=FOTO)]); aviso(a, "Guardada na Galeria"); jogar(a, ("outra.png", "image/png", FOTO), PDF_ARQ); a.tem("conta de luz.pdf"); expect(a.itens()).to_have_count(1); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2)

@teste("D7", "Busca por nome e por tag; anexo de nota nao entra em Documentos")
def _(a):
    jogar(a, PDF_ARQ, DOCX_ARQ); a.guardar("Com anexo", arqs=[NOTA_ARQ]); a.ir("Documentos"); a.nao_tem("relatorio"); a.vista.get_by_text("ata.docx").click(); a.p.fill("#dTag", "reuniao"); a.p.click("[data-a=dFecha]"); a.buscar("conta"); expect(a.itens()).to_have_count(1); a.p.fill("#busca", "#reuniao"); expect(a.itens()).to_have_count(1); a.tem("ata.docx"); a.ir("Inicio"); a.buscar("luz"); a.tem("conta de luz.pdf"); a.itens().first.click(); expect(a.p.locator("#dNome")).to_have_value("conta de luz")

@teste("D8", "Apagar, lixeira e restaurar documento")
def _(a):
    jogar(a, PDF_ARQ); a.ir("Documentos"); a.itens().first.click(); a.p.click("[data-a=dApaga]"); a.nao_tem("conta de luz"); a.lixeira(); a.tem("conta de luz.pdf"); a.p.click("[data-a=devolve]"); a.ir("Documentos"); a.tem("conta de luz.pdf"); arq, _n = a.baixar(lambda: a.vista.locator("[data-a=baixar]").click()); assert arq.read_bytes() == PDF_ARQ[2]

@teste("D9", "Documentos e fotos soltas no backup")
def _(a):
    jogar(a, PDF_ARQ, FOTO_ARQ); aviso(a, "1 em Documentos, 1 na Galeria"); arq = a.backup(); a.opcoes(); a.p.click("#limpar"); a.p.click("#limpar"); a.ir("Documentos"); a.nao_tem("conta de luz"); a.restaurar(arq); a.ir("Documentos"); a.tem("conta de luz.pdf"); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1)

@teste("D10", "Escolher Documentos no botao novo abre a escolha de arquivo")
def _(a):
    with a.p.expect_file_chooser() as fc: a.p.locator("[data-a=mais]:visible").click(); a.p.locator("#escolher [data-g=Documentos]").click()
    fc.value.set_files([dict(name=PDF_ARQ[0], mimeType=PDF_ARQ[1], buffer=PDF_ARQ[2])]); aviso(a, "Guardado em Documentos"); a.ir("Documentos"); a.tem("conta de luz.pdf")

@teste("D11", "Voltar do celular fecha a janela do documento", ("celular",))
def _(a): a.ir("Documentos"); jogar(a, PDF_ARQ); a.itens().first.click(); expect(a.p.locator("#doc")).to_be_visible(); a.p.go_back(); expect(a.p.locator("#doc")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Documentos"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("D12", "Soltar em nota aberta, Casa e coluna do Transfer continua como antes", ("pc",))
def _(a):
    a.ir("Casa"); jogar(a, PDF_ARQ, alvo="#vista"); expect(a.p.locator("#eAnexos .anexo")).to_contain_text("conta de luz.pdf"); a.p.click("#ePronto"); a.ir("Inicio"); jogar(a, DOCX_ARQ, alvo="#transPC"); expect(a.p.locator("#transPC")).to_contain_text("ata.docx"); a.guardar("N"); jogar(a, NOTA_ARQ, alvo="#nCorpo"); expect(a.p.locator("#nAnexos")).to_contain_text("relatorio.txt"); a.ir("Documentos"); expect(a.itens()).to_have_count(0)

@teste("D13", "Arquivo com nome malicioso aparece como texto")
def _(a): jogar(a, ("<img src=x onerror=window.furou=1>.pdf", "application/pdf", b"x")); a.ir("Documentos"); a.tem("<img src=x"); a.itens().first.click(); a.p.wait_for_timeout(200); assert not a.p.evaluate("window.furou")

def compartilhar(a, titulo="", texto="", link="", arquivos=()):
    """Faz o mesmo pedido que o Android faz ao compartilhar com o app."""
    pronto(a)
    with a.p.expect_navigation(): a.p.evaluate("""([ti, te, li, fs]) => { const f = document.createElement('form'); f.method = 'POST'; f.enctype = 'multipart/form-data'; f.action = 'compartilhar';
      for (const [n, v] of [['titulo', ti], ['texto', te], ['link', li]]) { const i = document.createElement('input'); i.name = n; i.value = v; f.append(i); }
      const d = new DataTransfer(); fs.forEach(([n, t, b]) => d.items.add(new File([new Uint8Array(b)], n, {type: t}))); const i = document.createElement('input'); i.type = 'file'; i.multiple = true; i.name = 'arquivos'; i.files = d.files; f.append(i);
      document.body.append(f); f.submit(); }""", [titulo, texto, link, [[n, t, list(b)] for n, t, b in arquivos]])

@teste("A1", "Abre sem internet, com as notas")
def _(a):
    a.guardar("Antes de cair"); pronto(a); a.p.wait_for_timeout(300); a.p.context.set_offline(True); a.p.reload(); a.tem("Antes de cair"); a.guardar("Sem internet"); a.recarregar(); a.tem("Sem internet")
    assert a.p.evaluate("document.fonts.load('16px \\'Hanken Grotesk\\'').then(f => f.length)") > 0

@teste("A2", "Requisitos para instalar", ("celular",))
def _(a):
    m = a.p.evaluate("fetch('manifest.webmanifest').then(r => r.json())"); assert m["display"] == "standalone" and m["share_target"]["method"] == "POST"
    for i in m["icons"]: assert a.p.evaluate("u => createImageBitmap ? fetch(u).then(r => r.blob()).then(createImageBitmap).then(b => b.width + 'x' + b.height) : ''", i["src"]) == i["sizes"]
    erros = a.p.context.new_cdp_session(a.p).send("Page.getInstallabilityErrors")["installabilityErrors"]; erros = [e for e in erros if e["errorId"] != "in-incognito"]; assert not erros, erros

@teste("A3", "Mesma versao no app e no sw.js", ("pc",))
def _(a):
    assert "editor.js?v=" + re.search(r"alpha ([\d.]+)", (PAGINA.parent / "sw.js").read_text("utf-8")).group(1) in PAGINA.read_text("utf-8"); v = [re.search(r"VERSAO = '([^']+)'", (PAGINA.parent / n).read_text("utf-8")).group(1) for n in ("index.html", "sw.js")]; assert v[0] == v[1], v

@teste("A4", "Compartilhar foto: um toque para guardar", ("celular",))
def _(a):
    compartilhar(a, arquivos=[FOTO_ARQ]); expect(a.p.locator("#chegou")).to_be_visible(); a.p.locator("#chegou [data-g=Notas]").click(); expect(a.p.locator("#chegou")).to_be_hidden()
    a.tem("foto da festa.png"); foto_abre(a, "#vista .mini"); a.recarregar(); expect(a.p.locator("#chegou")).to_be_hidden(); expect(a.itens()).to_have_count(1); foto_abre(a, "#vista .mini")

@teste("A5", "Compartilhar link com titulo", ("celular",))
def _(a):
    compartilhar(a, "Receita de pao", "https://example.com/pao"); expect(a.p.locator("#cTexto")).to_have_value("Receita de pao\nhttps://example.com/pao"); a.p.locator("#chegou [data-g=Notas]").click()
    a.abrir("Receita de pao"); expect(a.corpo().locator("a")).to_have_attribute("href", "https://example.com/pao")

@teste("A6", "Compartilhar para Carro, ja fiz", ("celular",))
def _(a):
    compartilhar(a, texto="Nota do oleo", arquivos=[FOTO_ARQ, NOTA_ARQ]); a.p.locator("#chegou [data-g=Tarefas]").click(); a.p.get_by_text("Tarefas: já fiz").click(); a.ir("Tarefas"); a.feito(); expect(a.vista.locator(".todo")).to_have_count(0)
    a.abrir("Nota do oleo"); expect(a.p.locator(".anexo")).to_have_count(2)

@teste("A7", "Desistir de compartilhar nao guarda nada", ("celular",))
def _(a): compartilhar(a, texto="Nao quero"); a.p.click("[data-a=cSair]"); a.nao_tem("Nao quero"); a.recarregar(); expect(a.p.locator("#chegou")).to_be_hidden(); a.nao_tem("Nao quero")

VARIOS = [("b 10.pdf", "application/pdf", b"x" * 300), ("b 2.docx", "", b"x" * 100), ("A.xlsx", "", b"x" * 500), ("z.zip", "", b"x" * 200), ("c.pptx", "", b"x"), ("d.psd", "", b"x"), ("e.mp4", "video/mp4", b"x"), ("f.xyz", "", b"x"), ("sem extensao", "", b"x")]
def ver(a, modo=None, ordem=None):
    a.p.click("#verPor")
    if modo: a.p.click(f"#verMenu [data-m={modo}]")
    for o in ordem or []: a.p.click(f"#verMenu [data-o={o}]")
    a.p.keyboard.press("Escape"); expect(a.p.locator("#verMenu")).to_be_hidden()
def nomes(a): return a.p.evaluate("[...document.querySelectorAll('#vista [data-a=abrir] b, #vista .lin b')].map(x => x.textContent).filter((x, n, l) => l.indexOf(x) === n)")

@teste("V1", "Cada tipo de documento com seu grupo e cor propria")
def _(a):
    jogar(a, *VARIOS); a.ir("Documentos"); expect(a.vista.locator(".tipo")).to_have_count(9); r = a.p.evaluate("Object.fromEntries([...document.querySelectorAll('#vista .doc')].map(d => [d.querySelector('b').textContent, [d.querySelector('.tipo').dataset.tipo, getComputedStyle(d.querySelector('.tipo')).backgroundColor, d.querySelector('.tipo span').textContent]]))")
    assert {k: v[0] for k, v in r.items()} == {"b 10.pdf": "pdf", "b 2.docx": "texto", "A.xlsx": "planilha", "z.zip": "zip", "c.pptx": "slides", "d.psd": "arte", "e.mp4": "midia", "f.xyz": "outro", "sem extensao": "outro"}, r
    assert len({v[1] for v in r.values()}) == 8 and r["b 10.pdf"][2] == "PDF" and r["sem extensao"][2] == "ARQ", r

@teste("V2", "Ordenar documentos por nome, tamanho, tipo e data, e inverter")
def _(a):
    jogar(a, *VARIOS[:4]); a.ir("Documentos"); ver(a, ordem=["nome"]); assert nomes(a) == ["A.xlsx", "b 2.docx", "b 10.pdf", "z.zip"], nomes(a); ver(a, ordem=["nome"]); assert nomes(a) == ["z.zip", "b 10.pdf", "b 2.docx", "A.xlsx"], nomes(a)
    ver(a, ordem=["tamanho"]); assert nomes(a) == ["A.xlsx", "b 10.pdf", "z.zip", "b 2.docx"], nomes(a); ver(a, ordem=["tipo"]); assert nomes(a) == ["b 10.pdf", "b 2.docx", "A.xlsx", "z.zip"], nomes(a); a.p.wait_for_timeout(20); jogar(a, ("novo.pdf", "application/pdf", b"x")); a.tem("novo.pdf"); ver(a, ordem=["data"]); assert nomes(a)[0] == "novo.pdf", nomes(a); ver(a, ordem=["data"]); assert nomes(a)[-1] == "novo.pdf", nomes(a)

@teste("V3", "Icones e lista: abrir, baixar e lembrar a escolha")
def _(a):
    jogar(a, PDF_ARQ, DOCX_ARQ); a.ir("Documentos"); ver(a, "icones", ["nome"]); expect(a.vista.locator(".icones button")).to_have_count(2); a.itens().last.click(); expect(a.p.locator("#dNome")).to_have_value("conta de luz"); a.p.click("[data-a=dFecha]"); ver(a, "lista"); expect(a.vista.locator(".lin")).to_have_count(2); arq, n = a.baixar(lambda: a.vista.locator("[data-a=baixar]").last.click()); assert n == PDF_ARQ[0]
    a.recarregar(); a.ir("Documentos"); expect(a.vista.locator(".lin")).to_have_count(2); assert nomes(a) == ["ata.docx", "conta de luz.pdf"]; a.itens().first.click(); expect(a.p.locator("#doc")).to_be_visible(); a.p.click("[data-a=dFecha]"); a.ir("Galeria"); a.nao_tem("ata.docx")

@teste("V4", "Clicar no titulo da coluna ordena", ("pc",))
def _(a):
    jogar(a, *VARIOS[:4]); a.ir("Documentos"); ver(a, "lista"); a.vista.locator(".cabLin [data-o=nome]").click(); assert nomes(a)[0] == "A.xlsx"; expect(a.vista.locator(".cabLin [data-o=nome]")).to_be_focused(); a.vista.locator(".cabLin [data-o=nome]").click(); assert nomes(a)[0] == "z.zip"

@teste("V5", "Galeria: grandes, pequenas, lista, ordem, e a foto aberta segue a mesma ordem")
def _(a):
    a.ir("Galeria"); a.p.set_input_files("#fotosIn", [dict(name=n, mimeType="image/png", buffer=FOTO) for n in ("b.png", "a.png", "c.png")]); f = a.vista.locator("[data-a=verFoto]"); expect(f).to_have_count(3); expect(a.vista.locator("h2")).to_have_count(1); l = f.first.bounding_box()["width"]
    ver(a, "grandes"); assert f.first.bounding_box()["width"] > l * 1.3; ver(a, ordem=["nome"]); expect(a.vista.locator("h2")).to_have_count(0); ver(a, "lista"); assert nomes(a) == ["a.png", "b.png", "c.png"], nomes(a); f.first.click(); arq, n = a.baixar(lambda: a.p.click("#fBaixar")); assert n == "a.png"; a.p.click("#fDepois"); arq, n = a.baixar(lambda: a.p.click("#fBaixar")); assert n == "b.png"
    a.p.click("[data-a=fFecha]"); a.ir("Documentos"); jogar(a, PDF_ARQ); expect(a.vista.locator(".card.doc")).to_have_count(1)

@teste("V6", "Botao de visualizacao so em Documentos e Galeria; escolha estragada nao trava o app")
def _(a):
    for g, n in (("Notas", False), ("Casa", False), ("Documentos", True), ("Galeria", True), ("Inicio", False)): a.ir(g); expect(a.p.locator("#verPor")).to_be_visible(visible=n)
    for ruim in ('{"Documentos":{"modo":"constructor","ord":7},"Galeria":null}', "xx", "null"): a.p.evaluate("v => localStorage.setItem('gaveta-ver', v)", ruim); a.recarregar(); jogar(a, PDF_ARQ); a.ir("Documentos"); expect(a.vista.locator(".card.doc").first).to_be_visible(); a.ir("Inicio")

@teste("V7", "Voltar do celular com o menu de visualizacao aberto", ("celular",))
def _(a): a.ir("Documentos"); a.p.click("#verPor"); a.p.go_back(); expect(a.p.locator("#verMenu")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Início")

def mexe_itens(a, js):
    a.p.evaluate("js => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { const t = r.result.transaction('itens', 'readwrite'), o = t.objectStore('itens'), f = eval(js); o.getAll().onsuccess = e => e.target.result.forEach(i => { f(i); o.put(i); }); t.oncomplete = () => { r.result.close(); ok(); }; }; })", js); a.recarregar()
def cor(a, tag, c): a.p.locator("[data-a=tagsFiltra]:visible").click(); a.p.locator(f"#tagPanel [data-a=cor][data-t='{tag}']").click(); a.p.click(f"#corMenu [data-c={c}]"); expect(a.p.locator("#corMenu")).to_be_hidden(); expect(a.p.locator("#tagPanel")).to_be_visible(); a.p.keyboard.press("Escape"); expect(a.p.locator("#tagPanel")).to_be_hidden()
def cor_de(a, seletor): return a.p.locator(seletor).first.evaluate("e => getComputedStyle(e).backgroundColor")
AZUL, VERDE, CINZA = "rgb(106, 163, 234)", "rgb(104, 192, 124)", "rgb(141, 146, 141)"

@teste("H1", "Galeria por data segue a hora de cada foto, e a hora aparece")
def _(a):
    a.guardar("Nota velha", arqs=[("velha.png", "image/png", FOTO)]); a.p.wait_for_timeout(30); a.ir("Galeria"); a.p.set_input_files("#fotosIn", [dict(name="meio.png", mimeType="image/png", buffer=FOTO)]); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2); a.p.wait_for_timeout(30)
    a.ir("Notas"); a.abrir("Nota velha"); a.arquivos(("nova.png", "image/png", FOTO)); a.p.wait_for_timeout(600); a.fechar(); a.ir("Galeria"); ver(a, "lista"); assert nomes(a) == ["nova.png", "meio.png", "velha.png"], nomes(a); a.recarregar(); a.ir("Galeria"); assert nomes(a) == ["nova.png", "meio.png", "velha.png"], nomes(a)
    ver(a, ordem=["data"]); assert nomes(a) == ["velha.png", "meio.png", "nova.png"], nomes(a); assert re.search(r"hoje, \d\d:\d\d", a.vista.inner_text()); a.vista.locator("[data-a=verFoto]").first.click(); expect(a.p.locator("#fDe")).to_contain_text(re.compile(r"hoje, \d\d:\d\d"))

@teste("H2", "Fotos jogadas juntas: desempata pela data do arquivo")
def _(a):
    a.p.evaluate("b => { const d = new DataTransfer(); for (const [n, h] of [['a.png', 1], ['b.png', 3], ['c.png', 2]]) d.items.add(new File([Uint8Array.from(atob(b), c => c.charCodeAt(0))], n, { type: 'image/png', lastModified: 1.7e12 + h * 36e5 })); document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: d, bubbles: true, cancelable: true })); }", __import__("base64").b64encode(FOTO).decode())
    aviso(a, "3 guardados na Galeria"); a.ir("Galeria"); ver(a, "lista"); mexe_itens(a, "i => i.files.forEach(f => f.em = i.created)"); a.ir("Galeria"); assert nomes(a) == ["b.png", "c.png", "a.png"], nomes(a)

@teste("H3", "Item antigo sem hora no arquivo, e item com o dia mudado")
def _(a):
    jogar(a, PDF_ARQ, DOCX_ARQ); mexe_itens(a, "i => { delete i.files[0].em; delete i.files[0].arq; if (i.files[0].name === 'ata.docx') i.date = '2025-03-05'; }"); a.ir("Documentos"); ver(a, "lista"); assert nomes(a) == ["conta de luz.pdf", "ata.docx"]; t = a.vista.inner_text(); assert re.search(r"hoje, \d\d:\d\d", t) and "5 mar 2025" in t and "2025, " not in t.replace("2025, reuni", ""), t

@teste("T1", "Ordenar documentos por tag, sem tag no fim nos dois sentidos")
def _(a):
    jogar(a, *VARIOS[:4]); a.ir("Documentos")
    for n, t in (("z.zip", "casa"), ("A.xlsx", "obra"), ("b 2.docx", "casa")): a.vista.get_by_text(n, exact=True).click(); a.p.fill("#dTag", t); a.p.click("[data-a=dFecha]")
    ver(a, "lista", ["tag"]); n = nomes(a); assert set(n[:2]) == {"z.zip", "b 2.docx"} and n[2:] == ["A.xlsx", "b 10.pdf"], n; ver(a, ordem=["tag"]); n = nomes(a); assert n[0] == "A.xlsx" and n[3] == "b 10.pdf", n
    a.ir("Galeria"); a.p.click("#verPor"); expect(a.p.locator("#verMenu [data-o=tag]")).to_have_count(0); expect(a.p.locator("#verMenu [data-o]")).to_have_count(4)

@teste("T2", "Bolinha: comeca cinza, muda de cor, nao filtra e continua depois de recarregar")
def _(a):
    a.novo_item(); a.titulo().fill("N"); a.por_tag("igreja"); a.pronto(); a.ir("Notas"); assert "#igreja" not in a.p.locator("#app").inner_text(); assert cor_de(a, "#vista .card .pinta") == CINZA; cor(a, "igreja", "azul"); assert cor_de(a, "#vista .card .pinta") == AZUL; assert a.p.locator("#vista .card .pinta").first.bounding_box()["width"] == 11; expect(a.p.locator("[data-a=tagsFiltra]:visible")).to_have_text("Todas as tags")
    a.recarregar(); jogar(a, PDF_ARQ); a.ir("Documentos"); a.itens().first.click(); a.p.fill("#dTag", "igreja"); a.p.press("#dTag", "Enter"); assert cor_de(a, "#dTagsL .pinta") == AZUL; a.p.locator("#dTagsL [data-a=cor]").click(); a.p.click("#corMenu [data-c=verde]"); expect(a.p.locator("#doc")).to_be_visible(); assert cor_de(a, "#dTagsL .pinta") == VERDE; a.p.click("[data-a=dFecha]"); assert cor_de(a, "#vista .card .pinta") == VERDE; cor(a, "igreja", "cinza"); assert cor_de(a, "#vista .card .pinta") == CINZA

@teste("T3", "Cor pela nota aberta, sem tirar a tag")
def _(a): a.novo_item(); a.titulo().fill("N"); a.por_tag("estudo"); a.p.click("#nTag"); a.p.click("#pLista [data-a=cor]"); a.p.click("#corMenu [data-c=verde]"); assert cor_de(a, "#nTag .pinta") == VERDE; expect(a.p.locator("#pLista [aria-pressed=true]")).to_have_count(1); a.p.keyboard.press("Escape"); expect(a.titulo()).to_have_value("N")

@teste("T4", "Cores no backup; cor estragada ou tag com nome estranho nao trava")
def _(a):
    a.novo_item(); a.titulo().fill("N"); a.por_tag("constructor", "__proto__", 'a"b'); a.pronto(); a.ir("Notas"); cor(a, "constructor", "azul"); cor(a, "__proto__", "verde"); b = a.backup(); a.opcoes(); a.p.click("#limpar"); a.p.click("#limpar"); a.p.wait_for_timeout(300); assert not a.p.evaluate("localStorage.getItem('gaveta-cores')"); a.restaurar(b); a.ir("Notas"); r = a.p.evaluate("[...document.querySelectorAll('#vista .card .tg')].map(t => [t.textContent, getComputedStyle(t.querySelector('.pinta')).backgroundColor])"); assert dict(r) == {"constructor": AZUL, "__proto__": VERDE, 'a"b': CINZA}, r
    for ruim in ("xx", '["azul"]', '{"n":"url(x)"}', "7"): a.p.evaluate("v => localStorage.setItem('gaveta-cores', v)", ruim); a.recarregar(); a.ir("Notas"); a.tem("constructor")

@teste("T5", "Voltar do celular fecha a paleta", ("celular",))
def _(a): a.novo_item(); a.titulo().fill("N"); a.por_tag("x"); a.pronto(); a.ir("Notas"); a.p.locator("[data-a=tagsFiltra]:visible").click(); a.p.click("#pLista [data-a=cor]"); a.p.go_back(); expect(a.p.locator("#corMenu")).to_be_hidden(); expect(a.p.locator("#tagPanel")).to_be_hidden()

@teste("P1", "Painel da nota: marcar varias, buscar, criar e guardar")
def _(a):
    a.novo_item(); a.titulo().fill("Um"); a.por_tag("igreja", "trabalho", "receitas"); a.pronto(); a.novo_item(); a.titulo().fill("Dois"); a.p.click("#nTag"); assert a.p.locator("#pLista [data-a=marca] span").all_inner_texts() == ["igreja", "receitas", "trabalho"]
    a.p.locator("#pLista [data-a=marca]", has_text="igreja").click(); a.p.fill("#pTag", "trab"); expect(a.p.locator("#pLista [data-a=marca]")).to_have_count(1); expect(a.p.locator("[data-a=criaTag]")).to_contain_text("trab"); a.p.click("#pLista [data-a=marca]"); a.p.fill("#pTag", "<b>nova"); a.p.click("[data-a=criaTag]"); expect(a.p.locator("#pLista [aria-pressed=true]")).to_have_count(3); expect(a.p.locator("#nTag")).to_have_text("3 tags")
    a.p.fill("#pTag", "nao criar"); a.p.keyboard.press("Escape"); a.pronto(); a.recarregar(); a.ir("Notas"); a.abrir("Dois"); a.p.click("#nTag"); assert a.p.locator("#pLista [aria-pressed=true] span").all_inner_texts() == ["<b>nova", "igreja", "trabalho"]

@teste("P2", "Menu lateral nao cresce com as tags", ("pc",))
def _(a):
    n = a.p.locator("#nav button").count(); a.novo_item(); a.titulo().fill("N"); a.por_tag("um", "dois", "tres"); a.pronto()
    for g in ("Notas", "Documentos", "Galeria"): a.ir(g); assert a.p.locator("#nav button").count() == n
    assert a.p.evaluate("getComputedStyle(lado).backgroundColor !== getComputedStyle(document.body).backgroundColor && lado.getBoundingClientRect().top === 0 && lado.getBoundingClientRect().left === 0 && lado.getBoundingClientRect().bottom === innerHeight")

@teste("P3", "Notas por ordem de criacao, com fixada no topo, e editar nao muda o lugar")
def _(a):
    for n in ("Primeira", "Segunda", "Terceira"): a.guardar(n); a.p.wait_for_timeout(15)
    ordem = lambda: [x.strip() for x in a.vista.locator("[data-a=abrir] b").all_inner_texts()]
    a.ir("Notas"); assert ordem() == ["Terceira", "Segunda", "Primeira"], ordem(); a.abrir("Primeira"); a.titulo().fill("Primeira x"); a.p.wait_for_timeout(600); a.fechar(); assert ordem() == ["Terceira", "Segunda", "Primeira x"], ordem()
    a.abrir("Segunda"); a.p.click("#nMais"); a.p.click("[data-a=nFixa]"); a.p.wait_for_timeout(200); a.fechar(); assert ordem()[0] == "Segunda", ordem()

@teste("P4", "Imagem que ja estava em Documentos passa para a Galeria com tag, nome e data")
def _(a):
    a.ir("Galeria"); a.p.set_input_files("#fotosIn", [dict(name="rg.png", mimeType="image/png", buffer=FOTO)]); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1); mexe_itens(a, "i => { i.d = 'Documentos'; i.tags = ['familia']; i.date = '2025-03-05'; }"); a.ir("Documentos"); a.nao_tem("rg.png"); a.ir("Galeria"); assert a.tags_do_filtro() == ["familia"]; ver(a, "lista"); a.tem("rg.png"); a.tem("5 mar 2025"); a.vista.locator("[data-a=verFoto]").click(); foto_abre(a, "#fImg")

@teste("P5", "Voltar do celular com o painel aberto fecha so o painel", ("celular",))
def _(a): a.novo_item(); a.titulo().fill("Fica"); a.p.click("#nTag"); a.p.go_back(); expect(a.p.locator("#tagPanel")).to_be_hidden(); expect(a.titulo()).to_have_value("Fica"); expect(a.p.locator("#nota")).to_be_visible(); a.p.go_back(); expect(a.p.locator("#nota")).to_be_hidden()

@teste("P6", "Filtro com muitas tags mostra busca; tag com nome estranho")
def _(a):
    a.novo_item(); a.titulo().fill("N"); a.por_tag(*[f"tag {n}" for n in range(9)], '"><i>'); a.pronto(); a.ir("Notas"); a.guardar("Outra"); a.p.locator("[data-a=tagsFiltra]:visible").click(); a.p.fill("#pTag", "tag 7"); expect(a.p.locator("#pLista [data-a=filtra]")).to_have_count(1); a.p.press("#pTag", "Enter"); expect(a.p.locator("#tagPanel")).to_be_hidden(); expect(a.itens()).to_have_count(1); expect(a.p.locator("[data-a=tagsFiltra]:visible")).to_have_text("tag 7"); a.filtra('"><i>'); expect(a.itens()).to_have_count(1)

def colar(a, texto, alvo="body", tipo="paste"): a.p.evaluate("([t, alvo]) => { const d = new DataTransfer(); d.setData('text/plain', t); document.querySelector(alvo).dispatchEvent(new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true })); }", [texto, alvo])
LINK = "https://example.com/manual/pagina-1?x=2"

@teste("K1", "Colar link fora do Inicio: direto para Links, sem repetir, abre em outra aba")
def _(a):
    a.ir("Documentos"); colar(a, LINK); aviso(a, "Guardado em Links"); sem_janela(a); colar(a, LINK); aviso(a, "já está em Links"); a.ir("Links"); expect(a.itens()).to_have_count(1); l = a.vista.locator(".lnk a"); expect(l).to_have_attribute("href", LINK); expect(l).to_have_attribute("target", "_blank"); a.tem("example.com/manual/pagina-1"); a.recarregar(); a.ir("Links"); expect(a.itens()).to_have_count(1); a.ir("Notas"); a.nao_tem("example.com")
    a.ir("Links"); colar(a, "www.ufms.br"); expect(a.itens()).to_have_count(2); a.p.locator("#toast button", has_text="Desfazer").click(); expect(a.itens()).to_have_count(1)

@teste("K2", "Novo link pelo +: endereco sem https, nome, tag e erro")
def _(a):
    a.p.locator("[data-a=mais]:visible").click(); a.p.click("#escolher [data-g=Links]"); expect(a.p.locator("#lUrl")).to_be_focused(); a.p.click("#lOk"); expect(a.p.locator("#lErro")).to_contain_text("Cole o link"); a.p.fill("#lUrl", "isso nao"); a.p.click("#lOk"); expect(a.p.locator("#lErro")).to_contain_text("não parece"); a.p.fill("#lUrl", "javascript:alert(1)"); a.p.click("#lOk"); expect(a.p.locator("#lnk")).to_be_visible()
    a.p.fill("#lUrl", "ufms.br"); a.p.fill("#lNome", "Site da UFMS"); a.p.fill("#lTag", "trabalho"); a.p.click("#lOk"); expect(a.p.locator("#lnk")).to_be_hidden(); a.ir("Links"); a.tem("Site da UFMS"); a.tem("trabalho"); expect(a.vista.locator(".lnk a")).to_have_attribute("href", "https://ufms.br"); assert a.tags_do_filtro() == ["trabalho"]

@teste("K3", "Editar, copiar, apagar e restaurar link")
def _(a):
    a.ir("Links"); colar(a, LINK); a.itens().first.click(); a.p.fill("#lNome", "Manual"); a.p.click("[data-a=lFecha]"); a.tem("Manual"); a.vista.locator("[data-a=copiaLink]").click(); aviso(a, "Copiado"); assert a.p.evaluate("navigator.clipboard.readText()") == LINK
    a.itens().first.click(); a.p.fill("#lUrl", "quebrado"); a.p.click("[data-a=lFecha]"); aviso(a, "inválido"); expect(a.vista.locator(".lnk a")).to_have_attribute("href", LINK); a.recarregar(); a.ir("Links"); a.tem("Manual"); a.itens().first.click(); a.p.click("#lApaga"); a.nao_tem("Manual"); a.lixeira(); a.tem("Manual"); a.p.click("[data-a=devolve]"); a.ir("Links"); a.tem("Manual")

@teste("K4", "Ordenar e buscar links; link perigoso num backup nao vira clicavel")
def _(a):
    r = Path(tempfile.mkdtemp()) / "x.json"; b = dict(d="Links", date="2026-12-01", updated=1); r.write_text(json.dumps(dict(app="gaveta", v=1, itens=[dict(b, id="1", text="Zebra", body="https://z.com", created=3), dict(b, id="2", text="Abacate", body="https://a.com", created=2, tags=["fruta"]), dict(b, id="3", text="Mau", body="javascript:alert(1)", created=1)], arquivos=[])))
    a.restaurar(r); a.ir("Links"); nm = lambda: a.vista.locator(".lnk b").all_inner_texts(); assert nm() == ["Zebra", "Abacate", "Mau"]; expect(a.vista.locator(".lnk a")).to_have_count(2); a.p.click("#verPor"); expect(a.p.locator("#verModos")).to_be_hidden(); expect(a.p.locator("#verOrdens button")).to_have_count(3); a.p.click("#verMenu [data-o=nome]"); a.p.keyboard.press("Escape"); assert nm() == ["Abacate", "Mau", "Zebra"]; a.buscar("z.com"); assert nm() == ["Zebra"]; a.ir("Inicio"); a.buscar("abac"); a.tem("Abacate"); a.itens().first.click(); expect(a.p.locator("#lUrl")).to_have_value("https://a.com")

@teste("K5", "Compartilhar link: Só guardar em Links, com nome", ("celular",))
def _(a):
    compartilhar(a, "Receita de pao", "https://example.com/pao"); expect(a.p.locator("#cSo")).to_have_text("Só guardar em Links"); a.p.click("#cSo"); aviso(a, "Guardado em Links"); a.ir("Links"); a.tem("Receita de pao"); expect(a.vista.locator(".lnk a")).to_have_attribute("href", "https://example.com/pao"); compartilhar(a, texto="https://example.com/x"); a.p.fill("#cTexto", "Texto comprido\ncom duas linhas\nhttps://example.com/x"); expect(a.p.locator("#cSo")).to_have_text("Só guardar em Notas")

@teste("K6", "Voltar do celular fecha so a janela do link", ("celular",))
def _(a): a.ir("Links"); colar(a, LINK); a.itens().first.click(); expect(a.p.locator("#lnk")).to_be_visible(); a.p.go_back(); expect(a.p.locator("#lnk")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Links")

@teste("K7", "Arrastar link com nome para o app; link colado dentro da nota fica na nota", ("pc",))
def _(a):
    a.p.evaluate("u => { const d = new DataTransfer(); d.setData('text/uri-list', u); d.setData('text/html', '<a href=x>Manual do SEI</a>'); for (const t of ['dragover', 'drop']) document.querySelector('#vista').dispatchEvent(new DragEvent(t, { dataTransfer: d, bubbles: true, cancelable: true })); }", LINK); aviso(a, "Guardado em Links"); expect(a.p.locator("#solte")).to_be_hidden(); a.ir("Links"); a.tem("Manual do SEI"); nota(a, "um"); a.corpo().focus(); colar(a, "https://example.com/na-nota", ".ProseMirror"); expect(a.corpo()).to_contain_text("na-nota"); a.ir("Links"); expect(a.itens()).to_have_count(1)

@teste("R1", "Comecar a digitar no Inicio abre a janelinha e Enter guarda nota", ("pc",))
def _(a):
    a.p.keyboard.type("Ideia boa"); expect(a.p.locator("#rapido")).to_be_visible(); expect(a.p.locator("#rTexto")).to_have_value("Ideia boa"); a.p.keyboard.press("Shift+Enter"); a.p.keyboard.type("segunda linha"); a.p.keyboard.press("Enter"); sem_janela(a); aviso(a, "Guardado em Notas"); expect(a.p.locator("#titulo")).to_have_text("Início"); a.recarregar(); a.ir("Notas"); assert a.texto_salvo("Ideia boa")["body"] == "segunda linha"

@teste("R2", "Janelinha: tarefa com assunto e lembrete", ("pc",))
def _(a):
    a.p.keyboard.type("Trocar filtro"); a.p.click("#rTipos [data-g=Tarefas]"); a.p.click("#rAss [data-t=carro]"); a.p.fill("#rLemb", f"{HOJE:%Y-%m-%d}"); a.p.focus("#rTexto"); a.p.keyboard.press("Enter"); a.tem("Trocar filtro"); a.tem("Para hoje"); a.tem("carro"); a.p.locator("#toast button", has_text="Abrir").click(); expect(a.p.locator("#eAss [data-t=carro]")).to_have_attribute("aria-pressed", "true"); expect(a.p.locator("#eText")).to_have_value("Trocar filtro"); a.fechar()

@teste("R3", "Janelinha: colar link ja escolhe Link; trocar na mao vale; Esc nao perde o texto", ("pc",))
def _(a):
    colar(a, LINK); expect(a.p.locator("#rTipos [data-g=Links]")).to_have_attribute("aria-pressed", "true"); a.p.keyboard.press("Enter"); aviso(a, "Guardado em Links"); a.ir("Links"); expect(a.itens()).to_have_count(1); a.ir("Inicio")
    a.p.keyboard.type("texto comum"); a.p.click("#rTipos [data-g=Links]"); a.p.keyboard.press("Enter"); expect(a.p.locator("#rDica")).to_contain_text("não parece"); a.p.keyboard.press("Escape"); sem_janela(a); a.p.locator("#toast button", has_text="Voltar").click(); expect(a.p.locator("#rTexto")).to_have_value("texto comum"); a.p.click("[data-a=rGuarda]"); a.ir("Notas"); a.tem("texto comum")

@teste("R4", "Digitar fora do Inicio, na busca ou com atalho nao abre a janelinha", ("pc",))
def _(a):
    a.p.keyboard.press("/"); expect(a.p.locator("#busca")).to_be_focused(); a.p.keyboard.type("abc"); sem_janela(a); expect(a.p.locator("#busca")).to_have_value("abc"); a.p.keyboard.press("Escape"); a.p.keyboard.press("Control+b"); sem_janela(a); a.ir("Links"); a.p.keyboard.type("abc"); sem_janela(a); a.ir("Tarefas"); a.p.keyboard.type("abc"); sem_janela(a)

@teste("S1", "Assuntos: criar outro, filtrar, cor padrao e cinza de volta")
def _(a):
    a.guardar("Pia", gaveta="Casa"); a.ir("Tarefas"); a.novo_item("Tarefas"); a.p.fill("#eText", "Vacina da Luna"); a.p.click("#eAss [data-a=tagsMarca]"); a.p.fill("#pTag", "Cachorros"); a.p.press("#pTag", "Enter"); a.p.keyboard.press("Escape"); expect(a.p.locator("#eAss [data-t=cachorros]")).to_have_attribute("aria-pressed", "true"); a.p.click("#ePronto")
    assert cor_de(a, "#vista .todo:has-text('Pia') .pinta") == "rgb(236, 145, 71)"; a.filtra("cachorros"); a.tem("Vacina"); a.nao_tem("Pia"); a.novo_item("Tarefas"); expect(a.p.locator("#eAss [data-t=cachorros]")).to_have_attribute("aria-pressed", "true"); a.fechar(); a.p.locator("[data-a=tiraFiltro]:visible").click(); expect(a.p.locator("[data-a=tagsFiltra]:visible")).to_have_text("Todos os assuntos"); cor(a, "casa", "cinza"); a.recarregar(); a.ir("Tarefas"); assert cor_de(a, "#vista .todo:has-text('Pia') .pinta") == CINZA

@teste("S2", "Abas A fazer e Feito, e busca olha as duas")
def _(a):
    a.guardar("Pintar muro", gaveta="Casa"); a.guardar("Pintar porta", "Já fiz", "Casa"); a.vista.get_by_text("Não", exact=True).click(); expect(a.itens()).to_have_count(1); expect(a.vista.locator("[data-k=fazer]")).to_have_text("A fazer1"); a.feito(); expect(a.itens()).to_have_count(1); a.tem("Pintar porta"); a.buscar("pintar"); expect(a.itens()).to_have_count(2)

@teste("S3", "Voltar do celular com o painel de assunto aberto fecha so o painel", ("celular",))
def _(a): a.novo_item("Casa"); a.p.fill("#eText", "Fica"); a.p.click("#eAss [data-a=tagsMarca]"); a.p.go_back(); expect(a.p.locator("#tagPanel")).to_be_hidden(); expect(a.p.locator("#editor")).to_be_visible(); expect(a.p.locator("#eText")).to_have_value("Fica")

@teste("A9", "Compartilhar PDF: So guardar, um toque", ("celular",))
def _(a):
    compartilhar(a, texto="Segue a conta", arquivos=[PDF_ARQ]); expect(a.p.locator("#cSo")).to_have_text("Só guardar em Documentos"); a.p.click("#cSo"); expect(a.p.locator("#chegou")).to_be_hidden(); aviso(a, "Guardado em Documentos"); expect(a.p.locator("#titulo")).to_have_text("Início"); a.ir("Documentos"); a.itens().first.click(); expect(a.p.locator("#dObs")).to_have_value("Segue a conta"); a.recarregar(); expect(a.p.locator("#chegou")).to_be_hidden(); a.ir("Documentos"); expect(a.itens()).to_have_count(1)

@teste("A10", "Compartilhar foto e texto com So guardar", ("celular",))
def _(a):
    compartilhar(a, arquivos=[FOTO_ARQ]); expect(a.p.locator("#cSo")).to_have_text("Só guardar na Galeria"); a.p.click("#cSo"); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1); compartilhar(a, texto="Uma frase"); a.p.click("#cSo"); a.ir("Notas"); a.tem("Uma frase")

@teste("A8", "Compartilhar mostra so onde da para guardar", ("celular",))
def _(a): compartilhar(a, texto="Oficio"); expect(a.p.locator("#chegou .gavs button")).to_have_count(3); expect(a.p.locator("#chegou [data-g=Galeria]")).to_have_count(0)


# ---------------------------------------------------------------- motor
TIPOS = {".js": "text/javascript", ".webmanifest": "application/manifest+json", ".png": "image/png", ".woff2": "font/woff2"}


class Servidor(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        caminho = self.path.split("?")[0].strip("/"); arq = PAGINA.parent / caminho if caminho else PAGINA
        if caminho != "moldura" and not arq.is_file(): return self.send_error(404)
        c = b'<iframe sandbox="allow-scripts allow-same-origin allow-forms" src="/" style="width:100%;height:95vh"></iframe>' if caminho == "moldura" else arq.read_bytes()
        self.send_response(200); self.send_header("Content-Type", TIPOS.get(arq.suffix, "text/html; charset=utf-8")); self.end_headers(); self.wfile.write(c)
    def log_message(self, *_): pass


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url, saida = f"http://127.0.0.1:{srv.server_port}/", []
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        import contextlib
        @contextlib.contextmanager
        def novo(celular, erros=None):
            c = nav.new_context(viewport=dict(width=390, height=800) if celular else dict(width=1366, height=768), is_mobile=celular, has_touch=celular, locale="pt-BR", permissions=["clipboard-read", "clipboard-write"])
            c.route(re.compile("fonts.googleapis"), lambda r: r.abort()); p = c.new_page(); p.set_default_timeout(4000)
            if erros is not None: p.on("pageerror", lambda e: erros.append(str(e)))
            p.goto(url); p.wait_for_timeout(150); a = App(p, celular); a.novo = novo
            try: yield a
            finally: c.close()
        def rodar(n, nome, ap, f):
            erros, motivo = [], ""
            try:
                with novo(ap == "celular", erros) as a: f(a)
                if erros: motivo = "erro na pagina: " + erros[0]
            except Exception as e: motivo = str(e).strip()[:600]
            saida.append(dict(n=n, nome=nome, aparelho=ap, ok=not motivo, motivo=motivo)); print("passou" if not motivo else "FALHOU", ap.ljust(7), str(n).rjust(3), nome, ("\n    " + motivo.replace("\n", "\n    ")) if motivo else "")
        for n, nome, onde, f in TESTES:
            for ap in onde: rodar(n, nome, ap, f)
        nav.close()
        # Teste 3: fecha o navegador inteiro e abre de novo, com o mesmo perfil
        for ap in ("pc", "celular"):
            perfil, motivo = tempfile.mkdtemp(), ""
            op = dict(viewport=dict(width=390, height=800), is_mobile=True, has_touch=True) if ap == "celular" else dict(viewport=dict(width=1366, height=768))
            try:
                for volta in (1, 2):
                    c = pw.chromium.launch_persistent_context(perfil, **op); c.route(re.compile("fonts.googleapis"), lambda r: r.abort()); p = c.pages[0]; p.goto(url); a = App(p, ap == "celular")
                    if volta == 1: a.guardar("Fica guardada"); p.wait_for_timeout(300)
                    else: a.ir("Notas")
                    a.tem("Fica guardada"); c.close()
            except Exception as e: motivo = str(e)[:600]
            saida.append(dict(n=3, nome="Fechar e abrir o navegador", aparelho=ap, ok=not motivo, motivo=motivo)); print("passou" if not motivo else "FALHOU", ap.ljust(7), "  3 Fechar e abrir o navegador", motivo)
    ruins = [s for s in saida if not s["ok"]]; print(f"\n{len(saida) - len(ruins)} passaram, {len(ruins)} falharam")
    Path("resultado.json").write_text(json.dumps(saida, ensure_ascii=False, indent=1), "utf-8"); return bool(ruins)


if __name__ == "__main__": sys.exit(main())
