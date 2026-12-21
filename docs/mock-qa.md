# Mock Q&A — every member should be able to answer every question

## General

**What is the project?** One password-checking service deployed four ways (VM, containers, Kubernetes, hybrid), compared with our own measurements.

**Why this application?** It is small, has two components (app and database), and a clear privacy story, so differences come from the deployment model and not from the code.

**How do you protect the password?** POST only, never echoed, `no-store`, strict CSP, no logging of the body. The database sees only a 5-character hash prefix, never the password or its full hash.

**What is k-anonymity here?** Thousands of passwords share each 5-character prefix, so the query reveals nothing. The app compares the candidates locally in constant time.

**Why not store the hash?** An unsalted hash of a weak password is reversed in milliseconds.

## Stage 1 · VM

**Why Nginx in front of Gunicorn?** Nginx is the only entry point and handles the outside connection; Gunicorn runs the Flask app.

**What does systemd give you?** The service starts at boot and is restarted by the OS if it fails.

**How does the host browser reach the VM?** VMware NAT forwards host port 8080 to the VM, Nginx listens on 80.

## Stage 2 · Containers

**Why `python:3.12-slim`?** Fewer packages, smaller attack surface; the image is 139 MB.

**Why copy `requirements.txt` before the code?** Docker caches layers: a code change reused the pip layer, so a rebuild took 0.12 s instead of 47.9 s.

**What does `-p 8000:8000` mean?** Host port : container port. `EXPOSE` only documents; `-p` opens the port.

**How do you prove the volume works?** Delete and recreate the database container (`docker rm -f`) and show the same rows. A plain restart would not prove it.

**Why can the app reach `pwcheck-db`?** Both containers are on the network `pwcheck-net`, which provides name resolution. `127.0.0.1` inside a container is the container itself.

## Stage 3 · Kubernetes

**Why Kubernetes and not only Docker?** Docker leaves a stopped app down until someone starts it. Kubernetes replaces it, scales with one command and balances the load. The cost is extra memory for the control plane.

**Deployment or StatefulSet?** The app stores nothing, so any copy can replace another. The database needs a stable name and the same disk.

**Liveness or readiness?** A failed liveness check restarts the container. A failed readiness check only removes the Pod from the Service.

**Why does `/health` not check the database?** A database failure would restart healthy app Pods for nothing.

**How does the app find the database?** By the Service name `pwcheck-db`, which cluster DNS resolves.

**Is a Secret encrypted?** No, it is only base64-encoded by default. Real clusters add access control and encryption at rest.

**Requests and limits?** A request is what the scheduler reserves; a limit is the maximum the container may use.

**What if the database Pod dies?** The new Pod attaches the same PVC, so the data stays.

**What if the database is down?** The app still scores passwords; it skips the leaked-list check and the history, and the page says so.

**What does the seed Job do?** Creates the tables and loads the leaked-password hashes once. It is safe to repeat because existing rows are skipped.

## Stage 4 · Hybrid

**What changes from Stage 3?** Only the `pwcheck-db` Service: it has no selector and an Endpoints object gives the address of PostgreSQL on the VM. The app files are unchanged.

**Why no selector?** The database is not a Pod, so there is nothing to select.

**Is Endpoints still recommended?** Newer Kubernetes versions prefer EndpointSlice; Endpoints is deprecated.

**How do you secure the VM database?** Port 5432 is opened only to the cluster, using `pg_hba.conf` and the firewall. **[CONFIRM this is configured]**

## Closing

**What would you improve?** HTTPS, a database backup, encrypted secrets. One database Pod is also a single point of failure.

**Did you use AI?** Yes. It is logged in `docs/ai-usage.md`. Claude helped review the manifests, and the team applied and verified each one.
