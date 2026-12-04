import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"places", "roads", "admin_areas"}
MAX_ROWS = 500

class UnsafeSQL(Exception):
    pass

def clean(raw: str) -> str:
    s = raw.strip()
    if s.startswith("```"):
        s = s.strip("`").strip()
        if s.lower().startswith("sql"):
            s = s[3:]
    return s.strip().rstrip(";")

def validate(sql: str) -> str:
    """Return the validated SQL (unchanged) or raise UnsafeSQL."""
    try:
        stmts = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as e:
        raise UnsafeSQL(f"Could not parse SQL: {e}")
    if len(stmts) != 1 or stmts[0] is None:
        raise UnsafeSQL("Exactly one statement allowed")
    tree = stmts[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Subquery)):
        raise UnsafeSQL("Only SELECT is allowed")
    forbidden = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command, exp.Copy)
    if any(tree.find(f) for f in forbidden):
        raise UnsafeSQL("Write/DDL operations are not allowed")
    cte_names = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        if not isinstance(t.this, exp.Identifier):  # blocks read_csv(), read_parquet() etc.
            raise UnsafeSQL("Table functions are not allowed")
        if t.name not in ALLOWED_TABLES and t.name not in cte_names:
            raise UnsafeSQL(f"Table not allowed: {t.name}")
    return sql