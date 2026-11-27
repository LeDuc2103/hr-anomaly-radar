# ADR-001: DuckDB + Parquet Medallion Architecture Over Heavy Distributed Stack

- **Status:** Accepted
- **Date:** 2026-11-27
- **Owner:** `02-data-engineer`

## Context
The product targets Vietnamese SMEs (50–500 employees, ~100K–1M attendance events/year) operated by a 1–2 person founding team. We need fast OLAP SQL transformations, schema-drift handling, incremental loads, and zero-cost cloud deployment.

## Decision
Use **DuckDB** (in-process OLAP SQL) over **Parquet** files organized into **Medallion layers (Bronze → Silver → Gold)**, keeping all SQL in standard ANSI-compatible `.sql` files.

## Alternatives Considered
1. **Apache Spark + Airflow:** Massive operational overhead and hosting cost for single-node SME data volumes.
2. **PostgreSQL-only:** Good for OLTP/RBAC later, but slower for columnar Parquet analytics and requires a managed DB server even during early pilot demos.

## Consequences
- **Positive:** Full 126K-row pipeline runs in ~5 seconds with zero server cost; trivial deployment to Streamlit Cloud or single-container Docker; clean SQL portability.
- **Trade-offs / Risks:** DuckDB is single-writer per file—when moving to multi-tenant SaaS (`v2.0`), we will pair PostgreSQL (for auth/RBAC/audit state) with per-tenant DuckDB or ClickHouse/Postgres OLAP.
