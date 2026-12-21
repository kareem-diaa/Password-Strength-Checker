# Measurements (Report Table 7)

All values measured by the team on our own machines. Each owner measures their stage; Seif compiles.

**Test machine:** ASUS TUF laptop, x64, 16 GB RAM, Windows 11. Docker Desktop (WSL2 backend);
minikube v1.39.0 (docker driver, Kubernetes v1.37.0, containerd); VMware Workstation for the VMs.

## Table 7

| Measure | VM (Stage 1) | Containers (Stage 2) | Kubernetes (Stage 3) | Hybrid (Stage 4) |
|---------|--------------|----------------------|----------------------|------------------|
| Time to start the service | _TBD (boot → page)_ | **2.2 s** (`docker restart` → `/health` 200) | **8.9 s** (0 → 2 Ready replicas) | **7.0 s** (0 ? 2 Ready replicas) |
| Disk space used | _TBD_ (old run: 9.5 GB VM disk) | App image **139 MB** + `postgres:16` 468 MB (uncompressed, Docker) | App image **50.3 MB** + `postgres:16` 166 MB (compressed, containerd) + DB data 65 MB on PVC | App image **50.3 MB** (compressed, containerd) + external PostgreSQL 18 on WSL2 Ubuntu |
| Memory used when idle | _TBD_ (old run: Gunicorn service 46.9 MB) | App **44.8 MiB** + DB 18.7 MiB ≈ **64 MiB** | App 2 × 44 Mi + DB 21 Mi = **109 Mi**; control plane **458 Mi**; whole node **1.25 GiB** | Minikube node **1.11 GiB** (1.108 GiB); DB external on WSL2 Ubuntu (`metrics-server` disabled) |
| Behaviour when the app is stopped | _TBD_ (expected: Nginx 502 until `systemctl start`) | **Down** (`ERR_CONNECTION_REFUSED`) until someone runs `docker start` | **Self-heals**: replacement Pod Ready in 9 s, service keeps answering | **Self-heals**: replacement Pod Ready in **6.56 s** |
| Effort to run four copies | _TBD_ (3 more VMs or processes + load balancer config) | 3 more `docker run` with different ports, no built-in load balancing | **One command** (`kubectl scale --replicas=4`), Ready in 7 s, load-balanced by the Service | **One command** (`kubectl scale --replicas=4`), Ready in **7.1 s** |

Notes for the discussion:
- Docker reports image sizes uncompressed, containerd (inside minikube) reports compressed sizes, so the same image shows 139 MB vs 50.3 MB. It is the same image.
- The app process itself uses the same memory in Docker (44.8 MiB) and in a Pod (44 Mi). The extra cost of Kubernetes is the control plane (~458 Mi) and the node overhead, not the app.
- The minikube node figure also includes the lab's mongo/webapp Pods in the `default` namespace.

## How we measure

| Measure | VM | Containers | Kubernetes / Hybrid |
|---------|----|-----------|---------------------|
| Start time | boot → `/health` returns 200 | `docker restart` → `/health` 200 | `Measure-Command { kubectl scale … --replicas=2; kubectl rollout status … }` from 0 replicas |
| Disk | VM disk file size | `docker images` | `minikube image ls --format table`, `du -sh` on the PVC |
| Idle memory | `free -m` in the VM | `docker stats --no-stream` | `kubectl top pods` (metrics-server), `docker stats minikube` |
| App stopped | `systemctl stop pwcheck` → ? | `docker stop` → ? | `kubectl delete pod` → replaced |
| Four copies | more VMs / processes + load balancer | 3 more `docker run` + ports | `kubectl scale --replicas=4` |

## Raw log

| Date | Stage | Measure | Value | Command | By |
|------|-------|---------|-------|---------|----|
| 2026-12-03 | Containers | Start | 2.2 s | `time (docker restart pwcheck-app && until curl -sf localhost:8000/health; do sleep 0.2; done)` | Kareem |
| 2026-12-03 | Containers | Disk | 139 MB (app), 468 MB (postgres:16) | `docker images` | Kareem |
| 2026-12-03 | Containers | Idle memory | 44.8 MiB app, 18.7 MiB DB | `docker stats --no-stream` | Kareem |
| 2026-12-03 | Containers | Build | 23.1 s first build; 0.12 s cached rebuild | `docker build` | Kareem |
| 2026-12-20 | Kubernetes | Start | 8.9 s (0 → 2 Ready) | `Measure-Command { kubectl scale …; kubectl rollout status … }` | Kareem |
| 2026-12-20 | Kubernetes | Disk | 50.3 MB app, 166 MB postgres (compressed); 65 MB DB data | `minikube image ls --format table`; `du -sh /var/lib/postgresql/data` | Kareem |
| 2026-12-20 | Kubernetes | Idle memory | 44 Mi + 44 Mi app, 21 Mi DB; kube-system 458 Mi; node 1.25 GiB | `kubectl top pods`; `kubectl top pods -n kube-system`; `docker stats --no-stream minikube` | Kareem |
| 2026-12-20 | Kubernetes | App stopped | Replacement Ready in 9 s | `kubectl get pods -w` + `kubectl delete pod` | Kareem |
| 2026-12-20 | Kubernetes | Four copies | 1 command, Ready in 7 s | `kubectl scale deployment pwcheck --replicas=4` | Kareem |


| 2026-12-21 | Hybrid | Start | 7.0 s (0 ? 2 Ready) | `kubectl scale deploy pwcheck -n pwcheck-hybrid --replicas=0` then `2` | Mustafa |
| 2026-12-21 | Hybrid | Disk | 50.3 MB app (compressed) + external WSL2 PostgreSQL 18 | `minikube image ls --format table` | Mustafa |
| 2026-12-21 | Hybrid | Idle memory | Minikube node 1.11 GiB (metrics-server disabled) | `docker stats --no-stream minikube` | Mustafa |
| 2026-12-21 | Hybrid | App stopped | Replacement Ready in 6.56 s | `kubectl delete pod` + `kubectl rollout status` | Mustafa |
| 2026-12-21 | Hybrid | Four copies | 1 command, Ready in 7.1 s | `kubectl scale deploy pwcheck -n pwcheck-hybrid --replicas=4` | Mustafa |
| 2026-12-21 | Hybrid | DB TCP connect | Avg 38.92 ms (112.51, 3.1, 4.16, 3.43, 71.41 ms) | Python socket connect to `pwcheck-db:5432` | Mustafa |
