# Backup and recovery

## What to back up

1. **PostgreSQL** — users, profiles, interviews, reports, evidence, jobs,
   prompts, organisations, plans and audit logs. This is the system of record.
2. **MinIO bucket** — resumes and optional voice audio. These are private.
3. **Environment/secrets** — stored in a secret manager, not in the repository.
4. **Redis** — not authoritative. Jobs are re-runnable from the `jobs` table;
   do not rely on Redis snapshots for recovery.

## PostgreSQL

```bash
docker exec <db-container> pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc \
  > backups/laycall-$(date +%F).dump

# Restore into a new database
pg_restore --clean --if-exists -d "$DB_NAME" backups/laycall-YYYY-MM-DD.dump
```

Recommended schedule: daily full backup, 7–30 day retention, monthly archive.
Test restores quarterly.

## MinIO

Use `mc mirror` to a second bucket or provider:

```bash
mc mirror --overwrite decalove/interview backup/interview
```

Restores must preserve object names exactly because `resumes.file_path` and
`voice_sessions.audio_object` store keys. A missing object yields an authorized
download failure, not data loss in the database.

## Recovery order

1. Restore PostgreSQL.
2. Restore the object bucket.
3. Start the backend (migrations are already at head for the restored schema).
4. Start the worker.
5. Check `/health/ready`.
6. Verify login, one private resume download, one interview report and one job.

## Account deletion / retention

Deletion removes database rows and best-effort storage objects. Backups may
retain deleted data until their retention window expires; document this in the
privacy policy and rotate/expire backups accordingly. LLM traces and usage events
are deleted on account deletion.

## Disaster recovery targets

This starter deployment does not claim an RPO/RTO. Define them before commercial
launch. At minimum, keep backups in a different failure domain from the primary
database and object store.