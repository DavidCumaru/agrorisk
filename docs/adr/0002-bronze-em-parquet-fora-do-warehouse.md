# ADR 0002 — Bronze em Parquet no disco; o dbt é o único escritor do warehouse

**Status:** aceito (2026-11-13)

## Contexto
O DuckDB aceita um único processo escritor. As DAGs de ingestão rodam em paralelo e precisam
ser idempotentes e reprocessáveis (backfill).

## Decisão
- A ingestão escreve **Parquet** em `data/bronze/<fonte>/<partição>/`, com colunas técnicas
  `_source`, `_source_url`, `_extracted_at` e `_file_sha256`, todos os campos de negócio como
  texto "como veio". Reprocessar uma partição a sobrescreve (idempotência por partição).
- O arquivo original (CSV/PDF) fica em `data/raw/` para auditoria.
- O dbt expõe o Bronze como **views** sobre os Parquet e materializa Silver e Gold.

## Consequências
- (+) Sem disputa de lock entre DAGs; backfill = reescrever partições.
- (+) O mesmo Bronze serve ao Snowflake (stage externo) sem mudar a ingestão.
- (−) Tipagem só na Silver: erros de formato aparecem no dbt, não na ingestão. Isso é
  intencional, porque lá eles ficam testados e documentados.
