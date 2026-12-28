# Produteiros de Plantão — site

Site estático com as vagas do canal de vagas da comunidade, guias de carreira e notícias de produto.
Hospedado no GitHub Pages (grátis), atualizado por GitHub Actions.

## Como funciona

- `fetch_jobs.py` lê as últimas mensagens de `t.me/vagasproductmanager` e escreve `data/vagas.json`.
- `build.py` gera `public/` a partir de `config.json`, `data/vagas.json` e `content/guias/*.md`.
- `.github/workflows/build.yml` roda o fetch + build 5x por dia, no push e sob demanda, e publica no Pages.

## Regras de indexação

- Lista crua de vagas (`/vagas/`) é `noindex`: muda todo dia e repetiria o anúncio de outro site.
- Página de vaga só entra no índice (e no `sitemap.xml`) quando tem `blurb` nosso em `data/vagas.json`.
- Guias e páginas de cargo são o conteúdo que puxa busca. Cada guia tem `canonical` no próprio slug e link para os outros guias.

## Rodar local

```bash
python3 fetch_jobs.py   # opcional: atualiza as vagas
python3 build.py        # gera public/
python3 -m http.server -d public 8000
```

## Conteúdo

- `content/guias/*.md`: cabeçalho com `slug`, `title`, `meta description`, `H1`, seguido do texto em markdown.
- `content/guias/_meta.json`: quais cargos cada guia referencia.
- `content/noticias.json`: notícias do canal (título, url, fonte, data, resumo).
