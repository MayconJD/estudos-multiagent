# Resultados

Tudo o que foi gerado pelas execuções do projeto fica nesta pasta. Comece pelos
**insights**.

| Arquivo | O que é |
|---|---|
| [`insights.md`](insights.md) | **Análise consolidada**: linha do tempo, ajuste no `dev`, estimativa × custo real, resultado principal e o que os erros ensinam |
| [`report.md`](report.md) | Relatório gerado por `triage report`: tabela completa de métricas (média ± desvio), gráficos e lista de execuções |
| [`pareto.png`](pareto.png) | Acerto × custo por chamado, com a fronteira de Pareto |
| [`cost_latency.png`](cost_latency.png) | Custo do lote e latência p50/p95 por configuração |
| [`confusion.png`](confusion.png) | Matriz de confusão de prioridade da melhor configuração |
| [`eval_test.json`](eval_test.json) | Dados brutos da avaliação final: métricas e metadados de cada execução e o agregado |
| [`eval_dev.json`](eval_dev.json) | Última rodada de ajuste no `dev` (rodada 4 em `insights.md`) |
| [`execucoes/`](execucoes/) | Uma pasta por execução real (ver abaixo) |

## `execucoes/`

Cada pasta se chama `<timestamp UTC>_<configuração>_<split>[_r<repetição>]` e contém:

| Arquivo | Conteúdo |
|---|---|
| `meta.json` | modelos, split, horário de início e fim, tarifa, fonte dos preços, commit, contagem de dados pessoais mascarados |
| `traces.jsonl` | uma linha por chamada ao modelo: agente, modelo, chamado, tokens (com e sem cache), latência, custo, tarifa, tentativas e erro |
| `routing.jsonl` | só na assimétrica: decisão de roteamento por chamado (escalou?, regras disparadas, motivo, confiança, modelo usado) |
| `results.jsonl` | triagem final por chamado |
| `metrics.json` | métricas calculadas da execução |

Execuções versionadas (todas reais, em 19/12/2026, tarifa fora de pico):

- `20261219T204646Z_asymmetric_dev`: teste de fumaça, 5 chamados.
- `*_dev_r1` (12 pastas): as 4 rodadas de ajuste no `dev`, 3 configurações cada.
- `*_test_r1`…`r3` (9 pastas): a avaliação final.

## Como regenerar

```bash
uv run triage eval --split test --repeats 3   # chama a API real (custo ~US$ 0,27)
uv run triage report                          # recria report.md e os gráficos
```

Execuções novas também são gravadas em `execucoes/`. O `.gitignore` versiona só as reais
de `dev` e `test`.

## Arquivos `*_mock*`

Com `--mock`, o pipeline grava `report_mock.md`, `eval_test_mock.json` e gráficos com
sufixo `_mock`. Eles vêm do **MockLlm**, não são resultados e ficam fora do git.
