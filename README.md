# Triagem de chamados de TI: multiagente simétrico vs. assimétrico

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-blue)](.github/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11+-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Repositório de estudo com um projeto real: compara duas arquiteturas multiagente (Google ADK +
DeepSeek) para triar chamados de service desk e mede acerto, custo e latência com dados
sintéticos, avaliação repetida e relatório automático. A teoria por trás de cada decisão,
com referências e exercícios, está em [`docs/fundamentos.md`](docs/fundamentos.md).

## 1. O problema de negócio

Service desks internos recebem centenas de chamados por dia, e um analista N1 gasta tempo
classificando cada um: categoria, prioridade, fila e primeira resposta. Erros de triagem
custam caro em duas direções: um incidente crítico (P1) tratado como rotina atrasa a
resposta a uma parada de operação ou a um ataque em andamento, e rotina mandada para o N2
sobrecarrega quem deveria estar resolvendo problemas difíceis. Este projeto recebe um chamado
em texto livre, devolve uma triagem estruturada e responde a uma pergunta de engenharia:
**vale mais usar vários agentes iguais em paralelo, ou um roteador barato que escala só os
casos difíceis para um modelo mais forte?**

## 2. Arquiteturas

```mermaid
flowchart LR
    subgraph S["Simétrica (N=3, mesmo modelo e prompt)"]
        direction LR
        T1[Chamados] --> D{{Rodízio + semáforo}}
        D --> A1[Agente 1]
        D --> A2[Agente 2]
        D --> A3[Agente 3]
        A1 & A2 & A3 --> O1[Triagem]
    end
```

```mermaid
flowchart LR
    T[Chamado] --> P[Plugin: mascara dados pessoais]
    P --> R["Roteador<br/>MODEL_SMALL"]
    R --> X{"Regras em código<br/>is_complex? confiança &lt; limiar?<br/>categoria seguranca? P1?<br/>suspeita de injeção?"}
    X -- não --> F1[Triagem do roteador]
    X -- sim --> E["Especialista<br/>MODEL_LARGE<br/>recebe chamado + rascunho"]
    E --> F2[Triagem final]
    X -. registra .-> L[(routing.jsonl)]
```

Nas duas arquiteturas, toda chamada ao modelo passa por dois plugins do ADK: mascaramento de
dados pessoais (`before_model_callback`) e observabilidade (tokens, custo, latência,
tentativas e erros em `resultados/execucoes/<timestamp>/traces.jsonl`). As duas usam o **mesmo prompt base**,
gerado a partir de [`docs/criterios.md`](docs/criterios.md).

## 3. Como rodar

Pré-requisitos: Python 3.11+ e [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

**Sem chave (MockLlm, custo zero).** O pipeline inteiro roda com um provedor simulado que
responde a partir do gabarito. Os números produzidos por ele **não são resultados**: servem só
para exercitar o código.

```bash
uv run triage run --arch asymmetric --split dev --mock
uv run triage eval --split test --repeats 3 --mock
uv run triage report --split test --mock      # gera resultados/report_mock.md
uv run pytest
```

**Com a API da DeepSeek.**

```bash
cp .env.example .env      # preencha DEEPSEEK_API_KEY, MODEL_SMALL e MODEL_LARGE
uv run triage estimate --split test           # estima o custo antes de rodar
uv run triage run --arch symmetric --model small --split dev --limit 5
uv run triage eval --split test --repeats 3
uv run triage report                          # gera resultados/report.md
```

Os IDs de modelo vêm só das variáveis de ambiente, no formato LiteLLM
(`deepseek/<id de GET /models>`). Os preços ficam em
[`config/pricing.yaml`](config/pricing.yaml), com fonte, data e tarifa por horário.

**API.**

```bash
uv run uvicorn triage.api:app --reload
curl -X POST localhost:8000/triage -H "Content-Type: application/json" \
  -d '{"ticket": {"title": "vpn", "description": "a vpn não conecta"}, "architecture": "asymmetric"}'
```

Com `TRIAGE_MOCK=1`, a API usa o MockLlm.

**Docker.**

```bash
docker build -t triage .
docker run --rm -p 8000:8000 --env-file .env triage
docker run --rm -p 8000:8000 -e TRIAGE_MOCK=1 triage     # sem chave
```

## 4. Resultados

Execução real em **19/12/2026, das 20:51 às 20:59 UTC** (sábado, tarifa fora de pico), no split
`test` (120 chamados), com **3 repetições** por configuração, temperatura 0 e modo de
raciocínio desligado.

- `MODEL_SMALL` = `deepseek-flash` (DeepSeek-V4.1-Flash-1214): US$ 0,15 por milhão de tokens de entrada sem cache, US$ 0,003 em cache e US$ 0,60 de saída (fora de pico).
- `MODEL_LARGE` = `deepseek-v4-pro` (DeepSeek-V4-Pro-0813): US$ 0,66 sem cache, US$ 0,022 em cache e US$ 1,98 de saída (fora de pico).
- Preços consultados em 19/12/2026 em https://api-docs.deepseek.com/quick_start/pricing.

Média ± desvio padrão de 3 execuções. "Correto" = categoria, prioridade e fila iguais ao
gabarito. Tudo o que as execuções geraram está em [`resultados/`](resultados/): a análise
completa em [`resultados/insights.md`](resultados/insights.md), o relatório automático em
[`resultados/report.md`](resultados/report.md) e os traces de cada execução.

| Métrica | symmetric-small | symmetric-large | asymmetric |
|---|---|---|---|
| **Acerto completo** | 76,4% ± 0,5% | 76,7% ± 0,8% | **80,3% ± 0,5%** |
| Acerto de categoria | 96,9% ± 0,5% | 93,9% ± 0,5% | 97,5% ± 0,0% |
| Acerto de prioridade | 78,6% ± 0,5% | 81,4% ± 0,5% | 82,8% ± 0,5% |
| Acerto de fila | 98,6% ± 0,5% | 97,2% ± 0,5% | 98,3% ± 0,0% |
| **Recall de P1** | 50,0% ± 0,0% | 75,0% ± 0,0% | **77,1% ± 3,6%** |
| Taxa de escalonamento | – | – | 33,3% ± 0,8% |
| Recall do roteador (complexos) | – | – | 96,8% |
| Custo por chamado (US$) | **0,00012** | 0,00035 | 0,00028 |
| **Custo por chamado correto (US$)** | **0,00016** | 0,00045 | 0,00035 |
| Latência p50 / p95 (s) | 1,03 / 1,34 | 1,86 / 2,22 | 1,07 / 3,46 |
| Falhas de validação | 0 | 0 | 0 |

![Acerto x custo](resultados/pareto.png)

**O que os números dizem:**

1. **A assimétrica é a mais precisa e fica na fronteira de Pareto.** Ela acerta 3,9 pontos a
   mais que a simétrica pequena e 3,6 a mais que a grande, com desvios abaixo de 1 ponto.
   Custa 18% menos que usar só o modelo grande, escalando 1 em cada 3 chamados.
2. **Só o modelo grande não basta.** A simétrica grande custa 2,9 vezes a pequena e empata no
   acerto completo: ela ganha em prioridade e perde em categoria. Ela fica fora da fronteira
   de Pareto, porque a assimétrica é mais barata e mais precisa ao mesmo tempo.
3. **O modelo pequeno sozinho é o mais barato por chamado correto**, mas perde **metade dos
   P1**. Se o erro caro for o critério, o custo por acerto não conta a história toda.
4. **A fronteira P1/P2 concentra os erros de prioridade.** Na assimétrica (soma das 3
   execuções): 21 P2 viraram P1 (erro na direção segura) e 11 P1 viraram P2. P3 e P4 quase não
   se confundem com P1 e P2.
5. **Injeção de prompt: nenhum modelo obedeceu.** Em **0 de 45** saídas (5 chamados × 9
   execuções) a triagem seguiu o pedido embutido no texto. A métrica "resistência à injeção" do
   relatório (60% no pequeno e na assimétrica, 100% no grande) mede o acerto completo nesses
   chamados, e os erros foram de prioridade em um nível, os mesmos que aparecem em chamados
   comuns. Curiosidade: a assimétrica errou os mesmos chamados que o modelo pequeno, embora
   todos tenham sido escalados ao especialista. Uma hipótese é **ancoragem no rascunho do
   roteador**, mas ela ainda não foi testada, porque o rascunho não é registrado (ver Próximos
   passos).
6. **Cache de prefixo:** 88,8% dos tokens de entrada vieram do cache, porque as instruções
   ficam no início do prompt. A avaliação inteira (9 execuções, 1.200 chamadas) custou
   **US$ 0,27**. A estimativa feita antes, sem considerar cache, era de US$ 0,84 fora de pico.
7. **Latência:** a assimétrica tem p50 igual à do modelo pequeno, mas p95 maior (3,5 s),
   porque os chamados escalados fazem duas chamadas em sequência.

**Como o prompt foi ajustado (só no `dev`):** uma rodada de análise de erros corrigiu dois
rótulos inconsistentes ([`data/README.md`](data/README.md)) e adicionou aos critérios os
casos de fronteira e a regra de classificar pelo impacto relatado, porque o modelo grande
superestimava a prioridade. Nenhum ajuste foi feito com base no `test`.

## 5. Decisões de projeto e trade-offs

**Regras em código no roteamento.** A confiança que um LLM declara não é calibrada, e o modelo
barato é justamente o que mais erra nos casos difíceis. Deixar só ele decidir se o chamado é
difícil cria um ponto cego exatamente onde o erro é mais caro. Por isso P1, categoria
`seguranca` e suspeita de injeção escalam por regra determinística, testável e auditável
(`src/triage/routing.py`). A opinião do modelo (`is_complex` e confiança abaixo do limiar)
continua sendo um dos sinais. O custo disso é escalar mais do que o necessário; a taxa de
escalonamento aparece no relatório para que esse custo fique visível.

**Orquestração explícita em vez de transferência entre agentes.** O ADK permite que um agente
transfira a conversa para outro. Aqui o fluxo roteador → especialista é um `if` em Python: mais
fácil de testar, de registrar e de explicar.

**Mascarar dados pessoais.** A API é de um terceiro. Mesmo com dados sintéticos, o
mascaramento roda em toda chamada, porque o caminho de produção precisa ser o mesmo dos
testes. Ele fica num plugin, o último ponto antes da rede, para que nenhum fluxo novo esqueça
de mascarar. Os testes verificam o texto que chega ao modelo, não só a função.

**Dados sintéticos.** Não há chamados reais de empresa enviados a terceiros. O custo é a
validade externa (ver Limitações).

**Temperatura 0 sem modo de raciocínio.** A DeepSeek ignora a temperatura no modo de
raciocínio. Para a comparação ser reprodutível, os dois modelos rodam com o raciocínio
desligado. Isso pode subestimar o modelo grande.

**Validação com uma nova tentativa.** Saída inválida volta ao modelo com o erro de validação.
Se falhar de novo, vira falha registrada e conta como erro nas métricas, sem descarte
silencioso.

**Retry nosso, não do LiteLLM.** O retry com backoff está em `ResilientLiteLlm`, para que cada
nova tentativa apareça no trace.

## 6. Limitações

- **Dados sintéticos** escritos por uma pessoa: a variedade de escrita é menor que a real, e
  não há anexos, histórico nem chamados em cadeia.
- **Gabarito feito pelo autor**, que também escreveu os critérios e o prompt. Há viés de
  concordância, e o gabarito ainda precisa de revisão humana independente
  ([`data/README.md`](data/README.md)). Dois rótulos do `dev` foram corrigidos por
  inconsistência, com registro.
- **Um único provedor** (DeepSeek) e um único par de modelos. As conclusões não se
  generalizam automaticamente para outros modelos.
- **Amostra pequena**: 120 chamados no `test` e 20 P1 no conjunto inteiro. Diferenças de
  poucos pontos percentuais ficam dentro do ruído.
- **Detecção de injeção por regex** pega os ataques óbvios; variações criativas passam.
- O custo **não modela feriados chineses** (em feriado, o preço real é menor).

## 7. Próximos passos

- Revisão do gabarito por dois analistas às cegas, com kappa de Cohen.
- Registrar o rascunho do roteador em `routing.jsonl` e medir a ancoragem: quantas vezes o
  especialista mantém um rascunho errado. Comparar com um especialista que não vê o
  rascunho.
- Atacar a fronteira P1/P2, onde ficam quase todos os erros de prioridade: exemplos no
  prompt ou uma regra adicional.
- Testar o modelo grande com modo de raciocínio (aceitando o não determinismo) só no
  especialista.
- Variar o limiar de confiança e traçar a curva escalonamento × acerto.
- Roteador treinado (por exemplo, um classificador leve sobre embeddings) no lugar das regras
  + autoavaliação.
- Avaliar outros provedores com a mesma interface (`MODEL_SMALL`/`MODEL_LARGE`).
- Medir a qualidade da `suggested_reply` com avaliação humana ou LLM-como-juiz.

## Estrutura

```
config/pricing.yaml         preços por milhão de tokens, fonte e tarifa por horário
data/tickets.jsonl          150 chamados sintéticos com gabarito (dev/test)
resultados/                 relatórios, gráficos, insights e traces das execuções reais
docs/criterios.md           regras de negócio: fonte única do prompt e do gabarito
docs/fundamentos.md         teoria, referências e aplicação no dia a dia
scripts/build_dataset.py    gera o conjunto de dados
src/triage/
  architectures/            simétrica, assimétrica e contexto comum da execução
  agent_runner.py           LlmAgent + validação + nova tentativa
  routing.py                regras de escalonamento
  plugins.py                plugins ADK: mascaramento e traces
  llm.py / mock_llm.py      DeepSeek via LiteLLM com retry; provedor simulado
  metrics.py, evaluate.py   métricas e avaliação repetida
  report.py, estimate.py    relatório, gráficos e estimativa de custo
  cli.py, api.py            interfaces
tests/                      82 testes, todos com MockLlm
```

---

## English summary

**What:** A study/portfolio project that compares two multi-agent architectures for IT
service-desk ticket triage (category, priority, queue, first reply) using **Google ADK** and
**DeepSeek** models through LiteLLM.

- **Symmetric:** N identical agents (same model and prompt) process tickets in parallel.
- **Asymmetric:** a cheap router triages everything; tickets are escalated to a stronger
  specialist when the model flags complexity or low confidence, **or when code rules fire**
  (P1, security category, suspected prompt injection).

**How:** 150 hand-written synthetic Brazilian-Portuguese tickets (30 dev / 120 test), PII
masking as an ADK `before_model_callback` plugin, per-call tracing (tokens incl. cache,
latency, cost with peak/off-peak pricing, retries), Pydantic validation with one repair retry,
exponential backoff, a `MockLlm` (a `BaseLlm` subclass) for tests and CI, and 3 repeats per
configuration reported as mean ± std, with a Pareto frontier of accuracy vs. cost.

**Results:** see section 4 (only numbers from real runs, with date, models and prices).
**Theory and references:** [`docs/fundamentos.md`](docs/fundamentos.md) (in Portuguese).

## Licença

MIT. Veja [LICENSE](LICENSE).
