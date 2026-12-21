# Stage 1 - Virtual Machine

Owner: Anwar Mohammed Anwar (VM Engineer)



## Environment
- Hypervisor: VMware Workstation 25H2
- Guest OS: Ubuntu 24.04.3 Desktop (amd64)
- Resources: 2 vCPU, 3 GB RAM, 15 GB disk, NAT network
- IP address: 192.168.2.131 (interface ens33, DHCP; it can change, check with `ip -4 addr show`)
- User: anwar (normal user with sudo)
- Stack: Nginx -> Gunicorn -> Flask, PostgreSQL 16
