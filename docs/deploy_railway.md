# Deploying the prototype on Railway

> Decision and limits: [ADR 0008](decisions/0008-railway-hosting-of-the-prototype.md). The local
> database stays the source of truth. Railway gets the frozen app and a read-only copy of the
> outputs it shows. Never put a connection string in a committed file, on a command line, or in
> chat. Pass secrets on stdin, and mask passwords in any output (`sed -E 's#//([^:/]+):[^@]+@#//\1:****@#g'`).

**Current deployment (2026-11-03):** Railway account, project
`talented-rebirth`, environment `production`, region US West (`sfo`).

## What runs where

| Service | Image | Reachable from | Holds |
|---|---|---|---|
| `MongoDB` | `mongo:8.0`, 500 MB volume | Private network + SSH only (no TCP proxy) | `schedule_guard`: test-split `predictions` (71,688), `explanations` (17,922), `models` (12), `feature_importance` (108), with their validators and indexes; read-only user `sg_app` |
| `app` | `Dockerfile` (this repo), port 8080 | **Public:** https://app-production-f93b.up.railway.app (added 2026-11-04, ADR 0008); also SSH | Nothing. Variables: `MONGO_APP_URI` (`sg_app` @ `mongodb.railway.internal`), `MONGO_DB_NAME` |

## View the app

Open https://app-production-f93b.up.railway.app. To take the public link down again:
`railway domain delete app-production-f93b.up.railway.app --service app`.

For SSH access (optional) you need an SSH key registered with that Railway account. Each key can be registered to only
one Railway account, so this machine uses a dedicated key, `~/.ssh/railway_schedule_guard`.

```bash
railway ssh config --service app --alias sg-app --identity-file ~/.ssh/railway_schedule_guard
ssh -N -L 8502:localhost:8080 sg-app      # leave running; Ctrl-C to close
```

Then open http://localhost:8502.

## Redeploy the app after a code fix

```bash
railway up --service app --detach -m "<what changed>"
railway deployment list --service app --json   # wait for SUCCESS
```

## Rebuild the data copy from scratch

1. **Export locally** (about 10 MB gzipped; local MongoDB running). `src.yaml` holds
   `uri: "<MONGO_URI>"`, mode 600, outside the repository:

   ```bash
   for c in models feature_importance explanations; do
     mongodump --config=src.yaml --db=schedule_guard --collection=$c --gzip --out=dump --quiet
   done
   mongodump --config=src.yaml --db=schedule_guard --collection=predictions \
     --query='{"split":"test"}' --gzip --out=dump --quiet
   ```

2. **Load it over SSH** (`sg-mongo` = `railway ssh config --service MongoDB --alias sg-mongo …`).
   `COPYFILE_DISABLE=1 --no-xattrs` stops macOS adding `._*` files that `mongorestore` rejects:

   ```bash
   COPYFILE_DISABLE=1 tar --no-xattrs -czf - dump | ssh sg-mongo \
     'mkdir -p /tmp/sg && tar -xzf - -C /tmp/sg && mongorestore --uri "$MONGO_URL" --gzip --dir /tmp/sg/dump; rm -rf /tmp/sg'
   ```

3. **Build the indexes.** The volume is below MongoDB's 500 MB free-space minimum for index
   builds, so lower it only while building:
   `db.adminCommand({setParameter: 1, indexBuildMinAvailableDiskSpaceMB: 100})`. Create the
   indexes listed in `docs/data_model.md` for the four collections, then set the minimum back
   to 500.
4. **Create `sg_app`** on `schedule_guard` with the `read` role only, as `make db-app-user`
   does. Check that a write is refused (code 13).
5. **Check the copy:** dump it back over SSH (`mongodump --authenticationDatabase=admin --db=schedule_guard --archive --gzip`),
   restore it into a temporary local database, and compare every document's BSON with the
   local source. Expect 0 differences, then drop the temporary database.
6. **Point the app at it:** pipe the URI into
   `railway variable set MONGO_APP_URI --stdin --service app`, and set
   `MONGO_DB_NAME=schedule_guard`.

## Removing it

Delete the `app` service and the `schedule_guard` database in `talented-rebirth` (or the whole
project, if it was created only for this). Then remove the SSH key with
`railway ssh keys remove`. Record the date in the data-governance statement.

Maintained by Group 11
