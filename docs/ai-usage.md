# AI Tool Usage Log

Required by the course: AI use must be declared in the report, and every member must be able to explain the submitted work.

| Date | Member | Tool | What it was used for | What we changed / verified |
|------|--------|------|----------------------|----------------------------|
| 2026-11-21 | Mustafa Nabil Abdelraheem | Claude | Stage 2: explaining Docker concepts, drafting the Dockerfile and the run commands, planning the volume tests | Ran every command myself on cloud-server-01 and read each output. Tested the volume by deleting the container, not only restarting it, because a restart alone does not prove the volume. |
| 2026-12-02 | Kareem Diaa Helal Fouad | Claude | App database layer (db.py, schema.sql, seed script, /stats, /ready), Stage 2 re-run with the real app, measurement commands | Ran every command myself, tested the app (23 unit tests) and checked the stored rows contain no password or hash |
| 2026-12-20 | Kareem Diaa Helal Fouad | Claude | Stage 3: reviewing and correcting the Kubernetes manifests, step-by-step deployment, demo and measurement commands, k8s/README.md | Applied each manifest myself, verified every result from kubectl output and the browser (self-healing, scaling, PVC persistence, non-root, read-only filesystem); measurements are from our own cluster |
