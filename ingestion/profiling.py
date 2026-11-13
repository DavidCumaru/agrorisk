"""Perfil de colunas de uma tabela 'como veio' (VARCHAR) usando DuckDB.

Para cada coluna: nulos reais, vazios, sentinela '-', cardinalidade, quantos valores
parecem numéricos/datas no padrão brasileiro e os valores mais frequentes.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb


def _q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


@dataclass
class ColumnProfile:
    name: str
    n_rows: int
    n_null: int
    n_empty: int
    n_dash: int
    n_distinct: int
    n_numeric_br: int
    n_date_br: int
    max_len: int
    top_values: list[tuple[str, int]]

    @property
    def n_filled(self) -> int:
        return self.n_rows - self.n_null - self.n_empty - self.n_dash

    def pct(self, n: int) -> str:
        return f"{100 * n / self.n_rows:.1f}%" if self.n_rows else "-"


def profile_table(
    con: duckdb.DuckDBPyConnection,
    table: str,
    *,
    hide_values: frozenset[str] = frozenset(),
    top_k: int = 5,
    exclude: frozenset[str] = frozenset({"filename"}),
) -> list[ColumnProfile]:
    cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall() if r[0] not in exclude]
    n_rows = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    out: list[ColumnProfile] = []
    for c in cols:
        qc = _q(c)
        # Numérico BR: '1234', '-12', '0,0113', '1.234,56'. Data BR: dd/mm/aaaa.
        stats = con.execute(
            f"""
            SELECT
                count(*) FILTER (WHERE {qc} IS NULL),
                count(*) FILTER (WHERE trim({qc}) = ''),
                count(*) FILTER (WHERE trim({qc}) = '-'),
                approx_count_distinct({qc}),
                count(*) FILTER (WHERE regexp_full_match(trim({qc}),
                    '-?(\\d{{1,3}}(\\.\\d{{3}})+|\\d+)(,\\d+)?')),
                count(*) FILTER (WHERE regexp_full_match(trim({qc}), '\\d{{2}}/\\d{{2}}/\\d{{4}}')),
                coalesce(max(length({qc})), 0)
            FROM {table}
            """
        ).fetchone()
        if c in hide_values:
            top: list[tuple[str, int]] = [("<oculto: dado pessoal/sensível>", 0)]
        else:
            top = con.execute(
                f"SELECT {qc}, count(*) n FROM {table} GROUP BY 1 ORDER BY n DESC LIMIT {top_k}"
            ).fetchall()
        out.append(ColumnProfile(c, n_rows, *stats, top_values=top))
    return out


def profiles_to_markdown(profiles: list[ColumnProfile]) -> str:
    lines = [
        "| coluna | preenchido | nulo | vazio | '-' | distintos~ | num. BR | data BR "
        "| len máx | top valores |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for p in profiles:
        top = "; ".join(f"`{str(v)[:40]}` ({n})" if n else str(v) for v, n in p.top_values)
        lines.append(
            f"| {p.name} | {p.pct(p.n_filled)} | {p.pct(p.n_null)} | {p.pct(p.n_empty)} "
            f"| {p.pct(p.n_dash)} | {p.n_distinct} | {p.pct(p.n_numeric_br)} "
            f"| {p.pct(p.n_date_br)} | {p.max_len} | {top} |"
        )
    return "\n".join(lines)


def query_to_markdown(con: duckdb.DuckDBPyConnection, sql: str, max_rows: int = 60) -> str:
    rel = con.execute(sql)
    headers = [d[0] for d in rel.description]
    rows = rel.fetchmany(max_rows)
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)
