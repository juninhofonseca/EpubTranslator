# EpubTranslator

Ferramenta de linha de comando em Python que traduz arquivos **EPUB** (EPUB 2 e
EPUB 3, sem DRM) preservando toda a **estrutura, formatação, imagens, índice e
metadados** do livro original. O provedor padrão é o **Ollama** (local e grátis);
a arquitetura permite trocar para **DeepSeek** e outros serviços compatíveis
apenas mudando `base_url`/`modelo`/`chave`.

## Recursos

- Lê `META-INF/container.xml`, OPF, spine e índice (`nav.xhtml`/`toc.ncx`), respeitando a ordem da spine.
- Traduz apenas texto visível (parágrafos, títulos, listas, legendas, notas) e, opcionalmente, o `alt` de imagens (`--translate-alt`) e o título (`--translate-title`).
- **Não** traduz: tags, atributos, CSS, JavaScript, blocos `<code>`/`<pre>`, nomes de arquivo, IDs, URLs e trechos com `translate="no"`.
- Preserva a marcação inline (`<em>`, `<strong>`, `<a>`, `<span>`, `<i>`, `<ruby>`…), substituindo-a por marcadores numerados que são restaurados após a tradução.
- Atualiza `dc:language` no OPF para o idioma de destino e traduz o índice junto com o texto.
- Copia byte a byte imagens, fontes, CSS e demais recursos.
- Convenções do português do Brasil: aspas “ ” em citações, travessão (—) em diálogos, datas/números no padrão brasileiro e “you” → “você” por padrão.
- **Dry-run**: conta segmentos/caracteres e estima tokens e custo **sem chamar a API**.
- **Modo bilíngue** opcional (original seguido da tradução).
- **Glossário** em CSV para manter nomes próprios e termos técnicos consistentes.
- **Cache em SQLite** com **retomada**: uma execução interrompida continua de onde parou sem repetir traduções.
- Lotes por tokens, concorrência configurável, retry com backoff em erros 429/5xx, e validação do EPUB de saída.

## Requisitos

- **Python 3.11+**
- **Ollama** instalado e rodando, com um modelo local baixado (ex.: `qwen3.5:4b`).

## Instalação

```bash
# clone o repositório e entre na pasta
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -e ".[dev]"   # instala o CLI e as dependências de desenvolvimento
```

## Configurando o Ollama

```bash
ollama pull qwen3.5:4b     # baixa o modelo (ou use outro da sua preferência)
```

O modelo padrão é `qwen3.5:4b`, configurável via `--model` ou pela variável
`OLLAMA_MODEL` no `.env`. O endereço do Ollama vem de `OLLAMA_HOST` (padrão
`http://localhost:11434`); valores sem esquema e o endereço de bind `0.0.0.0`
são normalizados automaticamente para `http://127.0.0.1:11434`.

## Uso

```bash
epub-translate livro.epub \
  --from en --to pt-BR \
  --provider ollama --model qwen3.5:4b \
  --glossary glossario.csv \
  --output livro_pt-BR.epub
```

Exemplo mínimo (traduz usando o Ollama e o modelo padrão):

```bash
epub-translate livro.epub --to pt-BR
```

### Flags

| Flag | Descrição |
| --- | --- |
| `--from LANG` | Idioma de origem (padrão: `dc:language` do OPF, senão `en`) |
| `--to LANG` | Idioma de destino (padrão: `pt-BR`) |
| `--provider NAME` | `ollama` (padrão), `google`, `deepseek` ou `openai` |
| `--model NAME` | Modelo (padrão depende do provedor) |
| `--reasoning on\|off` | Modo de raciocínio (padrão: `off`) |
| `--dry-run` | Conta segmentos e estima tokens/custo sem chamar a API |
| `--bilingual` | Original seguido da tradução em cada parágrafo |
| `--resume` | Continua usando o cache existente |
| `--concurrency N` | Concorrência de lotes (padrão: 3) |
| `--batch-tokens N` | Tokens por lote (padrão: 2000) |
| `--max-retries N` | Tentativas por lote (padrão: 3) |
| `--retry-delay S` | Espera base entre tentativas em segundos |
| `--request-delay S` | Pausa entre requisições ao provedor, em segundos (evita rate-limit) |
| `--translate-title` | Traduz também o título do livro (dc:title) |
| `--translate-alt` | Traduz também o `alt` das imagens |
| `--no-cache` | Desabilita o cache |
| `--verbose`, `-v` | Saída detalhada |
| `--log-file PATH` | Grava o log em um arquivo |
| `--output PATH`, `-o` | Arquivo de saída (padrão: `<nome>_pt-BR.epub`) |
| `--glossary PATH` | CSV de glossário |
| `--report-format json\|md` | Formato do relatório (padrão: `json`) |

## Provedores

O núcleo de tradução usa um único backend **compatível com OpenAI** (Chat
Completions). Os provedores derivam dele:

| Provedor | `base_url` | Chave | Observação |
| --- | --- | --- | --- |
| `ollama` | `http://localhost:11434/v1` | nenhuma | local, grátis (padrão) |
| `google` | `translate.googleapis.com` | nenhuma | grátis, online, sem LLM |
| `deepseek` | `https://api.deepseek.com` | `DEEPSEEK_API_KEY` | pago |
| `openai` | `https://api.openai.com/v1` | `OPENAI_API_KEY` | pago |

### Google Translate (gratuito, online, sem LLM)

Usa o endpoint gratuito do Google Translate (`client=gtx`), **sem chave e sem
custo**, mas requer internet. Como ele não segue instruções de preservar
marcadores, a marcação inline (itálico, negrito, links) é preservada
traduzindo-se apenas os trechos de texto entre tags e remontando o resultado.

```bash
epub-translate livro.epub --to pt-BR --provider google
```

Observações:

- O endpoint gratuito é **não oficial** e pode estar sujeito a limites de uso;
  o código faz retry com backoff em 429/5xx.
- Para livros grandes, use `--request-delay 1.0` (pausa de 1s entre requisições)
  e, se ainda houver falhas por limite, rode de novo com `--resume` — o cache
  pula o que já foi traduzido.
- O glossário não é aplicado (é um recurso de prompt dos provedores LLM).
- O `--model` é ignorado (o Google não tem seleção de modelo).

### DeepSeek (para uso futuro)

- **Endpoint**: `https://api.deepseek.com` (OpenAI) / `https://api.deepseek.com/anthropic` (Anthropic).
- **Modelos atuais**: `deepseek-v4-pro` e `deepseek-flash`. Os nomes legados
  `deepseek-chat`/`deepseek-reasoner` são descontinuados em 24/07/2026.
- **Raciocínio**: o “thinking mode” fica ligado por padrão na DeepSeek. Para
  tradução em lote, usamos **não‑thinking** (`--reasoning off`), que oferece a
  melhor relação qualidade/custo/tempo — a cadeia de raciocínio é cobrada como
  token de saída e não agrega qualidade a segmentos curtos. Quando `--reasoning on`,
  o provedor envia `thinking: enabled` via `extra_body`.
- **Modelo padrão**: `deepseek-v4-pro` (configurável). Na inicialização, o modelo
  é validado via `GET /models`, com erro claro se não existir.

## Glossário

Arquivo CSV com cabeçalho `termo_original,traducao,observacao`:

```csv
termo_original,traducao,observacao
Alice,Alice,nome próprio
Wonderland,País das Maravilhas,lugar
```

O glossário entra no prompt e sua **versão** (hash) entra na chave do cache, ou
seja, mudar o glossário invalida as traduções em cache. Veja
[`examples/glossario_exemplo.csv`](examples/glossario_exemplo.csv).

## Cache e retomada

- O cache fica em `<pasta_do_livro>/.epub-translate/cache.sqlite`.
- A chave é um hash de: texto original + idiomas + provedor + modelo + versão do
  prompt + versão do glossário.
- Se a execução for interrompida, basta rodar de novo: os segmentos já traduzidos
  vêm do cache (sem chamadas à API). O `--resume` sinaliza explicitamente essa
  intenção; na prática, a retomada é automática via cache.

## Relatório e resumo

Ao final, a ferramenta imprime um resumo (capítulos, segmentos traduzidos, do
cache, falhas, tempo e tokens) e grava um relatório ao lado da saída
(`<saida>.report.json` ou `.md`) com as falhas por capítulo/segmento/motivo.
Falhas em segmentos individuais **não abortam** o livro: o trecho original é
mantido e a falha registrada.

## Arquitetura

```
src/epub_translate/
  cli.py            # argparse, progresso (rich), resumo
  config.py         # Config e valores padrão
  epub_reader.py    # container.xml → OPF → manifest/spine/nav/ncx
  epub_writer.py    # remonta o zip preservando bytes originais
  html_segments.py  # extração/reinserção de texto e marcadores inline
  translator.py     # lotes, concorrência, retry, cache, fallback
  cache.py          # SQLite (traduções + progresso)
  glossary.py       # CSV de glossário
  report.py         # relatório de falhas
  pipeline.py       # orquestração (ler → traduzir → escrever → validar)
  providers/        # base, openai_compat, ollama, deepseek, factory
```

## Decisões de design

- **`zipfile` + `lxml`** em vez de `ebooklib`: copiamos tudo byte a byte e só
  reescrevemos XHTML/OPF/nav traduzidos, garantindo round‑trip equivalente.
- **Marcadores inline** `[[0]]`/`[[/0]]` substituem tags antes de ir à API e são
  restaurados depois; se algum marcador faltar na resposta, o original é mantido
  e registrado.
- **“you” → “você”** por padrão (registro neutro).
- **Lotes ~2000 tokens** por capítulo, com concorrência 3 e retry com backoff
  para 429/5xx (o SDK da OpenAI já faz backoff; o tradutor adiciona mais uma
  camada e cai para tradução segmento a segmento em último caso).
- **Modelo padrão**: `qwen3.5:4b` (Ollama), trocável por `--model`.
- Limitação conhecida: texto solto diretamente sob `<body>` fora de um elemento
  de bloco (raro em EPUBs válidos) não é capturado como segmento.

## Testes

```bash
pytest          # 70 testes, todos com mock (nenhuma chamada real à API)
ruff check .    # lint
ruff format .   # formatação
```

## Exemplo comprovado

```bash
# gera um EPUB de exemplo (se ainda não existir)
python examples/make_sample.py

# traduz para pt-BR usando o Ollama
epub-translate examples/livro_teste.epub \
  --to pt-BR --provider ollama --model qwen3.5:4b \
  --glossary examples/glossario_exemplo.csv \
  --output examples/livro_teste_pt-BR.epub
```
