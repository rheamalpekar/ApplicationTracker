"""Additive schema migration; optional copy from SQLite into an empty Postgres database."""
import argparse
from sqlalchemy import create_engine,select,insert
from ledger import metadata,users,applications
from src import telemetry
def migrate(url):
    engine=create_engine(url)
    metadata.create_all(engine)
    return engine
def main():
    p=argparse.ArgumentParser();p.add_argument("--database-url",required=True);p.add_argument("--from-sqlite");a=p.parse_args()
    target=migrate(a.database_url)
    if a.from_sqlite:
        source=create_engine(a.from_sqlite)
        with source.connect() as src,target.begin() as dst:
            for table in (users,applications,telemetry.runs,telemetry.drafts,telemetry.edits,telemetry.events):
                if dst.execute(select(table).limit(1)).first():raise ValueError("Target must be empty")
            from sqlalchemy import inspect
            available=inspect(source).get_table_names()
            for table in (users,applications,telemetry.runs,telemetry.drafts,telemetry.edits,telemetry.events):
                if table.name not in available:continue
                rows=[dict(r) for r in src.execute(select(table)).mappings()]
                if rows:dst.execute(insert(table),rows)
        print("Copied accounts, applications and telemetry. Sessions intentionally expire; sign in again.")
    else:print("Additive schema ready; existing rows preserved.")
if __name__=="__main__":main()
