import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from tratamento.extract import RawRow, header_key

def text(value: object) -> str | None:
    # zero é uma prioridade possível na planilha
    if value is None:
        return None
    return str(value).strip() or None


def parse_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = text(value)
    if raw is None:
        return None
    return datetime.strptime(raw, "%d/%m/%Y").date()


def parse_end_date(value: object) -> date | None:
    raw = text(value)
    # transformando os textos de sem data em none
    if raw and raw.upper() == "SEM DATA FINAL CADASTRADA":
        return None
    return parse_date(value)


def parse_days(value: object) -> int | None:
    raw = text(value)
    if raw is None:
        return None
    match = re.fullmatch(r"([0-9]+)(?:\s+dias?)?", raw.casefold())
    if not match:
        raise ValueError("Prazo inválido")
    return int(match.group(1))


def parse_progress(value: object) -> Decimal | None:
    raw = text(value)
    if raw is None:
        return None
    # padronizando os percentuais mantendo decimais
    number = raw.removesuffix("%").strip().replace(",", ".")
    try:
        progress = Decimal(number)
    except InvalidOperation as exc:
        raise ValueError("Progresso inválido") from exc
    if not progress.is_finite() or not 0 <= progress <= 100:
        raise ValueError("Progresso fora do intervalo de 0 a 100")
    return progress

IMPACT = {
    "baixo": "Baixo",
    "baixa": "Baixo",
    "medio": "Médio",
    "media": "Médio",
    "alto": "Alto",
    "alta": "Alto",
    "critico": "Crítico",
    "critica": "Crítico",
}
URGENCY = {
    "baixa": "Baixa",
    "baixo": "Baixa",
    "media": "Média",
    "medio": "Média",
    "alta": "Alta",
    "alto": "Alta",
    "critica": "Crítica",
    "critico": "Crítica",
}
EFFORT = {
    "baixo": "Baixo",
    "baixa": "Baixo",
    "medio": "Médio",
    "media": "Médio",
    "alto": "Alto",
    "alta": "Alto",
    "muito alto": "Muito Alto",
    "muito alta": "Muito Alto",
}
STATUS = {
    "planejamento": "Planejamento", "em andamento": "Em Andamento",
    "suspenso": "Suspenso", "concluido": "Concluído", "cancelado": "Cancelado",
}
AREA = {
    # considerei ti e tic a msm coisa
    "ti": "TI", "t.i": "TI", "t.i.c": "TI",
    "seguranca": "Segurança", "banco de dados": "Banco de Dados",
    "desenvolvimento": "Desenvolvimento", "infraestrutura": "Infraestrutura",
}


def category(value: object, options: dict[str, str]) -> str | None:
    raw = text(value)
    if raw is None:
        return None
    # Só a chave perde os acentos. O valor de saída mantém a grafia do mapa.
    key = header_key(raw)
    if key not in options:
        raise ValueError("Categoria desconhecida")
    return options[key]


def parse_exclusive(value: object) -> bool | None:
    raw = text(value)
    if raw is None:
        return None
    key = header_key(raw)
    if key not in {"sim", "nao"}:
        raise ValueError("Dedicação exclusiva inválida")
    return key == "sim"

def parse_item(value: object) -> str | None:
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError("ITEM fracionário")
        value = int(value)
    raw = text(value)
    if raw is not None and not raw.isdecimal():
        raise ValueError("ITEM inválido")
    return raw


def parse_priority(value: object) -> int | None:
    raw = text(value)
    return None if raw is None else int(raw)


# cada cabeçalho aponta para o nome de saída e a função que trata o valor
FIELDS = {
    "ITEM": ("source_item", parse_item),
    "Impacto": ("impact", lambda v: category(v, IMPACT)),
    "Urgência": ("urgency", lambda v: category(v, URGENCY)),
    "Esforço": ("effort", lambda v: category(v, EFFORT)),
    "Prioridade": ("source_priority", parse_priority),
    "PROJETO": ("project_name", text),
    "STATUS": ("status", lambda v: category(v, STATUS)),
    "Exige dedicação exclusiva?": ("exclusive", parse_exclusive),
    "Prazo estimado": ("estimated_days", parse_days),
    "OBJETIVO": ("objective", text),
    "Área": ("area_name", lambda v: category(v, AREA)),
    "SOLICITANTE": ("requester", text),
    "DATA: INÍCIO": ("start_date", parse_date),
    "DATA: FIM": ("end_date", parse_end_date),
    "PROGRESSO %": ("progress_pct", parse_progress),
    "OBSERVAÇÃO": ("notes", text),
    "RESPONSÁVEL": ("assignee", text),
}


def transform_row(row: RawRow) -> dict[str, object]:
    result = {}
    for header, (field, convert) in FIELDS.items():
        try:
            value = convert(row.values[header])
        except ValueError as exc:
            raise ValueError(f"Linha {row.line}, {header}: valor inválido") from exc

        if header in {"ITEM", "PROJETO", "STATUS"} and value is None:
            raise ValueError(f"Linha {row.line}, {header}: campo obrigatório")
        result[field] = value
    return result