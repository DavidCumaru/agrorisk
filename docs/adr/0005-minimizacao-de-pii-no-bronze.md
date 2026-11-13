# ADR 0005 — Minimização de PII na entrada do Bronze

**Status:** aceito (2026-11-13)

## Contexto
O CSV público do PSR traz nome do segurado, CPF/CNPJ parcialmente mascarado (`***12345678`)
e coordenadas do imóvel com precisão de segundos. O dado é público, mas o projeto não precisa
de nenhum deles para medir risco por município, e a LGPD pede minimização (art. 6º, III).
O princípio "Bronze como veio" esbarra nisso.

## Decisão
Na gravação do Bronze (`pipelines.psr_bronze_select`):
- **descartar** `NM_SEGURADO`, os segundos de latitude e longitude e as coordenadas decimais completas;
- **pseudonimizar** o documento: `sha256(sal || documento)`, com o sal em `AGRORISK_PII_SALT`
  (só no `.env`, nunca versionado). Sem sal, a ingestão falha. O hash serve para contar
  produtores distintos e medir concentração;
- **truncar** as coordenadas decimais em 2 casas (~1 km), suficiente para checar o município.

O CSV original fica só em `data/raw/`, local e fora do Git, para auditoria.

## Consequências
- (+) Nada que identifique pessoas chega ao warehouse, às fixtures do CI ou ao BI.
- (+) O "como veio" vale para todos os campos de negócio; a exceção é explícita e testada
  (`test_psr_bronze_select_removes_pii_and_keeps_business_fields`).
- (−) Trocar o sal muda todos os hashes: o sal é parte do estado do ambiente.
- (−) O hash de um documento já mascarado pode juntar produtores diferentes com os mesmos
  dígitos visíveis. Contagens de produtores são, portanto, aproximadas.
