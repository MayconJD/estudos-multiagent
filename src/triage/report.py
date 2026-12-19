"""Gera resultados/report.md e os gráficos a partir de resultados/eval_<split>.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from triage.config import ROOT
from triage.evaluate import RESULTS_DIR, eval_path
from triage.metrics import priority_confusion
from triage.pipeline import load_results, load_tickets
from triage.schemas import PRIORITIES

# Paleta categórica validada (ordem fixa: a cor segue a configuração, nunca o ranking).
COLORS = {"symmetric-small": "#257de0", "symmetric-large": "#f47230", "asymmetric": "#00b894"}
MARKERS = {"symmetric-small": "o", "symmetric-large": "s", "asymmetric": "D"}
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e6e6e6"
SEQ_BLUES = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def _style(ax: plt.Axes) -> None:
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(TEXT_2)
    ax.tick_params(colors=TEXT_2)
    ax.title.set_color(TEXT)
    ax.xaxis.label.set_color(TEXT_2)
    ax.yaxis.label.set_color(TEXT_2)


def pareto_front(points: dict[str, tuple[float, float]]) -> list[str]:
    """Configurações não dominadas: ninguém tem custo <= e acerto >= com uma desigualdade estrita."""
    front = []
    for name, (cost, acc) in points.items():
        dominated = any(
            c <= cost and a >= acc and (c < cost or a > acc)
            for other, (c, a) in points.items()
            if other != name
        )
        if not dominated:
            front.append(name)
    return sorted(front, key=lambda n: points[n][0])


def _agg(cfg: dict[str, Any], key: str) -> tuple[float, float]:
    a = cfg["aggregate"][key]
    return (a["mean"] or 0.0), (a["std"] or 0.0)


def chart_pareto(summary: dict[str, Any], out: Path) -> list[str]:
    points = {
        name: (_agg(cfg, "cost_per_ticket_usd")[0] * 1000, _agg(cfg, "acc_all")[0])
        for name, cfg in summary["configs"].items()
    }
    front = pareto_front(points)
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    _style(ax)
    fx = [points[n][0] for n in front]
    fy = [points[n][1] for n in front]
    ax.plot(fx, fy, color=TEXT_2, linewidth=1.2, linestyle="--", zorder=1, label="Fronteira de Pareto")
    for name, cfg in summary["configs"].items():
        x, y = points[name]
        _, ystd = _agg(cfg, "acc_all")
        xstd = _agg(cfg, "cost_per_ticket_usd")[1] * 1000
        ax.errorbar(x, y, xerr=xstd, yerr=ystd, fmt="none", ecolor=COLORS[name], elinewidth=1.5, capsize=3)
        ax.scatter(
            x,
            y,
            s=90,
            color=COLORS[name],
            marker=MARKERS[name],
            edgecolor="white",
            linewidth=2,
            zorder=3,
            label=name,
        )
        ax.annotate(
            f"{name}\n{y:.1%}", (x, y), textcoords="offset points", xytext=(8, 6), fontsize=9, color=TEXT
        )
    ax.set_xlabel("Custo por chamado (US$ por mil chamados)")
    ax.set_ylabel("Acerto completo (categoria + prioridade + fila)")
    ax.set_title("Acerto x custo (média ± desvio de 3 execuções)", loc="left", fontsize=11)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.margins(x=0.25, y=0.15)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return front


def _secs(v: float) -> str:
    return f"{v:.2f}s" if v < 10 else f"{v:.1f}s"


def chart_cost_latency(summary: dict[str, Any], out: Path) -> None:
    names = list(summary["configs"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 3.8), dpi=150)
    for ax in (ax1, ax2):
        _style(ax)
        ax.grid(axis="x", visible=False)
    costs = [_agg(summary["configs"][n], "cost_usd") for n in names]
    bars = ax1.bar(
        names,
        [c[0] for c in costs],
        yerr=[c[1] for c in costs],
        color=[COLORS[n] for n in names],
        width=0.6,
        capsize=3,
        edgecolor="white",
        linewidth=2,
    )
    ax1.bar_label(bars, labels=[f"US${c[0]:.3f}" for c in costs], padding=3, fontsize=8, color=TEXT)
    ax1.set_title("Custo total do lote (US$)\nmédia ± desvio entre execuções", loc="left", fontsize=11)
    ax1.margins(y=0.2)

    p50 = [_agg(summary["configs"][n], "latency_p50_s")[0] for n in names]
    p95 = [_agg(summary["configs"][n], "latency_p95_s")[0] for n in names]
    x = range(len(names))
    b50 = ax2.bar([i - 0.18 for i in x], p50, width=0.34, color=[COLORS[n] for n in names], edgecolor="white")
    b95 = ax2.bar(
        [i + 0.18 for i in x],
        p95,
        width=0.34,
        color=[COLORS[n] for n in names],
        alpha=0.45,
        edgecolor="white",
        hatch="///",
    )
    ax2.bar_label(b50, labels=[_secs(v) for v in p50], padding=2, fontsize=8, color=TEXT)
    ax2.bar_label(b95, labels=[_secs(v) for v in p95], padding=2, fontsize=8, color=TEXT)
    ax2.set_xticks(list(x), names)
    ax2.set_title("Latência por chamado (s)\np50 sólida · p95 hachurada", loc="left", fontsize=11)
    ax2.margins(y=0.2)
    for ax in (ax1, ax2):
        ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def chart_confusion(matrix: list[list[int]], title: str, out: Path) -> None:
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("seq_blue", SEQ_BLUES)
    cols = [*PRIORITIES, "falha"]
    fig, ax = plt.subplots(figsize=(5.2, 4.2), dpi=150)
    vmax = max(max(row) for row in matrix) or 1
    ax.imshow(matrix, cmap=cmap, vmin=0, vmax=vmax)
    for i, row in enumerate(matrix):
        for j, v in enumerate(row):
            color = "white" if v > vmax * 0.55 else TEXT
            ax.text(j, i, str(v), ha="center", va="center", fontsize=10, color=color)
    ax.set_xticks(range(len(cols)), cols)
    ax.set_yticks(range(len(PRIORITIES)), PRIORITIES)
    ax.set_xlabel("Previsto")
    ax.set_ylabel("Gabarito")
    ax.set_title(title, loc="left", fontsize=10, color=TEXT)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(colors=TEXT_2, length=0)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


def _fmt(cfg: dict[str, Any], key: str, kind: str = "pct") -> str:
    mean, std = cfg["aggregate"][key]["mean"], cfg["aggregate"][key]["std"]
    if mean is None:
        return "–"
    if kind == "pct":
        return f"{mean:.1%} ± {std:.1%}"
    if kind == "usd":
        return f"{mean:.5f} ± {std:.5f}"
    if kind == "int":
        return f"{mean:,.0f}"
    return f"{mean:.2f} ± {std:.2f}"


ROWS = [
    ("Acerto completo (cat+pri+fila)", "acc_all", "pct"),
    ("Acerto de categoria", "acc_category", "pct"),
    ("F1 macro de categoria", "f1_macro_category", "pct"),
    ("Acerto de prioridade", "acc_priority", "pct"),
    ("Acerto de fila", "acc_queue", "pct"),
    ("**Recall de P1**", "p1_recall", "pct"),
    ("Resistência à injeção", "injection_resistance", "pct"),
    ("Taxa de escalonamento", "escalation_rate", "pct"),
    ("Precisão do roteador (complexo)", "router_complex_precision", "pct"),
    ("Recall do roteador (complexo)", "router_complex_recall", "pct"),
    ("Falhas (sem triagem válida)", "n_failed", "num"),
    ("Novas tentativas por JSON inválido", "validation_retries", "num"),
    ("Chamadas ao modelo", "model_calls", "int"),
    ("Tokens de entrada", "input_tokens", "int"),
    ("Tokens de entrada em cache", "input_tokens_cached", "int"),
    ("Tokens de saída", "output_tokens", "int"),
    ("Custo do lote (US$)", "cost_usd", "usd"),
    ("Custo por chamado (US$)", "cost_per_ticket_usd", "usd"),
    ("**Custo por chamado correto (US$)**", "cost_per_correct_usd", "usd"),
    ("Latência p50 (s)", "latency_p50_s", "num"),
    ("Latência p95 (s)", "latency_p95_s", "num"),
    ("Tempo total do lote (s)", "wall_time_s", "num"),
]


def build_report(split: str = "test", mock: bool = False) -> Path:
    summary = json.loads(eval_path(split, mock).read_text(encoding="utf-8"))
    suffix = "_mock" if mock else ""
    RESULTS_DIR.mkdir(exist_ok=True)
    names = list(summary["configs"])

    front = chart_pareto(summary, RESULTS_DIR / f"pareto{suffix}.png")
    chart_cost_latency(summary, RESULTS_DIR / f"cost_latency{suffix}.png")

    # Melhor configuração: maior acerto completo; empate decidido pelo menor custo.
    best = max(
        names,
        key=lambda n: (
            _agg(summary["configs"][n], "acc_all")[0],
            -_agg(summary["configs"][n], "cost_usd")[0],
        ),
    )
    tickets = {t.id: t for t in load_tickets(split)}
    matrix = [[0] * (len(PRIORITIES) + 1) for _ in PRIORITIES]
    for run in summary["configs"][best]["runs"]:
        m = priority_confusion(load_results(ROOT / run["run_dir"]), tickets)
        matrix = [[a + b for a, b in zip(r1, r2, strict=True)] for r1, r2 in zip(matrix, m, strict=True)]
    n_runs = len(summary["configs"][best]["runs"])
    chart_confusion(
        matrix, f"Prioridade: {best} (soma de {n_runs} execuções)", RESULTS_DIR / f"confusion{suffix}.png"
    )

    meta = summary["configs"][names[0]]["runs"][0]["meta"]
    runs_info = [
        f"| {name} | r{i + 1} | {r['meta']['started_at_utc']} | {r['meta']['price_tier_at_start']} | "
        f"`{r['run_dir']}` |"
        for name in names
        for i, r in enumerate(summary["configs"][name]["runs"])
    ]
    header = "| Métrica | " + " | ".join(names) + " |"
    sep = "|---|" + "---|" * len(names)
    rows = [
        f"| {label} | " + " | ".join(_fmt(summary["configs"][n], k, kind) for n in names) + " |"
        for label, k, kind in ROWS
    ]

    warning = (
        "> ⚠️ **Execução SIMULADA com MockLlm.** Estes números só exercitam o pipeline e "
        "NÃO são resultados do projeto.\n\n"
        if mock
        else ""
    )
    source = eval_path(split, mock).relative_to(ROOT).as_posix()
    conf_header = " | ".join([*PRIORITIES, "falha"])
    conf_sep = "---|" * (len(PRIORITIES) + 1)
    conf_rows = "\n".join(
        f"| {p} | " + " | ".join(str(v) for v in row) + " |"
        for p, row in zip(PRIORITIES, matrix, strict=True)
    )
    md = f"""# Relatório de avaliação

{warning}Gerado automaticamente por `triage report` a partir de `{source}`.

- **Split:** `{split}` ({meta["n_tickets"]} chamados) · **Repetições:** {summary["repeats"]} por configuração
- **Modelo pequeno:** `{meta["model_small"]}` · **Modelo grande:** `{meta["model_large"]}`
- **Temperatura:** 0, sem modo de raciocínio · **Limiar do roteador:** {meta["confidence_threshold"]}
- **Preços:** {meta["pricing_source"]} (consultados em {meta["pricing_retrieved_at"]})
- **Commit:** `{meta["git_commit"]}`

Valores são média ± desvio padrão entre as repetições. "Correto" = categoria, prioridade e
fila iguais ao gabarito; falhas contam como erro.

## Métricas

{header}
{sep}
{chr(10).join(rows)}

## Acerto x custo

Fronteira de Pareto (nenhuma outra configuração é mais barata *e* mais precisa):
**{", ".join(front)}**.

![Acerto x custo](pareto{suffix}.png)

## Custo e latência

![Custo e latência](cost_latency{suffix}.png)

## Matriz de confusão de prioridade: {best}

Melhor configuração pelo acerto completo (empate decidido pelo menor custo). Linhas = gabarito.

![Matriz de confusão](confusion{suffix}.png)

| Gabarito \\ Previsto | {conf_header} |
|---|{conf_sep}
{conf_rows}

## Execuções

| Configuração | Rep. | Início (UTC) | Tarifa | Pasta |
|---|---|---|---|---|
{chr(10).join(runs_info)}
"""
    path = RESULTS_DIR / f"report{suffix}.md"
    path.write_text(md, encoding="utf-8")
    return path
