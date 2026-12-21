# Password Strength Checker: One Service, Four Ways

**CET322 · Introduction to Cloud Computing · Track D – Cybersecurity**
Kareem Diaa · Yousef Walid · Mustafa Nabil · Anwar Mohamed · Seif Elhussein
Repository: github.com/kareem-diaa/Password-Strength-Checker

## 1. Goal

We deploy one small service in four ways and compare them with our own measurements: a virtual machine, containers, Kubernetes and a hybrid in which the application runs on Kubernetes and the database on the virtual machine. The service is a password strength checker. The application is the means, not the goal: because the code is identical in every stage, any difference we observe comes from the deployment model.

## 2. The service and its privacy design

People need to test a password without handing it to someone who keeps it. Attackers try public breach lists first, so a reused password falls in seconds. The service gives a strength score with advice, a breach-list warning, and anonymous statistics.

**Components.** A web app (Python 3.12, Flask, Gunicorn) and a data store (PostgreSQL 16).

**Scoring.** We follow NIST SP 800-63B: length matters most, symbols are not forced, and repeats, sequences and common words count for nothing.

**Privacy.** The application accepts POST only (a GET would put the password in the URL, server log and browser history), never echoes the password, and sends `Cache-Control: no-store`, a strict CSP and `no-referrer`; the body is limited to 4 KB. 23 automated tests check the scoring rules and the privacy rules: the page, the logs and the stored row never contain the password.

**Leak check with k-anonymity.** The app computes the SHA-256 of the password in memory only, sends the first 5 characters of the hash to the database (`WHERE prefix = '5baa6'`), and compares the returned candidates locally in constant time. Thousands of passwords share each prefix, so the query reveals nothing. The database holds about 10,000 leaked-password hashes. Only anonymous data is stored: time, length, score, label, breached yes/no and which server answered. The password and its hash are never stored, because an unsalted hash of a weak password is reversed in milliseconds.

**Failure behaviour.** If the database is down, scoring still works and the page says so; 2-second timeouts stop hangs.

## 3. Repository and workflow

One repository with a folder per stage (`app/`, `vm/`, `docker/`, `k8s/`, `hybrid/`, `docs/`). Work arrives by branch, pull request, review and merge, each member from their own account. `.env` is ignored and `.env.example` holds placeholders only. `.gitattributes` forces Linux line endings so files edited on Windows run on the VMs and in containers.

## 4. Stage 1: virtual machine

An Ubuntu 24.04 VM on VMware (2 vCPU, 3 GB RAM, 15 GB disk). Gunicorn runs as a systemd service, so it starts at boot and the operating system restarts it. Nginx is the only entry point on port 80, and VMware NAT forwards host port 8080 to it. PostgreSQL 16 runs on the same VM. The installation steps are in `vm/README.md`.

Request path: browser, port 8080 (NAT), Nginx, Gunicorn, Flask, PostgreSQL.

## 5. Stage 2: containers

The image `pwcheck:1.1` is built from `python:3.12-slim` and runs as a non-root user. Two containers share a private network `pwcheck-net`: `pwcheck-app` reaches the database by its name `pwcheck-db`. The database port is not published, so only the app can reach PostgreSQL. A volume `pgdata` keeps the data. Secrets come from an ignored `.env` file and never from the image.

Dockerfile choices: a slim base image (smaller attack surface; final image 139 MB), dependencies copied before the code (a code change reused the cached pip layer, so a rebuild took 0.12 s instead of 47.9 s), a non-root user, and a `.dockerignore` that keeps `.env` and `.git` out of the image.

**Evidence.** Deleting and recreating the database container (`docker rm -f`) left the same rows, which only the volume could keep; a plain restart would not prove it. Stopping the app container left the service down until a person ran `docker start`: containers alone do not heal themselves.

## 6. Stage 3: Kubernetes

We run Kubernetes on minikube (one node, Docker driver) in the namespace `pwcheck`. Kubernetes keeps the state we declare in YAML files and repairs differences.

| Object | Name | Purpose |
|---|---|---|
| Deployment | `pwcheck` | Keeps 2 identical app Pods (stateless) |
| Service (NodePort) | `pwcheck` | Stable entry point, port 80 to container port 8000, balances over Ready Pods |
| StatefulSet | `pwcheck-postgres` | One PostgreSQL 16 Pod with a stable name (`pwcheck-postgres-0`) |
| PVC | `data` (1 Gi) | Disk that outlives the Pod |
| Service (ClusterIP) | `pwcheck-db`, port 5432 | Internal address of the database |
| Secret | `pwcheck-db-secret` | Database name, user and password |
| Job | `pwcheck-seed` | Creates the tables and loads the leaked-password hashes once |

**Order of start.** Build the image inside minikube, create the Secret from a Git-ignored file, start PostgreSQL, run the seed Job (it is safe to repeat because existing rows are skipped), then start the app Pods. They receive traffic only after `/ready` succeeds.

**Probes.** `/health` is the liveness probe (a failure restarts the container) and `/ready` the readiness probe (a failure only removes the Pod from the Service). `/health` deliberately does not check the database, so a database failure does not restart healthy app Pods for nothing.

**Hardening.** The app Pods run as non-root (uid 1000), with a read-only root filesystem, all capabilities dropped, privilege escalation disabled, the `RuntimeDefault` seccomp profile and no service-account token. CPU and memory requests and limits are set (app: request 50m / 64Mi, limit 250m / 192Mi). A 16 Mi in-memory volume provides `/tmp`.

**Evidence from our run.**

| Test | Result |
|---|---|
| Delete an app Pod | Replacement ready in 9 s, no human involved |
| Scale 2 to 4 replicas (one command) | 4 Pods in 7 s |
| Delete `pwcheck-postgres-0` | New Pod attached the same disk; statistics unchanged |
| `kubectl exec deploy/pwcheck -- id` | uid 1000, not root |
| `touch /app/test` in the app Pod | Fails: read-only filesystem |

## 7. Stage 4: hybrid

The app files and the image are unchanged. Only the `pwcheck-db` Service changes: it has no selector, and an Endpoints object of the same name gives the address of PostgreSQL on the Stage 1 VM (port 5432). The app still reaches the database by the name `pwcheck-db`, but the traffic leaves the cluster. Access to port 5432 on the VM is restricted to the cluster with `pg_hba.conf` and the firewall. **[CONFIRM: configured and tested]**

**Proof.** Deleting every app Pod leaves the data on the VM untouched. **[CONFIRM: result and date]**

Endpoints is deprecated in newer Kubernetes versions in favour of EndpointSlice; we used Endpoints because it is simpler to explain and works on our version.

## 8. Measurements (Table 7)

Full table and method: `docs/measurements.md`. Values we have measured so far:

| Measure | VM | Containers | Kubernetes | Hybrid |
|---|---|---|---|---|
| Time to start | [TO MEASURE] | 2.2 s restart to healthy | [TO MEASURE] | [TO MEASURE] |
| Disk used | 9.5 GB of 15 GB | 139 MB app + 468 MB PostgreSQL image | same images + 1 Gi PVC | same app image |
| Memory when idle | 46.9 MB app; VM 1.5 GB used | 44.8 MiB app + 18.7 MiB DB | control plane ~458 Mi; app Pods [TO MEASURE] | [TO MEASURE] |
| App stopped | Down until admin restarts | Down until `docker start` | Replaced in 9 s | [TO MEASURE] |
| Four copies | 3 VMs + load balancer | 3 more `docker run` | 1 command, 7 s | [TO MEASURE] |

**[Fill the TO MEASURE cells and delete this note.]** The first finding is that the same app needs about 64 MiB as containers against a whole 1.5 GB guest operating system on the VM.

## 9. Cybersecurity across the stages

- **Least exposure:** only Nginx (VM) or the app port (Docker, Kubernetes) is reachable; PostgreSQL is never published (ClusterIP in Kubernetes).
- **Least privilege:** a service account on the VM; a non-root user, read-only filesystem and dropped capabilities in containers and Pods.
- **No secrets in Git:** `.env` and `k8s/secret.env` are ignored; credentials reach the app as environment variables or a Secret. The repository is public.
- **Nothing to steal:** no password or hash is stored; logs record only the request line.
- **Fails safe:** the app degrades to scoring only when the database is down.
- **Reviewed changes:** every change arrives by pull request.

A Kubernetes Secret is only base64-encoded by default; real clusters add access control and encryption at rest.

## 10. Problems and solutions

| Problem | Cause and fix |
|---|---|
| App showed "database offline" while PostgreSQL was up | The terminal had not loaded `.env`; loaded before starting. The page degraded safely. |
| App container could not reach 127.0.0.1 | Inside a container, localhost is the container itself; the app uses the name `pwcheck-db`. |
| Scripts edited on Windows failed on Linux | Windows line endings; `.gitattributes` now forces LF. |
| A restart did not prove the volume | A container keeps its layer across restarts; we deleted and recreated it instead. |
| `ErrImagePull` in minikube | The image was not inside minikube; build or pull it with `minikube image`. |
| Pod stays `0/1 Running` | Readiness failing; check the database Pod. |
| Login to the database failed | `secret.env` had Windows line endings; recreate it with LF. |

## 11. Comparison and conclusion

| | VM | Containers | Kubernetes | Hybrid |
|---|---|---|---|---|
| Resource cost | highest (whole guest OS) | lowest | containers + control plane | as Kubernetes, DB on VM |
| Self-repair | OS restarts the service | none | automatic | automatic for the app |
| Scaling | clone VMs + load balancer | manual `docker run` | one command | one command |
| Data | VM disk | volume | PVC | VM disk |
| Complexity | low | low to medium | highest | highest |

Containers give the best efficiency per copy. Kubernetes costs memory and complexity but repairs and scales the app for us. The hybrid model suits a team that already has a database server and wants to move only the stateless part.

**Limitations and next steps.** No HTTPS; no database backup; Secrets not encrypted at rest; a single database Pod (and a single-node minikube) is a single point of failure; Endpoints should move to EndpointSlice.

## 12. Use of AI

AI use is logged in `docs/ai-usage.md`. Claude helped review the Kubernetes manifests; the team applied and verified each one.
