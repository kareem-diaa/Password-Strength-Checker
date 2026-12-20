# Stage 3 – Kubernetes (minikube)

**Owner:** Kareem Diaa Helal Fouad (Team Lead + Kubernetes Engineer)

The same app image as Stage 2 (`pwcheck:1.1`, built from `app/Dockerfile`) runs on a local Kubernetes cluster.
We declare the desired state in YAML (2 app replicas, 1 PostgreSQL with its own disk, credentials in a Secret)
and Kubernetes keeps reality matching it: a deleted Pod is replaced, and scaling is one command.

## Architecture

```
Browser ──> minikube service tunnel (127.0.0.1:<port>)
              │
              ▼
   Service "pwcheck" (NodePort 80 → 8000)        namespace: pwcheck
      │ load-balances across READY Pods
      ├──> Pod pwcheck-…  (Gunicorn + Flask, uid 1000)  ┐  Deployment "pwcheck"
      └──> Pod pwcheck-…  (Gunicorn + Flask, uid 1000)  ┘  → ReplicaSet → 2 Pods
              │  DB_HOST=pwcheck-db (cluster DNS)
              ▼
   Service "pwcheck-db" (ClusterIP 5432, internal only)
              ▼
   Pod pwcheck-postgres-0 (StatefulSet) ── PVC data-pwcheck-postgres-0 (1 Gi)

   Secret "pwcheck-db-secret": DB_NAME, DB_USER, DB_PASSWORD (created from a git-ignored file)
   Job "pwcheck-seed": runs once, creates the tables and loads 10,001 breached-password hashes
```

## Files

| File | Kubernetes objects | Purpose |
|------|--------------------|---------|
| `namespace.yaml` | Namespace `pwcheck` | Keeps the project apart from other workloads |
| `secret.env.example` | (template) | Key names for the Secret; real file `secret.env` is git-ignored |
| `postgres.yaml` | Service `pwcheck-db` (ClusterIP) + StatefulSet `pwcheck-postgres` + PVC template | Database with a disk that outlives the Pod |
| `seed-job.yaml` | Job `pwcheck-seed` | Applies `schema.sql` and loads the breach list (idempotent) |
| `app-deployment.yaml` | Deployment `pwcheck` (2 replicas) | The app, with probes, resource limits and hardening |
| `app-service.yaml` | Service `pwcheck` (NodePort) | Stable entry point; load-balances across ready Pods |

## Prerequisites

- Docker Desktop running; minikube (docker driver) and kubectl installed on Windows
- Tested with: minikube v1.39.0, Kubernetes v1.37.0, containerd 2.3.4, Windows 11, PowerShell
- Run all commands from the repository root

## Reproduce from zero (PowerShell)

```powershell
# 1. Cluster and namespace
minikube start --driver=docker
kubectl apply -f k8s\namespace.yaml
kubectl config set-context --current --namespace=pwcheck

# 2. Images inside minikube (minikube uses its own containerd, not Docker Desktop's images)
minikube image build -t pwcheck:1.1 app/
minikube image pull postgres:16

# 3. Secret: random password written to a git-ignored file, never shown on screen
$p = [guid]::NewGuid().ToString('N')
[IO.File]::WriteAllText("$PWD\k8s\secret.env", "DB_NAME=pwcheck`nDB_USER=pwcheck`nDB_PASSWORD=$p`n")
Remove-Variable p
git check-ignore -v k8s\secret.env                       # must print the *.env rule
kubectl create secret generic pwcheck-db-secret --from-env-file=k8s\secret.env
kubectl describe secret pwcheck-db-secret                # 7, 7 and 32 bytes = no hidden \r

# 4. Database
kubectl apply -f k8s\postgres.yaml
kubectl rollout status statefulset/pwcheck-postgres --timeout=180s

# 5. Tables + breach list
kubectl apply -f k8s\seed-job.yaml
kubectl wait --for=condition=complete job/pwcheck-seed --timeout=180s
kubectl logs job/pwcheck-seed                            # "breached_hashes now holds 10001 hashes"

# 6. App + Service
kubectl apply -f k8s\app-deployment.yaml -f k8s\app-service.yaml
kubectl rollout status deployment/pwcheck --timeout=180s

# 7. Open in the browser (keep this window open: Docker driver on Windows needs the tunnel)
minikube service pwcheck -n pwcheck
```

## Verify

```powershell
kubectl get deploy,rs,pods,svc,pvc -o wide
kubectl exec deploy/pwcheck -- id                 # uid=1000(appuser): not root
kubectl exec deploy/pwcheck -- ls -a /app         # no .env in the image
kubectl exec deploy/pwcheck -- touch /app/test    # fails: Read-only file system
```

In the browser: `password` shows the breach banner (Very Weak, 5/100); the footer shows
`Served by pwcheck-<hash>-<id> · mode: kubernetes`; `/ready` returns `{"status":"ready"}`.

## Demonstrations (results from our run, 20 Dec 2026)

| Demo | Command | Result |
|------|---------|--------|
| Load balancing | check several passwords, open `/stats` | "Handled by" lists 5 different Pod names over the session (screenshot `stage3-loadbalancing.png`) |
| Self-healing | `kubectl get pods -l app=pwcheck -w` + `kubectl delete pod <pod>` | Replacement Pod created immediately, Ready (1/1) after **9 s**; the other replica kept serving |
| Scaling 2 → 4 | `kubectl scale deployment pwcheck --replicas=4` | 2 new Pods Ready after **7 s** |
| DB Pod deleted | `kubectl delete pod pwcheck-postgres-0` | StatefulSet recreated it with the **same PVC** (PVC age unchanged); `/stats` still showed the same 2 checks |
| All app Pods deleted | `kubectl delete pod -l app=pwcheck` | 2 new Pods Ready after **8 s**; data intact (it lives in PostgreSQL) |

Deleted app Pods show `Completed`: Kubernetes sent SIGTERM and Gunicorn shut down cleanly (exit code 0).

## Measurements (Table 7, Kubernetes column)

| Measure | Value | Command |
|---------|-------|---------|
| Time to start | **8.9 s** from 0 to 2 Ready replicas (cluster already running) | `Measure-Command { kubectl scale deployment pwcheck --replicas=2; kubectl rollout status deployment/pwcheck }` |
| Disk | `pwcheck:1.1` 50.3 MB, `postgres:16` 166 MB (compressed sizes as listed by containerd); database data on the PVC 65 MB | `minikube image ls --format table`, `du -sh` in the DB Pod |
| Idle memory | App 44 Mi per Pod (88 Mi for 2) + PostgreSQL 21 Mi = **109 Mi** for our workload; control plane and add-ons **458 Mi**; whole minikube node **1.25 GiB** (also runs the lab's mongo/webapp Pods in `default`) | `kubectl top pods`, `kubectl top pods -n kube-system`, `docker stats --no-stream minikube` |
| App stopped | **Self-heals**: replacement Ready in 9 s, service keeps answering through the other replica | `kubectl delete pod` |
| Four copies | **One command**, new Pods Ready in 7 s, load-balanced automatically | `kubectl scale … --replicas=4` |

## Security choices

- **Secret, not YAML:** credentials live in a Kubernetes Secret created from a git-ignored file; only `secret.env.example` is committed. A Secret is base64-encoded, **not encrypted**; real clusters add RBAC and encryption at rest in etcd.
- **Database not exposed:** `pwcheck-db` is ClusterIP, reachable only inside the cluster.
- **Container hardening:** non-root (uid 1000), `allowPrivilegeEscalation: false`, all Linux capabilities dropped, read-only root filesystem (only an in-memory `/tmp`), seccomp `RuntimeDefault`, no service-account token mounted.
- **Resource limits:** each Pod has CPU/memory requests and limits, so one Pod cannot starve the node.
- **Probes:** liveness `/health` (never touches the DB; failure → restart) and readiness `/ready` (DB reachable; failure → removed from the Service, no restart). `failureThreshold: 6` keeps the app in the Service during a short DB restart, since the app keeps scoring without the DB (graceful degradation).
- **Limit we admit:** the lab serves plain HTTP. POST keeps the password out of URLs and logs but is not encryption; only HTTPS protects it in transit.

## Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `connection refused 127.0.0.1:<port>` from kubectl | minikube stopped (e.g. after a reboot): `minikube start` |
| `ErrImagePull` | Image not inside minikube or tag `latest` used: `minikube image build/pull`, fixed tag, `imagePullPolicy: IfNotPresent` |
| Login fails / secret sizes 8 or 33 bytes | `secret.env` saved with CRLF: recreate it with LF |
| Pods `0/1 Running` | Readiness failing: `kubectl describe pod <pod>`, check that `pwcheck-db` is Ready |
| Seed Job fails | `kubectl logs job/pwcheck-seed`; re-run with `kubectl delete job pwcheck-seed` then apply again |
| Browser cannot open `192.168.49.2:<nodePort>` | Docker driver on Windows: use `minikube service pwcheck -n pwcheck` and keep the window open |

## Screenshots (`docs/screenshots/`)

| File | Shows |
|------|-------|
| `stage3-cluster-start.png` | minikube restart, context, namespace, image inside minikube |
| `stage3-secret.png` | Secret created from a git-ignored file (sizes only, no values) |
| `stage3-postgres.png` | StatefulSet Ready, PVC Bound, ClusterIP Service, Postgres log |
| `stage3-seed.png` | Seed Job complete, 2 tables, 10,001 hashes |
| `stage3-objects.png` | Deployment → ReplicaSet → 2 Pods, both Services |
| `stage3-hardening.png` | uid 1000, no `.env` in the image, read-only filesystem |
| `stage3-app.png`, `stage3-app-strong.png`, `stage3-ready.png` | App in the browser (breach banner, footer with Pod name), readiness endpoint |
| `stage3-stats.png`, `stage3-loadbalancing.png` | `/stats` "Handled by" showing several Pods |
| `stage3-selfheal.png`, `stage3-stats-after-selfheal.png` | Deleted Pod replaced; site still answering |
| `stage3-scale4.png`, `stage3-demos-terminal.png` | Scaling 2 → 4, DB Pod deletion with unchanged PVC, start-time measurement |
| `stage3-data-survives.png` | `/stats` unchanged after the DB Pod was deleted |
| `stage3-measurements.png` | Image sizes, PVC usage, `kubectl top pods`, node memory |
