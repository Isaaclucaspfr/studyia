# Imagem de prévia de link (Open Graph / Twitter Card)

| Arquivo | Uso |
|---|---|
| `studyia-og-1200x630.jpg` | `og:image` e `twitter:image` (tags no bloco `meta_social` do `templates/base.html`) |

## Origem

- Banner desenhado pelo grupo. Original **fora do repositório**:
  `~/Documents/projects/studyia-assets/og/studyIa-preview.png` (PNG, 1731×909, 1,6 MB,
  SHA-256 `f6ee93cc00f227b23288fcae7c4d4f24ad2135cbe62b6bc7465c179418a776d0`).
  Não é commitado.

## Otimização (20/12/2026)

- Redução para **1200×630** (mesma proporção do original, 1,904:1: sem corte), filtro Lanczos.
- Salvo em **JPEG progressivo, qualidade 86, sem subamostragem de cor (4:4:4)**, com Pillow 13
  num venv temporário fora do projeto (nenhuma dependência nova no repositório).
- Resultado: **121 KB** (SHA-256 `0d3e60d59f7e2504d299b42dc6e53ebd47c121ef5b8797364d260f2293f4d284`).
  Comparado em zoom 2× com a versão sem perda: sem diferença visível no texto ciano nem no brilho.
- PNG descartado: 726 KB otimizado e 474 KB com 256 cores (o brilho e a textura do fundo não
  comprimem bem em PNG), acima da meta de ~300 KB.

## Regras

- Tamanho **1200×630** (1,91:1), abaixo de ~300 KB (o WhatsApp não mostra imagens muito pesadas).
- **Área segura:** nada importante a menos de **60 px** das bordas (alguns apps cortam ou
  arredondam os cantos). Hoje o conteúdo mais perto da borda fica a ~78 px.
- **Trocar a imagem = nome de arquivo novo** (ex.: `studyia-og-1200x630-v2.jpg`) e atualizar o
  `base.html`: os apps guardam a prévia em cache pelo URL da imagem.
