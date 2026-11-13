# ADR 0001 — DuckDB como warehouse local, Snowflake como perfil alternativo

**Status:** aceito (2026-11-13)

## Contexto
O projeto roda num notebook com 16 GB de RAM e o Airflow em Docker. O volume esperado é de
poucos GB (PSR ~2 milhões de apólices, MDCR ~10⁵–10⁶ linhas/ano no Sul, clima agregado por
município). As vagas-alvo pedem Snowflake.

## Decisão
DuckDB (arquivo único) + `dbt-duckdb` no desenvolvimento e no CI (`:memory:`). Um target
`snowflake` no mesmo `profiles.yml` demonstra a portabilidade na Fase 3.

## Consequências
- (+) Zero infraestrutura e custo; o CI roda em segundos; o SQL analítico é colunar e rápido.
- (+) Lê Parquet direto, o que viabiliza o Bronze fora do banco (ADR 0002).
- (−) Um único escritor por arquivo: o Airflow não pode ter duas tasks escrevendo no DuckDB ao
  mesmo tempo, e o dbt no host e no container não podem rodar juntos.
- (−) Diferenças de dialeto com o Snowflake: evitar funções exclusivas do DuckDB nos modelos
  ou isolá-las em macros com `adapter.dispatch`.
