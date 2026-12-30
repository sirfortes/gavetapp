"""Testador da Gaveta, versao alpha 0.5.

Abre a Gaveta num navegador de verdade (Chromium) e faz os testes da planilha,
clicando e digitando. Cada teste comeca com o app vazio, uma vez em tamanho de
PC e outra em tamanho de celular.

Instalar:  pip install playwright  &&  playwright install chromium
Rodar:     python testador_gaveta_alpha_0.5.py caminho/do/index.html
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
        if self.celular:
            if self.p.locator("#voltar").is_visible(): self.p.click("#voltar")
            if gaveta == "Inicio": return
        self.p.locator(f"[data-a=ir][data-g={gaveta}]:visible").first.click()

    def novo_item(self, gaveta="Notas"):
        """Toca no + e, se a tela perguntar, escolhe a gaveta."""
        self.p.locator("[data-a=mais]:visible").click()
        if self.p.locator("#escolher").is_visible(): self.p.locator(f"#escolher [data-g={gaveta}]").click()
        expect(self.p.locator("#editor")).to_be_visible()

    def arquivos(self, *arqs): self.p.set_input_files("#arquivos", [dict(name=n, mimeType=t, buffer=b) for n, t, b in arqs], timeout=20000)

    def guardar(self, texto="", botao="A fazer", gaveta="Notas", arqs=()):
        """+, gaveta, escreve, Pronto. Se saiu do Inicio, entra na gaveta para conferir."""
        no_inicio = self.p.locator("#titulo").inner_text() == "Início"
        self.novo_item(gaveta)
        if texto: self.p.fill("#eText", texto)
        if arqs: self.arquivos(*arqs); expect(self.p.locator(".anexo")).to_have_count(len(arqs))
        if botao == "Já fiz": self.p.click("[data-a=eFiz]")
        self.p.click("#ePronto"); expect(self.p.locator("#editor")).to_be_hidden()
        if no_inicio: self.ir(gaveta)

    def item(self, texto): return self.vista.locator("[data-a=abrir]", has_text=texto).first
    def abrir(self, texto): self.item(texto).click(); expect(self.p.locator("#editor")).to_be_visible()
    def fechar(self): self.p.click("[data-a=fechar]"); expect(self.p.locator("#editor")).to_be_hidden()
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
        for x in tags: self.p.fill("#eTag", x); self.p.press("#eTag", "Enter")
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
    a.guardar("Lista\npao\nleite"); a.abrir("Lista")
    expect(a.p.locator("#eText")).to_have_value("Lista"); expect(a.p.locator("#eBody")).to_have_value("pao\nleite")

@teste(5, "Salva sozinha")
def _(a):
    a.guardar("Nota"); a.abrir("Nota"); a.p.fill("#eBody", "texto novo"); a.fechar(); a.recarregar()
    a.abrir("Nota"); expect(a.p.locator("#eBody")).to_have_value("texto novo")

@teste(6, "Link abre em outra aba")
def _(a):
    a.guardar("Ver https://example.com/pagina?x=1"); a.abrir("Ver"); l = a.p.locator("#eLinks a")
    expect(l).to_have_attribute("href", "https://example.com/pagina?x=1"); expect(l).to_have_attribute("target", "_blank"); expect(l).to_have_css("color", "rgb(235, 180, 84)")

@teste(7, "Trocar de gaveta")
def _(a):
    a.guardar("Muda"); a.abrir("Muda"); a.p.select_option("#eGav", "Contatos"); a.fechar()
    a.ir("Notas"); a.nao_tem("Muda"); a.ir("Contatos"); a.tem("Muda")

@teste(8, "Apagar e desfazer, com anexo")
def _(a):
    a.guardar("Com foto", arqs=[FOTO_ARQ]); a.abrir("Com foto"); a.p.click("[data-a=apagar]"); a.nao_tem("Com foto")
    a.p.click("#toast button"); a.tem("Com foto"); a.recarregar(); a.abrir("Com foto"); foto_abre(a, "#eAnexos img")

@teste(9, "Casa: a fazer")
def _(a):
    a.guardar("Trocar torneira", gaveta="Casa"); expect(a.vista.locator(".todo")).to_contain_text("Trocar torneira"); a.ir("Inicio"); expect(a.vista.locator(".todo")).to_contain_text("Trocar torneira"); a.tem("Sem data")

@teste(10, "Carro: ja fiz")
def _(a):
    a.guardar("Troquei o oleo", "Já fiz", "Carro"); expect(a.vista.locator(".todo")).to_have_count(0); expect(a.item("Troquei o oleo")).to_contain_text("Hoje")

def feito(a):
    a.guardar("Limpar filtro", gaveta="Casa"); a.p.click("#vista .todo [data-a=feito]")

@teste(11, "Marcar como feito")
def _(a): feito(a); expect(a.vista.locator(".todo")).to_have_count(0); a.tem("Lembrar de novo?")

@teste(12, "Lembrar em 6 meses")
def _(a):
    feito(a); a.vista.get_by_text("Em 6 meses").click(); a.nao_tem("Lembrar de novo?")
    m = (HOJE.month + 5) % 12; nomes = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(); a.tem("lembrar em"); a.tem(nomes[m])

def lembrete(a):
    a.guardar("Revisao", gaveta="Carro"); a.abrir("Revisao"); a.lembrar(HOJE); a.fechar(); a.ir("Inicio")

@teste(13, "Lembrete de hoje no topo")
def _(a): lembrete(a); a.tem("Para hoje"); expect(a.vista.locator(".todo")).to_contain_text("Revisao")

@teste(14, "Adiar 7 dias")
def _(a):
    lembrete(a); a.p.click("#vista [data-a=adiar]"); a.nao_tem("Para hoje"); a.tem("Com data")
    d = HOJE + timedelta(7); a.calendario()
    if d.month != HOJE.month: a.p.locator("[data-a=mesDepois]:visible").click()
    a.p.locator(f"[data-d='{d:%Y-%m-%d}']:visible").click(); a.tem("Revisao")

@teste(15, "Tocar num dia do calendario")
def _(a):
    a.guardar("De ontem"); a.abrir("De ontem"); ontem = HOJE - timedelta(1); a.p.fill("#eDia", f"{ontem:%Y-%m-%d}"); a.fechar(); a.guardar("De hoje"); a.calendario()
    if ontem.month != HOJE.month: a.p.locator("[data-a=mesAntes]:visible").click()
    b = a.p.locator(f"[data-d='{ontem:%Y-%m-%d}']:visible"); expect(b).to_have_class(re.compile("tem")); b.click(); a.tem("De ontem"); a.nao_tem("De hoje")

@teste(16, "Trocar de mes")
def _(a):
    a.calendario(); t = a.p.locator("[data-a=mesHoje]:visible"); nome = t.inner_text(); a.p.locator("[data-a=mesDepois]:visible").click()
    expect(t).not_to_have_text(nome); t.click(); expect(t).to_have_text(nome)

@teste(17, "Contato separado sozinho")
def _(a):
    a.guardar("Ze eletricista 67 90000-0000 veio rapido", gaveta="Contatos"); a.abrir("Ze")
    for campo, valor in (("#eText", "Ze eletricista"), ("#eFone", "67 90000-0000"), ("#eBody", "veio rapido")): expect(a.p.locator(campo)).to_have_value(valor)

@teste(18, "Ligar ou copiar")
def _(a):
    a.guardar("Ze 67 90000-0000", gaveta="Contatos")
    if a.celular: expect(a.vista.get_by_text("Ligar")).to_have_attribute("href", "tel:67900000000")
    else: a.vista.get_by_text("Copiar").click(); expect(a.p.locator("#toast")).to_contain_text("Copiado"); assert a.p.evaluate("navigator.clipboard.readText()") == "67 90000-0000"

@teste(19, "Busca sem acento")
def _(a): a.guardar("Trocar lâmpada"); a.guardar("Outra"); a.ir("Inicio"); a.buscar("lampada"); a.tem("lâmpada"); a.nao_tem("Outra")

@teste(20, "Busca por telefone e arquivo")
def _(a):
    a.guardar("Ze 67 98888-1234", gaveta="Contatos"); a.ir("Inicio"); a.guardar("Documento", arqs=[NOTA_ARQ]); a.ir("Inicio")
    a.buscar("888812"); a.tem("Ze"); a.nao_tem("Documento"); a.buscar("relatorio"); a.tem("Documento"); a.nao_tem("Ze")

def foto_abre(a, sel):
    expect(a.p.locator(sel)).to_have_attribute("src", re.compile("^blob:")); a.p.wait_for_function("s => document.querySelector(s).naturalWidth > 0", arg=sel, timeout=3000)

@teste(21, "Foto pelo clipe")
def _(a): a.guardar("Festa", arqs=[FOTO_ARQ]); foto_abre(a, "#vista .mini"); a.abrir("Festa"); foto_abre(a, "#eAnexos img")

SOLTA = """([tipo, alvo]) => { const d = new DataTransfer(); d.items.add(new File(['abc'], 'print.png', {type:'image/png'}));
 const e = tipo === 'paste' ? new ClipboardEvent('paste', {clipboardData:d, bubbles:true, cancelable:true}) : new DragEvent(tipo, {dataTransfer:d, bubbles:true, cancelable:true});
 document.querySelector(alvo).dispatchEvent(e); }"""

@teste(22, "Colar print", ("pc",))
def _(a): a.p.evaluate(SOLTA, ["paste", "#vista"]); expect(a.p.locator(".anexo")).to_contain_text("print.png"); a.p.click("#ePronto"); a.ir("Notas"); a.tem("print.png")

@teste(23, "Arrastar arquivo", ("pc",))
def _(a):
    a.p.evaluate(SOLTA, ["dragover", "#vista"]); expect(a.p.locator("#solte")).to_be_visible(); a.p.evaluate(SOLTA, ["drop", "#vista"])
    expect(a.p.locator("#solte")).to_be_hidden(); expect(a.p.locator(".anexo")).to_contain_text("print.png"); a.p.click("#ePronto"); a.recarregar(); a.ir("Notas"); a.tem("print.png")

@teste(24, "Baixar anexo")
def _(a):
    a.guardar("Doc", arqs=[NOTA_ARQ]); a.abrir("Doc"); arq, nome = a.baixar(lambda: a.p.click("[data-a=baixar]")); assert nome == "relatorio.txt" and arq.read_bytes() == NOTA_ARQ[2]

def transfer(a): a.guardar(gaveta="Transfer", arqs=[NOTA_ARQ]); a.tem("relatorio.txt")

@teste(25, "Transfer fica separado")
def _(a):
    transfer(a); a.tem("some em 7 dias"); a.ir("Inicio"); a.nao_tem("relatorio.txt"); expect(a.calendario().locator(".tem")).to_have_count(0)

@teste(26, "Guardar do Transfer")
def _(a): transfer(a); a.p.locator("#vista [data-a=deVez]").click(); a.nao_tem("relatorio.txt"); a.ir("Notas"); a.tem("relatorio.txt")

@teste(27, "Transfer some em 7 dias (adiantando o relogio)")
def _(a):
    transfer(a); a.p.wait_for_timeout(300); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=6, hours=23)); a.p.reload(); a.ir("Transfer"); a.tem("relatorio.txt")
    a.p.clock.set_fixed_time(datetime.now() + timedelta(days=7, minutes=5)); a.p.reload(); a.p.wait_for_timeout(300); a.ir("Inicio"); a.ir("Transfer"); a.nao_tem("relatorio.txt")

@teste(28, "Trabalho virou tag: dados da 0.4 no banco passam para Notas")
def _(a):
    a.guardar("Comum"); a.p.evaluate("""() => new Promise((ok, erro) => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { const t = r.result.transaction('itens', 'readwrite');
      t.objectStore('itens').put({id: 'velho', d: 'Trabalho', text: 'Oficio antigo', body: '', phone: '', date: '2026-12-01', todo: false, remind: '', files: [], created: 1, updated: 1, exp: 0}); t.oncomplete = () => { r.result.close(); ok(); }; t.onerror = erro; }; })""")
    a.recarregar(); a.ir("Notas"); a.tem("Oficio antigo"); a.tem("#trabalho"); a.vista.locator("[data-a=filtra]", has_text="trabalho").click(); a.nao_tem("Comum"); expect(a.itens()).to_have_count(1)
    assert a.p.evaluate("""() => new Promise(ok => { const r = indexedDB.open('gaveta'); r.onsuccess = () => { r.result.transaction('itens').objectStore('itens').get('velho').onsuccess = e => { r.result.close(); ok(e.target.result.d + ' ' + e.target.result.tags); }; }; })""") == "Notas trabalho"

@teste(29, "Trabalho virou tag: backup da 0.4")
def _(a):
    r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text(json.dumps(dict(app="gaveta", v=1, itens=[dict(id="t1", d="Trabalho", text="Reuniao", date="2026-12-01", created=1, updated=1)], arquivos=[]))); a.restaurar(r); a.ir("Notas"); a.tem("Reuniao"); a.tem("#trabalho")
    for g in ("Trabalho",): expect(a.p.locator(f"[data-g={g}]")).to_have_count(0)
    expect(a.p.get_by_text("Modo trabalho")).to_have_count(0)

def povoar(a):
    a.guardar("Com foto", arqs=[FOTO_ARQ]); a.guardar("Outra nota"); a.ir("Inicio"); a.guardar("Reparo", gaveta="Casa"); a.ir("Inicio")

@teste(30, "Backup e restaurar sem repetir")
def _(a):
    povoar(a); b = a.backup(); a.ir("Notas"); a.abrir("Com foto"); a.p.click("[data-a=apagar]"); a.nao_tem("Com foto"); a.restaurar(b); a.tem("Com foto"); expect(a.itens()).to_have_count(2); foto_abre(a, "#vista .mini")

@teste(31, "Backup do PC no celular", ("celular",))
def _(a):
    with a.novo(False) as pc: povoar(pc); b = json.loads(pc.backup().read_text("utf-8"))
    arq = Path(tempfile.mkdtemp()) / "b.json"; arq.write_text(json.dumps(b), "utf-8"); a.restaurar(arq); a.tem("Reparo"); a.ir("Notas"); a.tem("Outra nota"); expect(a.itens()).to_have_count(2); foto_abre(a, "#vista .mini")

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
    a.guardar("Nota"); a.abrir("Nota"); a.p.fill("#eBody", "digitei e sai"); a.p.reload(); a.p.wait_for_timeout(300); a.ir("Notas"); a.abrir("Nota"); expect(a.p.locator("#eBody")).to_have_value("digitei e sai")

@teste("X3", "Arquivo que nao e backup")
def _(a):
    a.guardar("Fica"); r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text('{"oi":1}'); a.restaurar(r); expect(a.p.locator("#toast")).to_contain_text("não é um backup"); a.p.click("[data-a=fechaOp]"); a.tem("Fica")

@teste("X4", "Arquivo acima de 25 MB")
def _(a): a.novo_item(); a.arquivos(("grande.bin", "application/octet-stream", b"0" * (26 * 1048576))); expect(a.p.locator("#toast")).to_contain_text("25 MB"); expect(a.p.locator(".anexo")).to_have_count(0)

@teste("X5", "Duas abas abertas", ("pc",))
def _(a):
    b = App(a.p.context.new_page(), False); b.p.goto(a.p.url); b.ir("Notas"); a.guardar("Da primeira"); b.tem("Da primeira"); b.guardar("Da segunda"); a.tem("Da segunda"); a.recarregar(); a.tem("Da primeira"); a.tem("Da segunda")

@teste("X6", "Botao voltar com uma nota aberta", ("celular",))
def _(a): a.guardar("Nota"); a.ir("Notas"); a.abrir("Nota"); a.p.go_back(); expect(a.p.locator("#editor")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Notas")

@teste("X7", "Voltar depois de fechar a nota pela seta", ("celular",))
def _(a):
    a.guardar("Nota"); a.ir("Notas"); a.abrir("Nota"); a.fechar(); a.p.go_back(); a.p.wait_for_timeout(300); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("X8", "Contato sem telefone")
def _(a): a.guardar("Oficina do bairro", gaveta="Contatos"); a.tem("Oficina do bairro")

@teste("X9", "Item novo fechado sem escrever nao guarda nada")
def _(a): a.novo_item(); a.p.click("#ePronto"); a.ir("Notas"); expect(a.itens()).to_have_count(0); a.recarregar(); expect(a.itens()).to_have_count(0)

@teste("X10", "Item novo sobrevive a recarregar no meio da escrita")
def _(a): a.novo_item("Casa"); a.p.fill("#eText", "ainda escrevendo"); a.p.reload(); a.tem("ainda escrevendo"); a.recarregar(); expect(a.itens()).to_have_count(1)

@teste("X11", "300 itens continuam rapidos")
def _(a):
    itens = [dict(id=f"i{n}", d="Notas", text=f"Nota {n}", body="texto", date=f"{HOJE - timedelta(n // 5):%Y-%m-%d}", created=n, updated=n) for n in range(300)]
    r = Path(tempfile.mkdtemp()) / "x.json"; r.write_text(json.dumps(dict(app="gaveta", v=1, itens=itens, arquivos=[]))); a.restaurar(r); expect(a.p.locator("#toast")).to_contain_text("300")
    ms = a.p.evaluate("""async () => { const b = document.querySelector('#busca'), t = performance.now(); b.value = 'nota 299'; b.dispatchEvent(new Event('input')); document.body.offsetHeight; return performance.now() - t }"""); assert ms < 200, f"busca levou {ms:.0f} ms"

@teste("X12", "Dentro de uma moldura restrita, como no Claude")
def _(a):
    url = a.p.url; a.p.goto(url.split("#")[0] + "moldura"); f = a.p.frame_locator("iframe"); f.locator("[data-a=mais]:visible").click(); f.locator("#escolher [data-g=Casa]").click(); f.locator("#eText").fill("Na moldura"); f.locator("#ePronto").click(); expect(f.locator("#vista")).to_contain_text("Na moldura")
    a.p.reload(); expect(f.locator("#vista")).to_contain_text("Na moldura"); expect(f.locator("#aviso")).to_be_hidden()


@teste("X13", "Marcar como feito dentro da nota aberta")
def _(a):
    a.guardar("Pintar", gaveta="Casa"); a.abrir("Pintar"); a.p.click("[data-a=eFiz]"); a.fechar(); a.tem("Lembrar de novo?"); expect(a.vista.locator(".todo")).to_have_count(0); expect(a.p.locator("#titulo")).to_have_text("Casa")
    a.p.wait_for_timeout(600); assert a.p.url.endswith("#casa"), a.p.url

@teste("X14", "Marcar ja fiz sem querer e voltar mantem o lembrete")
def _(a):
    a.guardar("Pintar", gaveta="Casa"); a.abrir("Pintar"); d = HOJE + timedelta(20); a.lembrar(d); a.p.click("[data-a=eFiz]"); a.p.click("[data-a=eFazer]"); expect(a.p.locator("#eLemb")).to_have_value(f"{d:%Y-%m-%d}"); a.fechar(); a.nao_tem("Lembrar de novo?"); expect(a.vista.locator(".todo")).to_have_count(1)

@teste("X15", "Colar varias linhas no titulo separa titulo e texto")
def _(a): a.novo_item(); a.p.fill("#eText", "Lista\nA\nB"); expect(a.p.locator("#eText")).to_have_value("Lista"); expect(a.p.locator("#eBody")).to_have_value("A\nB")

@teste("X16", "Fechar uma nota e trocar de gaveta na mesma hora")
def _(a):
    a.guardar("Um"); a.abrir("Um"); a.p.evaluate("document.querySelector('[data-a=fechar]').click(); document.querySelector('[data-a=ir][data-g=Carro]').click()")
    a.p.wait_for_timeout(600); expect(a.p.locator("#titulo")).to_have_text("Carro"); assert a.p.url.endswith("#carro"), a.p.url


# ---------------------------------------------------------------- Inicio (novo na 0.4)
@teste("I1", "Ordem: para hoje, com data, sem data")
def _(a):
    for nome, dias in (("Sem prazo", None), ("Mes que vem", 30), ("Vencido", 0), ("Semana que vem", 7)):
        a.guardar(nome, gaveta="Casa")
        if dias is not None: a.abrir(nome); a.lembrar(HOJE + timedelta(dias)); a.fechar()
    a.ir("Inicio"); a.tem("Sem prazo"); assert [x.split("\n")[0] for x in a.itens().all_inner_texts()] == ["Vencido", "Semana que vem", "Mes que vem", "Sem prazo"]

@teste("I2", "Marcar como feito sem sair do Inicio")
def _(a):
    a.guardar("Trocar torneira", gaveta="Casa"); a.ir("Inicio"); a.p.click("#vista [data-a=feito]"); expect(a.p.locator("#tiles" if a.celular else "#nav [data-g=Inicio][aria-current]")).to_be_visible(); a.tem("Lembrar de novo?")
    a.vista.get_by_text("Em 1 ano").click(); a.nao_tem("Trocar torneira"); a.ir("Casa"); a.tem("Trocar torneira"); a.tem(str(HOJE.year + 1))

@teste("I3", "Lembrete de algo ja feito volta no dia, e fazer de novo guarda os dois registros")
def _(a):
    a.novo_item("Carro"); a.p.fill("#eText", "Troca de oleo"); a.p.click("[data-a=eFiz]"); a.p.click("#ePronto"); a.vista.get_by_text("Em 6 meses").click(); a.p.wait_for_timeout(300); a.p.clock.set_fixed_time(datetime.now() + timedelta(days=190)); a.p.reload(); a.ir("Inicio"); a.tem("Troca de oleo"); a.tem("fazer de novo")
    a.p.click("#vista [data-a=deNovo]"); a.vista.get_by_text("Não", exact=True).click(); a.nao_tem("Troca de oleo"); a.ir("Carro"); expect(a.itens()).to_have_count(2)

@teste("I4", "Dentro da gaveta, o + abre direto nela")
def _(a): a.ir("Contatos"); a.p.locator("[data-a=mais]:visible").click(); expect(a.p.locator("#escolher")).to_be_hidden(); expect(a.p.locator("#eGav")).to_have_value("Contatos"); expect(a.p.locator("#eText")).to_be_focused()

@teste("I5", "Calendario: abrir pelo icone e voltar", ("celular",))
def _(a): a.calendario(); expect(a.p.locator("#titulo")).to_have_text("Calendário"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início"); expect(a.p.locator("#agenda")).to_be_visible()

@teste("I6", "Colar texto solto abre uma nota nova", ("pc",))
def _(a):
    a.p.evaluate("() => { const d = new DataTransfer(); d.setData('text/plain', 'Colado\\nresto'); document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }")
    expect(a.p.locator("#eText")).to_have_value("Colado"); a.p.click("#ePronto"); a.ir("Notas"); a.tem("resto")

@teste("I7", "Apagar item novo ainda vazio")
def _(a): a.novo_item(); a.p.click("[data-a=apagar]"); expect(a.p.locator("#editor")).to_be_hidden(); a.ir("Notas"); expect(a.itens()).to_have_count(0)

# ---------------------------------------------------------------- novidades da 0.5
@teste("T1", "Tags: criar, filtrar e mostrar tudo de novo")
def _(a):
    a.guardar("Sem tag"); a.novo_item(); a.p.fill("#eText", "Pao"); a.por_tag("Receitas", "#cozinha"); a.p.click("#ePronto"); a.ir("Notas"); a.tem("#receitas"); a.tem("#cozinha")
    f = a.vista.locator("[data-a=filtra]", has_text="receitas"); f.click(); a.nao_tem("Sem tag"); a.tem("Pao"); f.click(); a.tem("Sem tag"); a.recarregar(); a.tem("#receitas")

@teste("T2", "Tags: nota nova dentro do filtro ja nasce com a tag")
def _(a):
    a.novo_item(); a.p.fill("#eText", "Um"); a.por_tag("jogos"); a.p.click("#ePronto"); a.ir("Notas"); a.vista.locator("[data-a=filtra]").click(); a.novo_item(); expect(a.p.locator("#eTagsL")).to_contain_text("jogos"); a.p.fill("#eText", "Dois"); a.p.click("#ePronto"); expect(a.itens()).to_have_count(2)

@teste("T3", "Tags: sugestao, repetida e sem acento")
def _(a):
    a.novo_item(); a.p.fill("#eText", "Um"); a.por_tag("música"); a.p.click("#ePronto"); a.ir("Notas"); a.novo_item(); a.p.fill("#eText", "Dois"); a.p.focus("#eTag"); a.p.locator("#eSug button", has_text="música").click(); a.por_tag("MUSICA", "musica"); expect(a.p.locator("#eTagsL button")).to_have_count(1)
    a.p.click("#ePronto"); expect(a.vista.locator("[data-a=filtra]")).to_have_count(1); expect(a.vista.locator("[data-a=filtra]")).to_contain_text("2")

@teste("T4", "Tags: digitada sem Enter tambem vale, e tirar a ultima some com ela")
def _(a):
    a.guardar("Nota"); a.abrir("Nota"); a.p.fill("#eTag", "viagem"); a.fechar(); a.tem("#viagem"); a.recarregar(); a.ir("Notas"); a.abrir("Nota"); a.p.click("#eTagsL button"); a.fechar(); expect(a.vista.locator("[data-a=filtra]")).to_have_count(0); a.recarregar(); a.ir("Notas"); a.nao_tem("#viagem")

@teste("T5", "Tags: busca e backup")
def _(a):
    a.novo_item(); a.p.fill("#eText", "Praia"); a.por_tag("viagem"); a.p.click("#ePronto"); a.guardar("Outra"); a.ir("Inicio"); a.buscar("#viagem"); a.tem("Praia"); a.nao_tem("Outra"); a.p.click("#lupa"); b = a.backup(); a.opcoes(); a.p.click("#limpar"); a.p.click("#limpar"); a.restaurar(b); a.ir("Notas"); a.tem("#viagem")

@teste("T6", "Tags so aparecem em Notas")
def _(a): a.novo_item("Casa"); expect(a.p.locator("#eTags")).to_be_hidden(); a.p.select_option("#eGav", "Notas"); expect(a.p.locator("#eTags")).to_be_visible()

FOTO2, FOTO3 = ("b.png", "image/png", FOTO), ("c.png", "image/png", FOTO)
@teste("G1", "Galeria junta fotos de todas as gavetas, menos Transfer")
def _(a):
    a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ, NOTA_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2, FOTO3]); a.ir("Inicio"); a.guardar(gaveta="Transfer", arqs=[FOTO_ARQ]); a.ir("Galeria")
    expect(a.vista.locator("[data-a=verFoto]")).to_have_count(3); a.p.wait_for_function("[...document.querySelectorAll('.fotos img')].every(i => i.naturalWidth > 0)", timeout=4000); a.ir("Transfer"); a.p.locator("#vista [data-a=deVez]").click(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(4)

@teste("G2", "Galeria: abrir, passar e ir ate o item")
def _(a):
    a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").first.click(); expect(a.p.locator("#fConta")).to_have_text("1 de 2"); expect(a.p.locator("#fDe")).to_contain_text("Festa"); expect(a.p.locator("#fAntes")).to_be_hidden()
    a.p.click("#fDepois"); expect(a.p.locator("#fDe")).to_contain_text("Geladeira"); a.p.click("#fDe"); expect(a.p.locator("#foto")).to_be_hidden(); expect(a.p.locator("#eText")).to_have_value("Geladeira"); a.fechar(); expect(a.p.locator("#titulo")).to_have_text("Galeria")
    a.p.wait_for_timeout(500); assert a.p.url.endswith("#galeria"), a.p.url

@teste("G3", "Galeria: + guarda fotos em Notas")
def _(a):
    a.ir("Galeria"); a.tem("Nenhuma foto ainda")
    with a.p.expect_file_chooser() as c: a.p.locator("[data-a=mais]:visible").click()
    c.value.set_files([dict(name=n, mimeType=t, buffer=b) for n, t, b in (FOTO_ARQ, FOTO2)]); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2); a.ir("Notas"); expect(a.itens()).to_have_count(1); a.recarregar(); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(2)

@teste("G4", "Galeria: apagar o item tira a foto, e baixar funciona")
def _(a):
    a.guardar("Festa", arqs=[FOTO_ARQ]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").click(); arq, nome = a.baixar(lambda: a.p.click("#fBaixar")); assert nome == FOTO_ARQ[0] and arq.read_bytes() == FOTO; a.p.click("[data-a=fFecha]"); a.ir("Notas"); a.abrir("Festa"); a.p.click("[data-a=apagar]"); a.ir("Galeria"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(0)

@teste("G5", "Galeria: voltar do celular fecha a foto", ("celular",))
def _(a): a.guardar("Festa", arqs=[FOTO_ARQ]); a.ir("Galeria"); a.vista.locator("[data-a=verFoto]").click(); a.p.go_back(); expect(a.p.locator("#foto")).to_be_hidden(); expect(a.p.locator("#titulo")).to_have_text("Galeria"); a.p.go_back(); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("G6", "Galeria: busca pelo nome do item")
def _(a): a.guardar("Geladeira", gaveta="Casa", arqs=[FOTO_ARQ]); a.ir("Inicio"); a.guardar("Festa", arqs=[FOTO2]); a.ir("Galeria"); a.buscar("gelad"); expect(a.vista.locator("[data-a=verFoto]")).to_have_count(1)

@teste("P1", "Menu do Novo abre grudado no botao, com teclado", ("pc",))
def _(a):
    a.p.click("#novo"); b, m = a.p.locator("#novo").bounding_box(), a.p.locator("#escolher").bounding_box(); assert abs(m["x"] - b["x"]) < 2 and 0 < m["y"] - b["y"] - b["height"] < 12, (b, m)
    a.p.keyboard.press("ArrowDown"); a.p.keyboard.press("Enter"); expect(a.p.locator("#eGav")).to_have_value("Carro"); a.fechar(); a.p.click("#novo"); a.p.keyboard.press("Escape"); expect(a.p.locator("#escolher")).to_be_hidden(); a.p.click("#novo"); a.p.mouse.click(b["x"] + 20, b["y"] + 20); expect(a.p.locator("#escolher")).to_be_hidden()

@teste("P2", "Lupa: abre, fecha e atalho /", ("pc",))
def _(a):
    a.guardar("Nota"); b = a.p.locator("#busca"); expect(b).to_be_hidden(); a.p.click("#lupa"); expect(b).to_be_focused(); a.p.keyboard.press("Escape"); expect(b).to_be_hidden(); a.p.keyboard.press("/"); expect(b).to_be_focused(); expect(b).to_have_value(""); a.item("Nota").click(); expect(a.p.locator("#editor")).to_be_visible(); expect(b).to_be_hidden()
    a.p.focus("#eBody"); a.p.keyboard.type("1/2"); expect(a.p.locator("#eBody")).to_have_value("1/2"); a.fechar(); a.p.keyboard.press("/"); a.p.keyboard.type("nota"); a.p.locator("#titulo").click(); expect(b).to_be_visible()

@teste("L1", "Todas as telas usam a largura inteira, sem barra de lado", ("pc",))
def _(a):
    a.guardar("Um nome de nota bem comprido para testar a quebra de linha em telas estreitas"); a.ir("Inicio"); a.guardar("Reparo", gaveta="Casa")
    for larg, alt in ((320, 640), (360, 740), (600, 800), (768, 1024), (844, 390), (1000, 700), (1080, 1920), (1279, 800), (1366, 768), (1920, 1080), (3440, 1440)):
        a.p.set_viewport_size(dict(width=larg, height=alt))
        for g in ("Inicio", "Casa", "Contatos", "Notas", "Galeria", "Transfer"):
            a.p.evaluate("g => { location.hash = g.toLowerCase() }", g); a.p.wait_for_timeout(60); m = a.p.evaluate("""() => { const e = document.documentElement, f = [...document.querySelectorAll('#lado, #meio, #direita')].filter(x => x.offsetWidth).map(x => x.getBoundingClientRect()); return [e.scrollWidth, Math.min(...f.map(x => x.left)), innerWidth - Math.max(...f.map(x => x.right))] }""")
            assert m[0] <= larg and m[1] <= 24 and m[2] <= 24, (larg, g, m)

@teste("L2", "Monitor em pe: calendario vai para o icone", ("pc",))
def _(a): a.p.set_viewport_size(dict(width=1080, height=1920)); expect(a.p.locator("#direita")).to_be_hidden(); a.p.click("#agenda"); expect(a.p.locator("#vista .cal")).to_be_visible(); a.p.set_viewport_size(dict(width=1600, height=900)); expect(a.p.locator("#calPC .cal")).to_be_visible(); expect(a.p.locator("#titulo")).to_have_text("Início")

@teste("L3", "Texto do lembrete em Casa")
def _(a):
    a.guardar("Hoje", gaveta="Casa"); a.abrir("Hoje"); a.lembrar(HOJE); a.fechar(); expect(a.item("Hoje")).to_contain_text("Para hoje"); a.abrir("Hoje"); a.lembrar(HOJE - timedelta(2)); a.fechar(); expect(a.item("Hoje")).to_contain_text("Era para"); a.nao_tem("Lembrar em")

# ---------------------------------------------------------------- app instalado
def pronto(a): a.p.evaluate("navigator.serviceWorker.ready.then(() => new Promise(r => navigator.serviceWorker.controller ? r() : navigator.serviceWorker.addEventListener('controllerchange', r)))")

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
    v = [re.search(r"VERSAO = '([^']+)'", (PAGINA.parent / n).read_text("utf-8")).group(1) for n in ("index.html", "sw.js")]; assert v[0] == v[1], v

@teste("A4", "Compartilhar foto: um toque para guardar", ("celular",))
def _(a):
    compartilhar(a, arquivos=[FOTO_ARQ]); expect(a.p.locator("#chegou")).to_be_visible(); a.p.locator("#chegou [data-g=Notas]").click(); expect(a.p.locator("#chegou")).to_be_hidden()
    a.tem("foto da festa.png"); foto_abre(a, "#vista .mini"); a.recarregar(); expect(a.p.locator("#chegou")).to_be_hidden(); expect(a.itens()).to_have_count(1); foto_abre(a, "#vista .mini")

@teste("A5", "Compartilhar link com titulo", ("celular",))
def _(a):
    compartilhar(a, "Receita de pao", "https://example.com/pao"); expect(a.p.locator("#cTexto")).to_have_value("Receita de pao\nhttps://example.com/pao"); a.p.locator("#chegou [data-g=Notas]").click()
    a.abrir("Receita de pao"); expect(a.p.locator("#eLinks a")).to_have_attribute("href", "https://example.com/pao")

@teste("A6", "Compartilhar para Carro, ja fiz", ("celular",))
def _(a):
    compartilhar(a, texto="Nota do oleo", arquivos=[FOTO_ARQ, NOTA_ARQ]); a.p.locator("#chegou [data-g=Carro]").click(); a.p.get_by_text("Carro: já fiz").click(); a.ir("Carro"); expect(a.vista.locator(".todo")).to_have_count(0)
    a.abrir("Nota do oleo"); expect(a.p.locator(".anexo")).to_have_count(2)

@teste("A7", "Desistir de compartilhar nao guarda nada", ("celular",))
def _(a): compartilhar(a, texto="Nao quero"); a.p.click("[data-a=cSair]"); a.nao_tem("Nao quero"); a.recarregar(); expect(a.p.locator("#chegou")).to_be_hidden(); a.nao_tem("Nao quero")

@teste("A8", "Compartilhar mostra so onde da para guardar", ("celular",))
def _(a): compartilhar(a, texto="Oficio"); expect(a.p.locator("#chegou .gavs button")).to_have_count(5); expect(a.p.locator("#chegou [data-g=Galeria]")).to_have_count(0)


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
