"""Metadados fiscais oficiais, somente leitura, sem inventar períodos faltantes."""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = (
    "storage/reports/official_fiscal/rreo-2022-2026-dashboard.csv",
    "storage/reports/official_fiscal/rreo-2022-2025-dashboard.csv",
    "storage/reports/official_fiscal/rreo-2025-dashboard.csv",
)
MEASURES = (
    ("Receita realizada", "receita_realizada_acumulada"),
    ("Despesa empenhada", "despesa_empenhada_acumulada"),
    ("Despesa liquidada", "despesa_liquidada_acumulada"),
    ("Despesa paga", "despesa_paga_acumulada"),
    ("Resultado orçamentário formal", "resultado_orcamentario_formal"),
    ("Margem receita × liquidada", "margem_receita_menos_liquidada"),
    ("Liquidada não paga", "liquidada_nao_paga"),
)


def fiscal_catalog(root: Path = ROOT) -> dict:
    """Mostra somente bimestres presentes em CSVs locais reconhecidos."""
    source = next((root / name for name in CANDIDATES if (root / name).is_file()), None)
    found = set()
    if source is not None:
        with source.open("r", encoding="utf-8-sig", newline="") as f:
            for index, row in enumerate(csv.DictReader(f)):
                if index >= 150000:
                    raise ValueError("Arquivo fiscal excede limite de linhas")
                try:
                    year = int(float(row.get("ano") or row.get("exercicio") or 0))
                    bimester = int(float(row.get("bimestre") or 0))
                except (ValueError, TypeError):
                    continue
                if 2022 <= year <= 2026 and 1 <= bimester <= 6:
                    found.add((year, bimester))
    return {
        "name": "RREO — Execução Orçamentária (STN/SICONFI)",
        "years": list(range(2022, 2027)),
        "bimesters": list(range(1, 7)),
        "dimensions": ["ano", "bimestre"],
        "measures": [{"label": label, "field": field} for label, field in MEASURES],
        "available": [{"ano": year, "bimestre": bimester}
                      for year, bimester in sorted(found)],
        "source": source.name if source else None,
        "status": "completo" if len(found) == 30 else "parcial",
        "note": "RREO é acumulado por bimestre: não somar períodos. "
                "RGF usa periodicidade diferente. Não inventar bimestres ausentes.",
    }
