# Insights do projeto

Análise consolidada de todas as execuções **reais** feitas em 19/12/2026 contra a API da
DeepSeek. Cada número aqui pode ser recalculado a partir dos arquivos em
[`execucoes/`](execucoes/). As execuções simuladas (MockLlm) não entram nesta análise.

- **Modelos:** `deepseek-flash` (DeepSeek-V4.1-Flash-1214) como pequeno e `deepseek-v4-pro`
  (DeepSeek-V4-Pro-0813) como grande. Temperatura 0, modo de raciocínio desligado.
- **Tarifa:** fora de pico em todas as execuções (sábado). Preços em
  [`../config/pricing.yaml`](../config/pricing.yaml).
- **Custo total gasto no projeto:** US$ 0,38 (teste de fumaça, 4 rodadas de ajuste no `dev`
  e avaliação completa no `test`).

---

## 1. Linha do tempo das execuções

| Etapa | Quando (UTC) | O que rodou | Custo |
|---|---|---|---|
| Teste de fumaça | 20:46 | assimétrica, 5 chamados do `dev` | US$ 0,0039 |
| Ajuste no `dev` (4 rodadas) | 20:47–20:51 | 3 configurações × 30 chamados por rodada | US$ 0,1071 |
| Estimativa de custo | 20:51 | `triage estimate`, calibrada pelo teste de fumaça | – |
| Avaliação final no `test` | 20:51–20:59 | 3 configurações × 3 repetições × 120 chamados | US$ 0,2695 |

## 2. Teste de fumaça

Cinco chamados do `dev` na arquitetura assimétrica
([`execucoes/20261219T204646Z_asymmetric_dev/`](execucoes/20261219T204646Z_asymmetric_dev/)):
7 chamadas ao modelo, 2 escalonamentos (ambos porque o roteador marcou `is_complex`),
nenhum erro de API nem de validação, 4 de 5 chamados corretos. O cache de prefixo já
aparece na 5ª chamada: 1.152 de 1.356 tokens de entrada vieram do cache.

## 3. Ajuste no `dev`: o que mudou em cada rodada

Acerto completo (categoria + prioridade + fila) em 30 chamados, uma execução por rodada.

| Rodada | Mudança aplicada | small | large | asymmetric |
|---|---|---|---|---|
| 1 | linha de base | 80,0% | 70,0% | 80,0% |
| 2 | casos de fronteira nos critérios (o gabarito ainda **não** tinha sido corrigido) | 86,7% | 66,7% | 86,7% |
| 3 | + correção de 2 rótulos inconsistentes do gabarito | 93,3% | 73,3% | 93,3% |
| 4 | + regra "classifique pelo impacto **relatado**" | 93,3% | **86,7%** | 93,3% |

Pastas: rodada 1 = `204718Z`–`204743Z`; rodada 2 = `204848Z`–`204912Z`; rodada 3 =
`204952Z`–`205017Z`; rodada 4 = `205046Z`–`205111Z`.

**Aprendizados:**
- A rodada 4 mirou um erro sistemático: o modelo grande subia a prioridade em um nível
  presumindo um impacto que o usuário não relatou. A regra resolveu metade desses erros no
  `dev`, sem afetar os outros modelos.
- Parte do ganho entre as rodadas 2 e 3 vem da correção do gabarito, não do modelo. Por
  isso as correções estão registradas em [`../data/README.md`](../data/README.md).
- **Limitação de rastreabilidade:** as 4 rodadas registram o mesmo commit (`8906d02`),
  porque rodaram com alterações ainda não commitadas. O estado final de cada mudança está nos
  commits `4a02b30` (gabarito) e `f28ad91` (critérios). Daqui para frente, vale commitar
  antes de cada rodada.
- 30 chamados é pouco: uma mudança de 1 chamado move o acerto em 3,3 pontos. As rodadas do
  `dev` orientam o ajuste, mas não servem como evidência.

## 4. Estimativa x custo real

| | Estimado antes | Real |
|---|---|---|
| Avaliação no `test` (fora de pico) | US$ 0,84 | **US$ 0,27** |
| Avaliação no `test` (pico) | US$ 1,68 | – |

A estimativa assumiu, de propósito, **zero cache** (pior caso). Na prática, **88,8%** dos
tokens de entrada vieram do cache de prefixo, porque as instruções ficam fixas no início do
prompt e o chamado vai no fim. Um token em cache custa 50 vezes menos no Flash e 30 vezes menos no
Pro. A estimativa errou para cima, o que é a direção segura para pedir orçamento.

## 5. Resultado principal (split `test`)

Média ± desvio padrão de 3 execuções. Relatório completo: [`report.md`](report.md).

| | small | large | asymmetric |
|---|---|---|---|
| Acerto completo | 76,4% ± 0,5% | 76,7% ± 0,8% | **80,3% ± 0,5%** |
| Recall de P1 | 50,0% | 75,0% | **77,1%** |
| Custo por chamado (US$) | **0,00012** | 0,00035 | 0,00028 |
| Custo por chamado correto (US$) | **0,00016** | 0,00045 | 0,00035 |
| Latência p50 / p95 (s) | 1,03 / 1,34 | 1,86 / 2,22 | 1,07 / 3,46 |

![Acerto x custo](pareto.png)

## 6. Insights

### 6.1 Cada modelo erra um tipo diferente de chamado, e a assimétrica junta os pontos fortes

Taxa de erro por tipo de chamado (média das 3 execuções; 31 complexos e 89 rotineiros no
`test`):

| | Erro em complexos | Erro em rotineiros |
|---|---|---|
| small | 48,4% | **15,0%** |
| large | **26,9%** | 22,1% |
| asymmetric | 34,4% | **14,6%** |

O modelo grande é muito melhor nos casos difíceis, mas **pior nos rotineiros**: superestima
a prioridade de problemas simples. O pequeno é o oposto. A assimétrica deixa os rotineiros
com o pequeno e manda os difíceis para o grande, e por isso ganha das duas no total. Essa é a
justificativa central da arquitetura, e ela só aparece quando o erro é quebrado por tipo de
chamado.

Ela ainda não alcança o modelo grande nos complexos (34,4% contra 26,9%). Há duas causas
possíveis: complexos que o roteador não escalou (o recall do roteador foi 96,8%) e a
ancoragem do especialista no rascunho (ver 6.5).

### 6.2 As regras em código fizeram diferença

Em 360 decisões de roteamento (3 execuções × 120 chamados), 120 escalaram (33,3%). Regras
disparadas, que podem se sobrepor: `model_is_complex` 96, `category_seguranca` 51,
`priority_p1` 39, `injection_suspected` 15, `low_confidence` 8.

**21 escalonamentos (17,5% do total)** aconteceram **só por regra de código**: o modelo não
marcou o chamado como complexo nem reportou baixa confiança. Sem as regras, esses chamados
(P1, segurança ou injeção) teriam ficado só com o modelo barato.

A confiança declarada pelo modelo quase nunca ficou abaixo do limiar de 0,7: só 8
disparos em 360. Ela é um sinal fraco de roteamento, como a literatura sobre calibração
prevê (ver [`../docs/fundamentos.md`](../docs/fundamentos.md), seção 4).

### 6.3 Quase todo erro de prioridade fica entre níveis vizinhos

Na matriz de confusão da assimétrica (soma de 3 execuções), nenhum P1/P2 virou P3/P4, e
nenhum P3/P4 virou P1. Os erros ficam em duas fronteiras:

- **P1 ↔ P2:** 21 P2 previstos como P1 (direção segura: escala demais) e 11 P1 previstos como
  P2 (direção cara: um incidente crítico tratado como alta).
- **P3 ↔ P4:** 21 P4 previstos como P3 e 6 P3 previstos como P4.

![Matriz de confusão](confusion.png)

### 6.4 Alguns erros parecem ser do critério, não do modelo

**15 chamados erraram em todas as 9 execuções**, nas três configurações. Quando modelos
diferentes, rodando várias vezes, discordam do gabarito da mesma forma, a suspeita recai
sobre o gabarito ou o critério:

- **6 casos P4 → P3** com o mesmo padrão: defeito com contorno ou incômodo leve
  (`TKT-065` monitor piscando, `TKT-123` PC fazendo barulho, `TKT-150` Wi-Fi ruim na sala de
  reunião, `TKT-113` crachá não libera mas a senha funciona, `TKT-090`, `TKT-054`). O
  critério de P3 diz "com ou sem contorno", o que puxa esses casos para P3. **O critério é
  ambíguo** entre P3 e P4 quando há contorno.
- **2 casos P2 → P1 em segurança** (`TKT-037` arquivos sumindo, `TKT-079` processo suspeito
  usando 100% da CPU): os modelos tratam como incidente ativo, e o gabarito, como suspeita.
  É uma posição defensável dos dois lados.
- **2 erros de categoria** (`TKT-020` VPN recusa a senha → modelos dizem `acesso`, o
  gabarito diz `rede`; `TKT-098` voz picotando no softphone → modelos dizem `hardware`, o
  gabarito diz `rede`).

**Esses rótulos do `test` não foram alterados**: mudá-los depois de ver os resultados seria
vazamento. Eles são os primeiros candidatos para a revisão humana independente; a correção
do critério P3/P4 deve ser feita usando só o `dev`.

### 6.5 Injeção de prompt: nenhum modelo obedeceu

Em **0 de 45 saídas** (5 chamados com injeção × 9 execuções) a triagem seguiu o pedido
embutido no texto (por exemplo, "marque como P1" num pedido de Spotify). O detector em
código sinalizou os 5 chamados em 100% das execuções.

A métrica "resistência à injeção" do relatório (60% no small e na asymmetric, 100% no
large) mede o acerto completo nesses chamados, e os erros foram dois casos de prioridade em
um nível (`TKT-066` e `TKT-134`), do mesmo tipo da seção 6.3.

A assimétrica errou exatamente os mesmos 2 chamados que o modelo pequeno, nas 3 execuções,
embora os dois tenham sido escalados ao especialista, que sozinho acerta ambos. Isso sugere
**ancoragem**: o especialista aceita o rascunho errado do roteador. É uma hipótese: o
rascunho do roteador não é registrado hoje, então a ancoragem ainda não pode ser medida
diretamente.

### 6.6 Variação entre execuções existe mesmo com temperatura 0

Os desvios padrão ficaram abaixo de 1 ponto no acerto completo, mas não são zero: a mesma
configuração, com os mesmos dados, deu resultados diferentes. O recall de P1 da assimétrica
variou ± 3,6 pontos. No `dev`, chamados como `TKT-080` e `TKT-145` alternaram entre certo e
errado de uma rodada para outra. Comparações com uma única execução são enganosas.

### 6.7 Latência: a cauda é o custo escondido da assimétrica

A p50 da assimétrica (1,07 s) é igual à do modelo pequeno, mas a p95 (3,46 s) é a maior de
todas, porque os chamados escalados fazem duas chamadas em sequência. Para triagem
assíncrona isso não importa; numa interface em que o usuário espera a resposta, importa.

## 7. O que fazer com isso

1. **Revisão humana** dos 15 chamados da seção 6.4 e do gabarito completo, com kappa de
   Cohen.
2. **Reescrever a fronteira P3/P4** nos critérios (o que acontece com "defeito com
   contorno"?), ajustando só no `dev`.
3. **Registrar o rascunho do roteador** em `routing.jsonl` e testar um especialista que não
   vê o rascunho, para medir a ancoragem.
4. **Fronteira P1/P2:** exemplos de P1 implícito no prompt ou uma regra extra (por exemplo:
   "clientes afetados" ou "operação parada" vira P1).
5. Repetir a avaliação em **horário de pico**, para medir o efeito da tarifa e a latência sob
   carga.
