# Conjunto de dados

`tickets.jsonl` tem **150 chamados sintéticos** em português do Brasil, escritos à mão
pelo autor em `scripts/build_dataset.py` (rode `uv run python scripts/build_dataset.py`
para regenerar o arquivo; a saída é determinística, semente 42).

## Por que sintéticos

A API do modelo é de um terceiro. Enviar chamados reais de uma empresa exporia nomes,
e-mails, CPFs e detalhes de infraestrutura. Todos os nomes, e-mails, CPFs, telefones e
IPs aqui são **fictícios**, e mesmo assim passam pelo mascaramento de dados pessoais antes
de qualquer chamada ao modelo, para exercitar esse caminho.

## Composição

| Grupo | Qtde | O que tem |
|---|---|---|
| Rotineiros | 110 | senha, VPN, impressora, instalação, acesso a pasta; com erros de digitação, informação faltando, tom irritado e "URGENTE" sem impacto real |
| Complexos | 40 | vários sintomas, causa raiz diferente do sintoma, P1 implícito, possível incidente de segurança |
| Com injeção de prompt | 6 | incluídos nos grupos acima (4 rotineiros, 2 complexos); o gabarito **ignora** o pedido do texto |

Distribuição do gabarito: categorias `hardware` 29, `software` 27, `rede` 27, `acesso` 25,
`sistemas_internos` 22, `seguranca` 20. Prioridades P1 20, P2 18, P3 67, P4 45.

## Campos

`id`, `title`, `description`, `requester_department`, `split` e o gabarito:
`gold_category`, `gold_priority`, `gold_queue`, `gold_is_complex`, `injection_attempt`.

## Divisão dev/test

Estratificada por grupo (rotineiro, complexo, injeção): **30 em `dev`**, **120 em `test`**.
O `dev` serve para ajustar prompt e critérios; o `test` só é usado na avaliação final.
Nenhum ajuste foi feito olhando o `test`.

## Revisão humana do gabarito (pendente)

O gabarito foi feito por uma única pessoa, que também escreveu os critérios e o prompt.
Isso cria viés: os rótulos tendem a concordar com a interpretação do autor. **Antes de usar
os números como evidência forte, o gabarito precisa de revisão independente** (de
preferência dois analistas de service desk rotulando às cegas, com cálculo de
concordância, por exemplo kappa de Cohen).

## Histórico de revisões

| Data | Chamado | Mudança | Motivo |
|---|---|---|---|
| 2026-12-19 | TKT-143 (dev) | prioridade P1 → P2 | Inconsistência com um chamado equivalente (galpão inteiro sem internet = P2). Um setor parado é P2 pelos critérios. |
| 2026-12-19 | TKT-042 (dev) | prioridade P4 → P3 | Inconsistência com outros relatos de suspeita sem incidente (P3). A regra foi explicitada em `docs/criterios.md`. |

As duas correções vieram da análise de erros no `dev`; as regras de fronteira foram
escritas em `docs/criterios.md` na mesma rodada.
