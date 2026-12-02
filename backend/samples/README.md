# Sample databases

PostgreSQL dumps (custom format) of the demo data. Load one with:

```bash
scripts/load_sample_db.sh showcase     # full demo: ranking showcase, edge-case lab, cases, billing, privacy
scripts/load_sample_db.sh scale_20k    # 20,000 applicants on one project
scripts/load_sample_db.sh scale_1lakh  # 1,00,000 applicants on one project
```

The script replaces the current database (`fmc` in Docker, or `DATABASE_URL`), runs any newer migrations and clears the cache. What each database contains and how to sign in: [../docs/SAMPLE_DATA.md](../docs/SAMPLE_DATA.md).

Rebuild them after model changes:

```bash
python manage.py seed_demo --reset --with-cases && python manage.py seed_edge_cases
pg_dump -Fc --no-owner --no-privileges -f samples/showcase.dump fmc
```
