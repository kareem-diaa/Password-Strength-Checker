# Stage 4: Hybrid Architecture (Kubernetes + External PostgreSQL)

## Overview
This stage splits the **Password Strength Checker** into a hybrid deployment:
- **Application tier (stateless):** Flask/Gunicorn app (`pwcheck:1.1`) running as a Kubernetes `Deployment` with 2 replicas in the `pwcheck-hybrid` namespace, exposed via the `pwcheck` `NodePort` Service (`80:31567/TCP`).
- **Database tier (stateful):** PostgreSQL 18 running outside the cluster on Ubuntu (WSL2) at `172.24.202.16:5432`.

A selectorless Kubernetes `Service` (`pwcheck-db`, `ClusterIP`) paired with manual `Endpoints` points the cluster pods directly to `172.24.202.16:5432`, so `k8s/app-deployment.yaml` and `k8s/app-service.yaml` run unchanged from Stage 3.

## Placement Rationale
- **Web application in Kubernetes:** The Flask/Gunicorn service is stateless. Running it in Kubernetes enables horizontal scaling (`replicas: 2`), readiness/liveness health checks, and automatic self-healing when pods are deleted or fail.
- **PostgreSQL outside Kubernetes:** The database is stateful and benefits from persistent host storage, direct lifecycle control, and isolation from pod restarts. Any app pod can be destroyed and replaced without losing recorded password-check statistics.

## PostgreSQL Setup (Ubuntu / WSL2)
1. Start PostgreSQL and note the host IP (`172.24.202.16`):
   ```bash
   sudo service postgresql start && hostname -I

```

2. Create the database user and database:
```sql
CREATE USER pwcheck WITH PASSWORD '<STRONG_PASSWORD>';
CREATE DATABASE pwcheck OWNER pwcheck;

```


3. Configure external access in `/etc/postgresql/18/main/`:
* `postgresql.conf`: `listen_addresses = '*'`
* `pg_hba.conf`: `host all all 172.16.0.0/12 scram-sha-256`


4. Restart PostgreSQL and confirm port `5432` is listening:
```bash
sudo service postgresql restart
sudo ss -tlnp | grep 5432

```


> **Note on `ufw`:** On a dedicated Linux VM (`cloud-server-02`), `ufw` should be configured to allow TCP port `5432` only from the cluster subnet. Because this run uses WSL2, access restriction is handled through the subnet rule in `pg_hba.conf` (`172.16.0.0/12`).


5. Import the schema:
```bash
psql "postgresql://pwcheck:pwcheck@127.0.0.1:5432/pwcheck" -f app/schema.sql

```



## Kubernetes Deployment (`pwcheck-hybrid`)

```powershell
kubectl create namespace pwcheck-hybrid
kubectl apply -n pwcheck-hybrid -f hybrid/db-service.yaml
kubectl create secret generic pwcheck-db-secret -n pwcheck-hybrid `
  --from-literal=DB_NAME=pwcheck `
  --from-literal=DB_USER=pwcheck `
  --from-literal=DB_PASSWORD=<STRONG_PASSWORD>
kubectl apply -n pwcheck-hybrid -f k8s/app-deployment.yaml -f k8s/app-service.yaml
kubectl rollout status deployment/pwcheck -n pwcheck-hybrid
kubectl get pods,svc,endpoints -n pwcheck-hybrid

```

Verify connectivity to the external database from inside the cluster:

```powershell
kubectl run pg-test --restart=Never --image=postgres:18-alpine -- psql "postgresql://pwcheck:pwcheck@pwcheck-db:5432/pwcheck" -c "SELECT 1;"
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/pg-test --timeout=30s; kubectl logs pg-test
kubectl delete pod pg-test

```

Expose the web UI locally on Windows (Docker driver):

```powershell
minikube service pwcheck -n pwcheck-hybrid

```

Tunnel URL observed during testing: `http://127.0.0.1:58621` (mapped from `http://192.168.49.2:31567`).

## Verification & Persistence Proof

* **Before deletion:** `Anonymous statistics` (`/stats`) recorded `1` check (`Fair`, average length `10.0`), `Handled by: pwcheck-7f59769468-n6vmm`, footer `Served by pwcheck-7f59769468-njgxw · mode: kubernetes`.
* **Pod deletion (self-healing):**
```powershell
kubectl delete pods -l app=pwcheck -n pwcheck-hybrid
kubectl get pods -n pwcheck-hybrid

```


Both original pods (`n6vmm`, `njgxw`) were replaced by `pwcheck-7f59769468-b7bnm` and `pwcheck-7f59769468-rj9tt` (`1/1 Running`, `RESTARTS 0`, age `12s`).
* **After deletion & refresh:** `/stats` retained the exact same data (`1` check, `Fair`, average length `10.0`, `Handled by: pwcheck-7f59769468-n6vmm`) while the footer updated to `Served by pwcheck-7f59769468-rj9tt · mode: kubernetes`.

## Files

* `hybrid/db-service.yaml` — Selectorless `pwcheck-db` Service and manual `Endpoints` pointing to `172.24.202.16:5432`.
* `hybrid/hybrid-architecture.drawio` — Architecture diagram.
* `hybrid/README.md` — Setup, rationale, and verification notes.

```

## Measurements

| Metric | Result | Notes |
| --- | --- | --- |
| DB TCP connect latency (pwcheck-db:5432) | Avg **38.92 ms** (samples: 112.51, 3.1, 4.16, 3.43, 71.41 ms) | Measured from app pod to external PostgreSQL 18 on WSL2 Ubuntu (172.24.202.16:5432) |
| Pod recovery time (self-healing) | **6.56 s** | Time from deleting 1 of 2 replicas (pwcheck-7f59769468-q48rd) until rollout returned to 2/2 ready |

| Start time (0 ? 2 Ready) | **7.0 s** (6.99 s) | `kubectl scale --replicas=0` ? `2` |
| Disk space (app image) | **50.3 MB** | Compressed in containerd (`pwcheck:1.1`); DB external on WSL2 Ubuntu |
| Idle memory (Minikube node) | **1.11 GiB** (1.108 GiB / 3.809 GiB) | `docker stats --no-stream minikube` (`metrics-server` not enabled) |
| Scale to 4 replicas | **7.1 s** (7.12 s) | One command: `kubectl scale --replicas=4` |
| Breached password list | **10,001 hashes** | Loaded via `k8s/seed-job.yaml` (`pwcheck-seed`) |
