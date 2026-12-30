# Gaveta

> 🚧 **Projeto em estágio inicial (early stage).** Versão atual: **alpha 0.11**. Telas, funções e formato dos dados ainda podem mudar, e pode haver erros. Não deixe aqui a única cópia de nada importante: faça backup.

Um lugar só para jogar qualquer coisa (texto, foto, link, arquivo) e achar depois. É um bloco de notas com regras, feito para substituir o grupo do WhatsApp comigo mesmo.

**Abrir:** https://sirfortes.github.io/gavetapp/

## O que já funciona

- **Início:** o que é para hoje e o que atrasou. No PC, começar a digitar ou colar algo abre uma janelinha para guardar como nota, tarefa ou link
- **Botão +:** escolhe a gaveta e já abre o item para escrever
- **Jogou, guardou:** arraste, cole ou compartilhe um arquivo e ele vai sozinho para o lugar certo, sem abrir nada
- **Lixeira:** guarda por 30 dias o que for apagado
- Calendário e busca em todas as gavetas
- **Tarefas:** o que está por fazer e o que já foi feito, por assunto (Casa, Carro ou outro), com lembrete dentro do app
- **Notas:** lista e nota lado a lado no PC, com tags, texto formatado, listas de marcar e imagens no meio do texto. Salvam sozinhas e aceitam atalhos do Markdown
- **Galeria:** todas as fotos guardadas, venham de qual gaveta vierem
- **Documentos:** PDF, Word, planilha e outros arquivos soltos, com tags, para baixar quando precisar (imagem vai sempre para a Galeria)
- **Visualização e ordem:** Documentos em blocos, ícones ou lista, Galeria com fotos grandes, pequenas ou lista, e ordem por nome, data e hora, tipo, tamanho ou tag
- **Tags:** em Notas, Documentos e fotos soltas, cada uma com uma bolinha da cor que você escolher
- **Links:** endereços úteis com nome e tags. Um link colado, arrastado ou compartilhado vai sozinho para lá
- Tela que se adapta do celular ao monitor grande
- Fotos e arquivos anexados, de até 25 MB cada
- Instalação no celular, uso sem internet e botão Compartilhar do Android
- Backup e restauração por arquivo

## O que ainda não funciona

- **Sincronização:** cada aparelho tem os seus próprios dados
- **Transfer:** a ponte entre PC e celular ainda é só um ensaio, nada é enviado
- **Notificação:** o lembrete só aparece ao abrir o app

O próximo passo é usar o Google Drive para o Transfer e, depois, para sincronizar o resto.

## Onde ficam os dados

Não há servidor nem conta. Notas e anexos ficam só no navegador de cada aparelho, e nada do que se guarda vem para este repositório. Limpar os dados do navegador apaga tudo.

Para levar os itens a outro aparelho, use **Backup e opções**: baixe o backup em um e restaure no outro.

## Instalar no celular

Abra o endereço acima no Chrome do Android e, no menu do navegador, escolha a opção de instalar ou adicionar à tela inicial. No Firefox, o Compartilhar não funciona.

## Arquivos

| Arquivo | O que é |
| --- | --- |
| `index.html` | O app inteiro: telas, visual e código |
| `sw.js` | Faz abrir sem internet e recebe o Compartilhar do Android |
| `manifest.webmanifest` | Nome, ícone e cores do app instalado |
| `editor/` | Editor das notas. `fonte.js` é o código e `editor.js` é o arquivo pronto, com [Tiptap](https://tiptap.dev) dentro (licença MIT) |
| `icones/` | Ícones do app |
| `fonte/` | Fonte Hanken Grotesk, com licença OFL |
| `testador/` | Testes automáticos, em Python com Playwright |

## Lançar uma versão

1. Mudar `VERSAO` em `index.html` e em `sw.js`, o `?v=` do `editor.js` no `index.html` e a versão deste README.
2. Se mexer em `editor/fonte.js`, gerar o `editor.js` de novo: `cd editor && npm install && npm run monta`.
3. Rodar o testador:

```
pip install playwright
playwright install chromium
python testador/testador_gaveta_alpha_0.11.py index.html
```
