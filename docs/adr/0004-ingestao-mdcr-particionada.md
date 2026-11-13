# ADR 0004 — Ingestão da MDCR particionada por UF × ano, sem `$skip`

**Status:** aceito (2026-11-13)

## Contexto
Testes A/B contra a API Olinda: `$skip` falhou em todas as tentativas (HTTP 500) e as mesmas
consultas sem `$skip` passaram. O serviço também é intermitente: a falha volta em ~0,1 s e a
mesma consulta passa na tentativa seguinte. Uma partição UF × ano (PR/2023) tem cerca de
52 mil linhas e cabe numa resposta.

## Decisão
- Uma requisição por partição `cdEstado × AnoEmissao`, com `$top` = 200.000.
- Se a resposta encher o `$top`, lança `PartitionTooLargeError`. Nunca se aceita silenciosamente
  um resultado possivelmente truncado. A partição deve então ser subdividida (por mês).
- Retry com espera exponencial curta (2 s → 60 s, 10 tentativas).
- Reconciliação na Silver: soma de `VlCusteio` por UF × produto × mês contra o recurso
  `CusteioRegiaoUFProduto`.

## Consequências
- 3 UFs × 14 anos = 42 requisições para a carga completa. Backfill = reprocessar partições.
- Se o BCB corrigir o `$skip`, a paginação pode voltar, mas a checagem de truncamento continua.
