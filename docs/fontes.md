# Registro de fontes

Fatos verificados em 2026-11-13. Cada item cita a evidência (relatório em `docs/profiling/`
ou teste em `tests/`). Atualize este arquivo quando uma fonte mudar.

## PSR / SISSER (MAPA) — alvo

| Item | Valor |
|---|---|
| Catálogo | `https://dados.agricultura.gov.br/dataset/sisser3` (API CKAN `package_show?id=sisser3`) |
| Recursos | CSV + XLSX: "PSR - 2006 a 2015", "PSR - 2016 a 2024", "PSR - 2025"; dicionário em PDF (2022) |
| Atualização | dataset modificado em 2025-09-03; periodicidade declarada: anual |
| Formato | `;` como separador, decimal com vírgula, CRLF, nulos como `-` ou vazio, 38 colunas iguais nos 3 arquivos |
| Volume | 617.683 + 1.048.565 + 46.137 linhas (ver problema 1) |

**Peculiaridades e problemas**

1. **Suspeita de truncamento em 2016–2024: investigada e descartada.** A suspeita veio das
   1.048.565 linhas, perto do limite do Excel (1.048.575 linhas de dados). A investigação:
   - O arquivo termina com quebra de linha e o último registro está completo. Uma conclusão
     anterior em contrário foi erro de leitura: a linha tinha sido cortada na exibição.
   - Os três arquivos passam na leitura em modo estrito.
   - O arquivo está ordenado por seguradora, e a última, "Too Seguros", também é a última
     em ordem alfabética nos outros dois arquivos.
   - As contagens de 2021 (209.199) e 2023 (102.811) ficam cerca de 4% abaixo dos números
     divulgados pelo MAPA na imprensa (217.934 e ~107 mil). A diferença é uniforme e
     compatível com cancelamentos ou com "contratadas × subvencionadas".
   - Conclusão: sem evidência de perda material. Fica registrado como risco residual baixo.
2. **Encoding misto.** O arquivo é Latin-1 com trechos em UTF-8 (texto duplamente codificado,
   ex.: "JOÃƒO") e bytes de controle C1. O leitor latin-1 do DuckDB recusa o arquivo. Solução:
   transcodificação Latin-1 → UTF-8 byte a byte, sem perda (`psr.transcode_latin1_to_utf8`).
   O mojibake aparece só em `NM_SEGURADO` (PII, descartada).
3. **2006–2015 sem vigência e sem classificação.** Em 100% das linhas, `DT_INICIO_VIGENCIA` e
   `DT_FIM_VIGENCIA` são 22 ou 23/07/2016 (data de carga, não de vigência) e
   `NM_CLASSIF_PRODUTO` = `-`. Há mais 517 linhas com essas datas em 2016–2024.
4. **Sem coluna de status ou cancelamento.** O dicionário descreve "apólices recepcionadas"
   que receberam subvenção. Cancelamentos não são identificáveis diretamente.
5. **Sinistro em três estados:** `VALOR_INDENIZAÇÃO = '-'` (sem aviso de sinistro, 78%),
   `'0'` com evento preenchido (sinistro avisado e não indenizado, 111 mil) e `> 0` (indenizado).
6. **`EVENTO_PREPONDERANTE` com espaço à esquerda** (`' SECA'`); 16 categorias.
7. **Indenização > importância segurada** em 1.085 apólices (razão máxima de 29×).
8. **Geocódigo inválido** (`-`) em cerca de 580 apólices do Sul (455 no escopo do MVP).
   Todo geocódigo válido do escopo existe na base do IBGE (teste `relationships`).
9. **PII:** `NM_SEGURADO`, `NR_DOCUMENTO_SEGURADO` (mascarado) e coordenadas do imóvel.
10. **Duplicata exata:** 1 `ID_PROPOSTA` repetido (linha idêntica). `ID_PROPOSTA` é a chave
    candidata depois da deduplicação.
11. **WAF:** o portal bloqueia o User-Agent padrão de clientes HTTP. Usamos um UA genérico.
12. **`NivelDeCobertura` fora de (0, 1]** em cerca de 4 mil apólices do escopo (0, 900, 200,
    1,43...), sem padrão que permita corrigir. Na Silver vira NULL com flag.
13. **`PE_TAXA` > 1** em 149 apólices (59 no escopo): prêmio maior que a IS. Teste com severidade `warn`.
14. **O dicionário (2022)** descreve uma divisão de arquivos (2006–2016 / 2017–2021) que não
    bate com a atual e não informa unidades (área, produtividade).

## MDCR / SICOR (BCB) — exposição

| Item | Valor |
|---|---|
| Catálogo | `https://dadosabertos.bcb.gov.br/dataset/matrizdadoscreditorural` |
| Endpoint | `https://olinda.bcb.gov.br/olinda/servico/SICOR/versao/v2/odata/CusteioMunicipioProduto` |
| Atualização | há dados de 06/2026 |
| Colunas | 16 (ver `$metadata`); valor e área como Edm.Decimal, o resto como Edm.String |
| Grão | as 14 colunas de dimensão identificam a linha (PR/2023: 51.900 linhas e 51.900 chaves) |

**Peculiaridades e problemas**

0. **Mapeamento `cdEstado`:** PR = 19, SC = 25, RS = 24. Confirmado na carga, porque cada
   partição valida o prefixo do `codIbge`.
1. **`$skip` não funciona** (HTTP 500). Ingestão particionada por `cdEstado × AnoEmissao`, uma
   requisição por partição. Uma partição que encher o `$top` é tratada como erro.
2. **Intermitência:** a mesma consulta alterna entre sucesso (leva segundos) e HTTP 500
   instantâneo. Solução: retry curto e insistente.
3. **`+` na query vira literal** (HTTP 400). Espaços precisam ir como `%20`.
4. **`$format=json` falha** para alguns conjuntos de linhas. Usamos `text/csv`.
5. **`cdEstado` é código BCB** (19 = PR), não IBGE. A UF sai do prefixo de `codIbge`.
6. **Não há contagem de contratos** neste recurso (`CusteioRegiaoUFProduto` tem `QtdCusteio`).
7. **Milho não separa 1ª e 2ª safra** (`cdProduto` 5080). A safra precisa ser inferida pelo mês.
8. **Operações de cooperativa** (ex.: cdProduto 0841, "aquisição de insumos para fornecimento
   aos cooperados") não são custeio de lavoura e precisam ser excluídas.
9. **Códigos sem descrição na API:** `cdTipoSeguro`, `cdPrograma`, `cdModalidade`,
   `cdFonteRecurso`, `Atividade`. É preciso uma tabela de domínio oficial antes de usá-los.
10. `nomeProduto` vem com aspas embutidas (`"SOJA"`).

## IPCA (SGS 433, BCB) — deflator

- `https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json&dataInicial=...&dataFinal=...`
- Variação mensal em %, **decimal com ponto** (ao contrário das demais fontes), datas `dd/mm/aaaa`.
- 262 meses de 2005-01 a 2026-10. O IPCA de um mês sai por volta do dia 10 do mês seguinte.

## IBGE Localidades — municípios

- `https://servicodados.ibge.gov.br/api/v1/localidades/estados/{41|42|43}/municipios`
- 399 (PR) + 295 (SC) + 497 (RS) = 1.191 municípios, todos com micro e mesorregião.
