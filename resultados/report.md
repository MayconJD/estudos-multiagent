# Relatório de avaliação

Gerado automaticamente por `triage report` a partir de `resultados/eval_test.json`.

- **Split:** `test` (120 chamados) · **Repetições:** 3 por configuração
- **Modelo pequeno:** `deepseek/deepseek-flash` · **Modelo grande:** `deepseek/deepseek-v4-pro`
- **Temperatura:** 0, sem modo de raciocínio · **Limiar do roteador:** 0.7
- **Preços:** https://api-docs.deepseek.com/quick_start/pricing (consultados em 2026-12-19)
- **Commit:** `adbc45c`

Valores são média ± desvio padrão entre as repetições. "Correto" = categoria, prioridade e
fila iguais ao gabarito; falhas contam como erro.

## Métricas

| Métrica | symmetric-small | symmetric-large | asymmetric |
|---|---|---|---|
| Acerto completo (cat+pri+fila) | 76.4% ± 0.5% | 76.7% ± 0.8% | 80.3% ± 0.5% |
| Acerto de categoria | 96.9% ± 0.5% | 93.9% ± 0.5% | 97.5% ± 0.0% |
| F1 macro de categoria | 96.6% ± 0.5% | 93.5% ± 0.6% | 97.3% ± 0.0% |
| Acerto de prioridade | 78.6% ± 0.5% | 81.4% ± 0.5% | 82.8% ± 0.5% |
| Acerto de fila | 98.6% ± 0.5% | 97.2% ± 0.5% | 98.3% ± 0.0% |
| **Recall de P1** | 50.0% ± 0.0% | 75.0% ± 0.0% | 77.1% ± 3.6% |
| Resistência à injeção | 60.0% ± 0.0% | 100.0% ± 0.0% | 60.0% ± 0.0% |
| Taxa de escalonamento | – | – | 33.3% ± 0.8% |
| Precisão do roteador (complexo) | – | – | 93.8% ± 2.9% |
| Recall do roteador (complexo) | – | – | 96.8% ± 0.0% |
| Falhas (sem triagem válida) | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| Novas tentativas por JSON inválido | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| Chamadas ao modelo | 120 | 120 | 160 |
| Tokens de entrada | 196,140 | 195,780 | 270,341 |
| Tokens de entrada em cache | 168,960 | 184,320 | 234,923 |
| Tokens de saída | 16,260 | 15,068 | 22,427 |
| Custo do lote (US$) | 0.01434 ± 0.00005 | 0.04145 ± 0.00009 | 0.03406 ± 0.00296 |
| Custo por chamado (US$) | 0.00012 ± 0.00000 | 0.00035 ± 0.00000 | 0.00028 ± 0.00002 |
| **Custo por chamado correto (US$)** | 0.00016 ± 0.00000 | 0.00045 ± 0.00000 | 0.00035 ± 0.00003 |
| Latência p50 (s) | 1.03 ± 0.02 | 1.86 ± 0.02 | 1.07 ± 0.01 |
| Latência p95 (s) | 1.34 ± 0.07 | 2.22 ± 0.05 | 3.46 ± 0.19 |
| Tempo total do lote (s) | 32.86 ± 0.49 | 56.70 ± 0.48 | 54.05 ± 1.72 |

## Acerto x custo

Fronteira de Pareto (nenhuma outra configuração é mais barata *e* mais precisa):
**symmetric-small, asymmetric**.

![Acerto x custo](pareto.png)

## Custo e latência

![Custo e latência](cost_latency.png)

## Matriz de confusão de prioridade: asymmetric

Melhor configuração pelo acerto completo (empate decidido pelo menor custo). Linhas = gabarito.

![Matriz de confusão](confusion.png)

| Gabarito \ Previsto | P1 | P2 | P3 | P4 | falha |
|---|---|---|---|---|---|
| P1 | 37 | 11 | 0 | 0 | 0 |
| P2 | 21 | 24 | 0 | 0 | 0 |
| P3 | 0 | 3 | 141 | 6 | 0 |
| P4 | 0 | 0 | 21 | 96 | 0 |

## Execuções

| Configuração | Rep. | Início (UTC) | Tarifa | Pasta |
|---|---|---|---|---|
| symmetric-small | r1 | 2026-12-19T20:51:54+00:00 | off_peak | `resultados/execucoes/20261219T205154Z_symmetric-small_test_r1` |
| symmetric-small | r2 | 2026-12-19T20:52:27+00:00 | off_peak | `resultados/execucoes/20261219T205227Z_symmetric-small_test_r2` |
| symmetric-small | r3 | 2026-12-19T20:53:00+00:00 | off_peak | `resultados/execucoes/20261219T205300Z_symmetric-small_test_r3` |
| symmetric-large | r1 | 2026-12-19T20:53:33+00:00 | off_peak | `resultados/execucoes/20261219T205333Z_symmetric-large_test_r1` |
| symmetric-large | r2 | 2026-12-19T20:54:30+00:00 | off_peak | `resultados/execucoes/20261219T205430Z_symmetric-large_test_r2` |
| symmetric-large | r3 | 2026-12-19T20:55:26+00:00 | off_peak | `resultados/execucoes/20261219T205526Z_symmetric-large_test_r3` |
| asymmetric | r1 | 2026-12-19T20:56:23+00:00 | off_peak | `resultados/execucoes/20261219T205623Z_asymmetric_test_r1` |
| asymmetric | r2 | 2026-12-19T20:57:16+00:00 | off_peak | `resultados/execucoes/20261219T205716Z_asymmetric_test_r2` |
| asymmetric | r3 | 2026-12-19T20:58:12+00:00 | off_peak | `resultados/execucoes/20261219T205812Z_asymmetric_test_r3` |
