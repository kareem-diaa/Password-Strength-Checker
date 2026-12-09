# Stage 1 - Virtual Machine

Owner: Anwar Mohamed Anwar Nebeshy (VM Engineer)

## Environment
- Hypervisor: VMware Workstation 25H2
- Guest OS: Ubuntu 24.04.3 Desktop (amd64)
- Resources: 2 vCPU, 3 GB RAM, 15 GB disk, NAT network
- Stack: Nginx -> Gunicorn -> Flask, PostgreSQL 16

## Steps
1. Create the VM from the Ubuntu ISO and install Ubuntu on the virtual disk.
2. Install packages:
   sudo apt update
   sudo apt install -y python3 python3-venv python3-pip postgresql nginx git
3. Create the database user and database (pwcheck).
4. Clone the repo, create a venv, install app/requirements.txt.
5. Install pwcheck.service (this folder) in /etc/systemd/system/ and run:
   sudo systemctl daemon-reload
   sudo systemctl enable --now pwcheck
6. Install nginx-pwcheck.conf as /etc/nginx/sites-available/pwcheck,
   link it into sites-enabled, remove the default site, then:
   sudo nginx -t && sudo systemctl reload nginx
7. In VMware Virtual Network Editor (VMnet8 > NAT Settings) add
   port forwarding: host 8080 -> VM IP port 80.
8. Open http://127.0.0.1:8080 from the host browser.

## Checkpoint
- Service opens in the host browser through Nginx: done
- Service starts by itself after reboot: done

## Measurements
| Metric | Value |
|---|---|
| Ubuntu install time | about 30 min |
| Boot time until page opens | about 5 min (approx.) |
| RAM allocated | 3 GB |
| vCPU | 2 |
| Disk (allocated / actual file) | 15 GB / 7.58 GB |
| pwcheck service memory | 46.9 MB (peak 47.4 MB) |
| Response time via Nginx | about 1.6 ms |

## Notes
- The app currently does not connect to PostgreSQL yet (requirements: Flask, Gunicorn only).
- The VM IP can change after reboot; update the port-forwarding rule if so.
