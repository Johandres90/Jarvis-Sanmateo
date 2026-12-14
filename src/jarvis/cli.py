"""Interfaz de línea de comandos (CLI) para operar y auditar el núcleo JARVIS desde terminal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jarvis.models import IngestionRequest, InputModality
from jarvis.orchestrator.core import JarvisOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="CLI del núcleo orquestador JARVIS (Procesamiento Digital de Señales - FUSM 01N25).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("agents", help="Lista el catálogo completo de agentes registrados en JARVIS.")
    sub.add_parser("metrics", help="Muestra las métricas de observabilidad y latencia acumuladas.")

    ask_p = sub.add_parser("ask", help="Envía una consulta o comando de texto al orquestador JARVIS.")
    ask_p.add_argument("text", help="Texto o comando a enrutar.")
    ask_p.add_argument("--session", default="cli-session", help="ID de sesión.")

    wav_p = sub.add_parser("wav", help="Procesa un archivo WAV a través del pipeline de JARVIS.")
    wav_p.add_argument("path", help="Ruta al archivo .wav.")
    wav_p.add_argument("--cutoff", type=float, default=None, help="Frecuencia de corte pasa-bajos opcional (Hz).")
    wav_p.add_argument("--session", default="cli-session", help="ID de sesión.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    orchestrator = JarvisOrchestrator()

    if args.command == "agents":
        print(json.dumps(orchestrator.registry.list_contracts_dict(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "metrics":
        print(json.dumps(orchestrator.observability.get_summary_metrics(), indent=2, ensure_ascii=False))
        return 0

    if args.command == "ask":
        resp = orchestrator.handle_request(
            IngestionRequest(
                session_id=args.session,
                modality=InputModality.TEXT_COMMAND,
                text=args.text,
            )
        )
        print(json.dumps(resp.model_dump(exclude={"final_signal"}), indent=2, ensure_ascii=False))
        return 0

    if args.command == "wav":
        wav_path = Path(args.path)
        if not wav_path.exists():
            print(f"Error: el archivo '{wav_path}' no existe.", file=sys.stderr)
            return 1
        params = {}
        pipeline = ["signal_conditioning_agent", "spectral_analysis_agent"]
        if args.cutoff is not None:
            params = {"filter_type": "lowpass", "cutoff_hz": args.cutoff}
            pipeline = ["signal_conditioning_agent", "digital_filter_agent", "spectral_analysis_agent"]

        resp = orchestrator.handle_wav(
            wav_bytes=wav_path.read_bytes(),
            filename=wav_path.name,
            session_id=args.session,
            pipeline=pipeline,
            parameters=params,
        )
        print(json.dumps(resp.model_dump(exclude={"final_signal"}), indent=2, ensure_ascii=False))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
