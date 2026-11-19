# ETL directory rules (loaded only when working under src/etl/)
- Every transform must be idempotent: running it twice yields identical output.
- Log row counts before and after each transform.
