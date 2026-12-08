-- Deterministic schema signature (MNF-363). Run the same query on two databases
-- and diff the output to compare tables, columns, constraints and indexes.
-- Order/name independent for columns; names included for constraints/indexes.
select 'col ' || table_name || '.' || column_name || ' ' || data_type
       || coalesce('(' || character_maximum_length || ')', '')
       || case when is_nullable = 'NO' then ' NOT NULL' else '' end
       || coalesce(' DEFAULT ' || column_default, '') as sig
from information_schema.columns
where table_schema = 'public' and table_name <> 'alembic_version'
union all
select 'con ' || conrelid::regclass::text || ' ' || conname || ' ' || pg_get_constraintdef(oid)
from pg_constraint
where connamespace = 'public'::regnamespace and contype in ('p', 'f', 'u', 'c')
  and conrelid::regclass::text <> 'alembic_version'
union all
select 'idx ' || tablename || ' ' || indexdef
from pg_indexes
where schemaname = 'public' and tablename <> 'alembic_version'
order by 1;
