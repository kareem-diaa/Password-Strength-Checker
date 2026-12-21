# Contribution statement

Five members, one repository. Every change arrived by pull request and was reviewed by another member, so each of us can explain the whole system.

| Member | Main responsibility | Delivered |
|---|---|---|
| Kareem Diaa | Lead · Kubernetes | Project plan and repository, database layer, integration; Stage 3 (minikube: Deployment, Service, Secret, StatefulSet, Job, probes) and Stage 4 (hybrid) |
| Yousef Walid | Application | Flask app, NIST SP 800-63B scoring, privacy rules, 23 automated tests |
| Mustafa Nabil | Containers | Dockerfile, private network, volume, and the proof that data survives |
| Anwar Mohamed | Virtual machine | Ubuntu VM, Nginx, systemd service, `vm/README.md` install steps |
| Seif Elhussein | Docs · Measurements | Report, root README, architecture diagram, Table 7, mock Q&A, 3-minute backup video |

**[CONFIRM against `git log --author` and merged pull requests before submitting; add specific PR numbers.]**

## Teamwork practices

- Branch, pull request, review, merge, each member from their own account.
- `.env` ignored and `.env.example` committed with placeholders only.
- `.gitattributes` forces Linux line endings so files edited on Windows run on the VMs and in containers.
- AI use logged in `docs/ai-usage.md`.
