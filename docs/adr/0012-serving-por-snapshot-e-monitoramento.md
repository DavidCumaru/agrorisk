# ADR 0012 — Serving por snapshot versionado e monitoramento sem rótulo

**Status:** aceito (2026-11-13)

## Contexto
A Fase 6 expõe o risco da carteira para dois públicos: sistemas (API) e pessoas (dashboard
para analistas de crédito e a diretoria de riscos). Três restrições:

1. O DuckDB não aceita um processo escrevendo enquanto outro tem o arquivo aberto. O `dbt
   build` é o único escritor; uma API com conexão aberta travaria a transformação.
2. Um número citado num comitê de crédito precisa ser rastreável até a versão do modelo e
   dos dados.
3. O desempenho real do modelo só é observável 12+ meses depois da colheita (ADR 0010,
   maturidade dos sinistros). O monitoramento não pode depender só do rótulo.

## Decisão

### Serving
- **Snapshot versionado, não leitura do banco.** A DAG `score_risco` termina publicando
  `data/serving/v=<timestamp>/` (Parquet das tabelas servidas, malha simplificada, relatório
  de monitoramento e `manifest.json` com modelo, safra e contagens). O arquivo `ATUAL` aponta
  a versão servida e é trocado com `os.replace` (atômico): quem lê vê um snapshot inteiro.
- **Quality gate antes da troca:** 4 cenários por município × cultura, sem duplicatas, uma
  safra, taxas em [0, 1], exposição do Sul igual à soma municipal. Se falhar, a task falha e
  a versão anterior continua no ar. As 3 últimas versões ficam guardadas: rollback = escrever
  um id antigo em `ATUAL`.
- **Uma camada de acesso para os dois consumidores** (`servico.repositorio`). API e dashboard
  chamam as mesmas funções, inclusive a avaliação de operação: os números não divergem. O
  repositório recarrega sozinho quando o ponteiro muda (sem reiniciar serviço).
- **Rastreabilidade:** toda resposta da API leva `X-AgroRisk-Snapshot`; o dashboard mostra o
  snapshot e o modelo no cabeçalho.
- **Imagem própria para API e dashboard**, sem dbt, LightGBM ou MLflow (só leem Parquet),
  com usuário sem privilégios e o snapshot montado somente leitura.
- **Autenticação mínima:** chave em `X-API-Key` quando `AGRORISK_API_KEY` está definida
  (`/saude` fica aberta para health check). Suficiente para uso interno; em produção, ficaria
  atrás do gateway/SSO da instituição.
- **Faixa de risco de uma operação:** percentis 50/80/95 da taxa esperada no cenário base
  entre os municípios com crédito da mesma cultura. É parâmetro de negócio, a calibrar com o
  comitê de crédito; está em `servico/config.py`.

### Monitoramento (`ml.monitoramento`, a cada scoring)
| Sinal | O que mede | Limiar |
|---|---|---|
| Frescor | idade da última carga de cada fonte Bronze | SLA = cadência da DAG + folga; 2× = alerta |
| Deriva (PSI) | features pré-plantio da safra de referência vs 3 últimas safras de treino | 0,10 / 0,25 **e** acima do P90 típico da feature |
| Domínio | previsões no teto de 100% | 0,5% / 2% |
| Estabilidade | perda esperada do Sul vs snapshot em produção | 25% / 50% (só com mesmo modelo e safra) |
| Backtest | razão prevista/observada e Gini nas safras maduras pós-treino | razão fora de [0,5; 2] |

- **Referência recente, não o treino inteiro.** Contra 2006–2023, as features de histórico
  "derivavam" por construção (em 2006 quase não havia histórico): 8 alertas permanentes.
- **Limiar empírico por feature.** Mesmo contra 2021–2023, o histórico da UF tem PSI ~1 a 3
  todo ano (são ~20 valores por safra, que mudam de nível a cada safra ruim). O P90 do PSI
  "safra t vs as 3 anteriores" dentro do treino separa o normal do anormal. Resultado na
  safra 2025: 1 alerta (tendência de rendimento) e 1 atenção, em vez de 8 alertas.
- **Alerta não bloqueia a publicação.** Deriva é informação para o analista; vai para o
  webhook e para a aba "Modelo e dados". O que bloqueia é o quality gate do snapshot.

## Consequências
- (+) Transformação e serving não disputam o banco; publicar e reverter são operações de
  arquivo, testáveis sem infraestrutura.
- (+) O primeiro alerta real é informativo: a tendência de rendimento de 10 anos virou
  negativa (70% dos municípios no milho 1ª safra em 2025, contra 14% em 2021), após as secas
  de 2019–2023 e as enchentes de 2024. O modelo foi treinado quase só em anos de tendência
  positiva.
- (+) O backtest diz quando poderá rodar: a safra 2024/25 precisa de uma base do PSR com
  corte a partir de 2026-07-05; a base atual é de agosto de 2025.
- (−) O snapshot é uma cópia: entre o fim do dbt e a publicação há minutos de defasagem.
  Aceitável para um produto de frequência mensal.
- (−) Os artefatos do monitoramento não chegam ao MLflow quando a DAG roda no container (o
  experimento foi criado no host, com caminho do Windows). As métricas chegam; o relatório
  fica em `data/monitoramento/`. Em produção, um servidor MLflow com proxy de artefatos
  resolve.
- (−) A recarga automática lê um arquivo pequeno a cada requisição; com tráfego alto, caberia
  um intervalo mínimo entre verificações.
