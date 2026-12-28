import argparse
from io import BytesIO
from pathlib import Path
import sys

from backend.app_database import app_engine
from tratamento.duplicates import handle_duplicates
from tratamento.extract import ExtractionError, read_rows
from tratamento.online import DownloadError, download_excel
from tratamento.persistence import persist_records


def prepare_records(path: str | Path | BytesIO) -> list[dict[str, object]]:
    rows = read_rows(path)
    return handle_duplicates(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Importa demandas da aba Projetos.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("arquivo", nargs="?", type=Path, help="Caminho da planilha Excel")
    source.add_argument("--online", action="store_true", help="Baixar da plataforma")
    parser.add_argument("--target", required=True, choices=("test", "dev"),
                        help="Banco de destino")
    args = parser.parse_args(argv)

    # validar todo o arquivo antes de abrir a conexão.
    try:
        if args.online:
            with BytesIO(download_excel()) as book:
                records = prepare_records(book)
        else:
            records = prepare_records(args.arquivo)
    except DownloadError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except OSError:
        print("Não foi possível abrir o arquivo. Confira o caminho e as permissões.", file=sys.stderr)
        return 1
    except ExtractionError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Planilha inválida. Confira o formato, os campos e os ITEMs conflitantes.",
              file=sys.stderr)
        return 1

    inserted = 0
    if records:
        try:
            engine = app_engine(args.target)
            try:
                inserted = persist_records(engine, records)
            finally:
                engine.dispose()
        except Exception:
            print("Não foi possível confirmar a carga. Confira o banco e as permissões.",
                  file=sys.stderr)
            return 1

    print(f"Destino: {args.target} | ITEMs únicos: {len(records)} | "
          f"Inseridas: {inserted} | Já existentes: {len(records) - inserted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
