"""CLI: triage run | eval | report | estimate."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from enum import StrEnum
from typing import Annotated

import typer

from triage.pipeline import config_label, new_run_dir, run_config

app = typer.Typer(help="Triagem de chamados de TI: arquiteturas multiagente simétrica vs. assimétrica.")


class Arch(StrEnum):
    symmetric = "symmetric"
    asymmetric = "asymmetric"


class Size(StrEnum):
    small = "small"
    large = "large"


class Split(StrEnum):
    dev = "dev"
    test = "test"


MockOpt = Annotated[bool, typer.Option(help="Usa MockLlm: sem chave e sem custo")]
LimitOpt = Annotated[int | None, typer.Option(help="Processa só os N primeiros chamados")]


@app.command()
def run(
    arch: Annotated[Arch, typer.Option(help="Arquitetura")],
    model: Annotated[Size, typer.Option(help="Modelo da simétrica (ignorado na assimétrica)")] = Size.small,
    split: Annotated[Split, typer.Option()] = Split.dev,
    mock: MockOpt = False,
    limit: LimitOpt = None,
) -> None:
    """Roda uma configuração e grava traces, roteamento e métricas em resultados/execucoes/."""
    size = model.value if arch is Arch.symmetric else None
    label = config_label(arch.value, size)
    run_dir = new_run_dir(f"{label}_{split.value}{'_mock' if mock else ''}")
    out = asyncio.run(run_config(arch.value, size, split.value, mock=mock, limit=limit, run_dir=run_dir))
    typer.echo(json.dumps(out["metrics"], indent=2))
    typer.echo(f"Artefatos em {run_dir}")


@app.command(name="eval")
def eval_cmd(
    split: Annotated[Split, typer.Option()] = Split.test,
    repeats: Annotated[int, typer.Option()] = 3,
    mock: MockOpt = False,
    limit: LimitOpt = None,
) -> None:
    """Roda todas as configurações N vezes e salva resultados/eval_<split>.json."""
    from triage.evaluate import eval_path, run_eval

    asyncio.run(run_eval(split.value, repeats, mock=mock, limit=limit, on_progress=typer.echo))
    typer.echo(f"Resumo em {eval_path(split.value, mock)}")


@app.command()
def report(
    split: Annotated[Split, typer.Option()] = Split.test,
    mock: Annotated[bool, typer.Option(help="Usa a avaliação simulada")] = False,
) -> None:
    """Gera resultados/report.md e os gráficos a partir da avaliação salva."""
    from triage.report import build_report

    path = build_report(split.value, mock=mock)
    typer.echo(f"Relatório em {path}")


@app.command()
def estimate(
    split: Annotated[Split, typer.Option()] = Split.test,
    repeats: Annotated[int, typer.Option()] = 3,
) -> None:
    """Estima tokens e custo da avaliação completa antes de rodar."""
    from triage.estimate import estimate as do_estimate

    est = do_estimate(split.value, repeats)
    typer.echo(f"Chamados: {est['n_tickets']} x {est['repeats']} repetições")
    typer.echo(
        f"Tokens médios por chamada: entrada {est['avg_input_tokens']:.0f}, "
        f"saída {est['avg_output_tokens']:.0f}"
    )
    typer.echo(f"Taxa de escalonamento assumida: {est['escalation_rate_assumed']:.0%}")
    sources = ", ".join(est["calibrated_from"]) or "heurística (sem execuções reais)"
    typer.echo(f"Calibrado com: {sources}")
    for label, row in est["configs"].items():
        typer.echo(
            f"  {label:<16} {row['calls']:>6.0f} chamadas  "
            f"pico US${row['peak']:.4f}  fora de pico US${row['off_peak']:.4f}"
        )
    typer.echo(
        f"TOTAL: pico US${est['total_peak_usd']:.4f} | fora de pico US${est['total_off_peak_usd']:.4f}"
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # acentos no console do Windows
    logging.basicConfig(level=logging.WARNING)
    app()


if __name__ == "__main__":
    main()
