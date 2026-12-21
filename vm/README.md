# Stage 1 - Virtual Machine

Owner: Anwar Mohammed Anwar (VM Engineer)



## Environment
- Hypervisor: VMware Workstation 25H2
- Guest OS: Ubuntu 24.04.3 Desktop (amd64)
- Resources: 2 vCPU, 3 GB RAM, 15 GB disk, NAT network
- IP address: 192.168.2.131 (interface ens33, DHCP; it can change, check with `ip -4 addr show`)
- User: anwar (normal user with sudo)
- Stack: Nginx -> Gunicorn -> Flask, PostgreSQL 16

## Files in this folder

- `nginx.conf`: the Nginx site config (goes to `/etc/nginx/sites-available/pwcheck`)
- `pwcheck.service`: the systemd unit (goes to `/etc/systemd/system/pwcheck.service`)

Architecture: Browser -> Nginx :80 -> Gunicorn 127.0.0.1:8000 -> PostgreSQL 127.0.0.1:5432.
Only port 80 (and SSH) is reachable from outside.

## Steps from zero

Run everything as your normal user (not root), in ONE terminal, in order.

### 1. Install the packages

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip postgresql nginx ufw openssh-server openssl
```

### 2. Get the app and create the virtual environment

Ubuntu 24.04 refuses `pip install` outside a virtual environment, so create one first.

```bash
cd ~
git clone <repo-url> Password-Strength-Checker
cd ~/Password-Strength-Checker
python3 -m venv ~/venv
source ~/venv/bin/activate
pip install -r app/requirements.txt
```

The prompt must now start with `(venv)`. Every new terminal needs
`source ~/venv/bin/activate` again before using `pip` or `python`.

### 3. Create the database user and the database

```bash
PW=$(openssl rand -hex 16)
sudo -u postgres psql -c "CREATE USER pwcheck WITH PASSWORD '$PW';"
sudo -u postgres psql -c "CREATE DATABASE pwcheck OWNER pwcheck;"
```

Expected output: `CREATE ROLE` and `CREATE DATABASE`. The password is a random
value (`<generated with openssl rand -hex 16>`). Keep this terminal open:
`$PW` is used in the next step.

### 4. Put the settings in /etc/pwcheck.env (never in Git)

```bash
sudo tee /etc/pwcheck.env > /dev/null <<EOF
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=pwcheck
DB_USER=pwcheck
DB_PASSWORD=$PW
DEPLOY_MODE=vm
EOF
sudo chown root:$USER /etc/pwcheck.env
sudo chmod 640 /etc/pwcheck.env
```

### 5. Create the tables and load the breach list

```bash
cd ~/Password-Strength-Checker/app
set -a; source /etc/pwcheck.env; set +a
python seed_breached.py data/10k-most-common.txt
```

Expected: `Read 10001 passwords; breached_hashes now holds 10001 hashes.`

### 6. systemd service

```bash
sudo tee /etc/systemd/system/pwcheck.service > /dev/null <<EOF
[Unit]
Description=Password Strength Checker
After=network.target postgresql.service

[Service]
User=$USER
WorkingDirectory=$HOME/Password-Strength-Checker/app
EnvironmentFile=/etc/pwcheck.env
ExecStart=$HOME/venv/bin/gunicorn --workers 2 --bind 127.0.0.1:8000 app:app
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now pwcheck
sudo systemctl status pwcheck --no-pager
```

Expected: `active (running)`. Gunicorn binds to `127.0.0.1:8000` (not `0.0.0.0`),
so only Nginx can reach it. Quick check: `curl -s http://127.0.0.1:8000/ready`

### 7. Nginx

```bash
sudo tee /etc/nginx/sites-available/pwcheck > /dev/null <<'EOF'
server {
    listen 80 default_server;
    server_name _;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/pwcheck /etc/nginx/sites-enabled/pwcheck
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

`nginx -t` must say `syntax is ok` and `test is successful`.

### 8. Firewall

`openssh-server` was installed in step 1; without it the `OpenSSH` profile does
not exist. Allow SSH first so you do not lock yourself out.

```bash
sudo systemctl enable --now ssh
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw --force enable
sudo ufw status verbose
```

`--force` skips the "may disrupt SSH connections" question.
Expected: `Status: active`, with `80/tcp` and `OpenSSH` allowed.

## Verify

1. From another machine (for example the Windows host) open `http://<VM-IP>`
   (here `http://192.168.2.131`). Type `password` and press Check: the red
   "Found in a breach list" banner appears.
2. The page footer says `mode: vm`.
3. `http://<VM-IP>/stats` shows the stats page with
   `Breach list: 10001 known leaked passwords`.
4. `sudo ss -tlnp`: ports 5432 and 8000 are on `127.0.0.1` only, port 80 is
   open. (Port 22 for SSH and the system ports 53 and 631 also show up; they
   are not part of the app.)
5. After `sudo reboot`, run `systemctl is-active pwcheck nginx postgresql`
   (three times `active`) and open `/stats` again: the counts are the same.
6. `sudo systemctl stop pwcheck`, then refresh the page: Nginx shows
   502 Bad Gateway. Then `sudo systemctl start pwcheck`.

Screenshots: `docs/screenshots/stage1-browser.png`, `stage1-ports.png`,
`stage1-stats.png`.

## Troubleshooting

| Problem | Fix |
|---|---|
| `externally-managed-environment` on `pip install` | You are not in the venv. Run `source ~/venv/bin/activate`. |
| `role "pwcheck" already exists` | A previous run created it. Reset the password: `sudo -u postgres psql -c "ALTER USER pwcheck WITH PASSWORD '$PW';"` and redo step 4. |
| `Could not find a profile matching 'OpenSSH'` | `sudo apt install -y openssh-server` |
| Page shows "Something went wrong" | `curl -i http://127.0.0.1:8000/ready` and `sudo journalctl -u pwcheck -n 40 --no-pager`. The password in `/etc/pwcheck.env` must match the database user. |
| 502 Bad Gateway | `sudo systemctl status pwcheck`: the Gunicorn service is down. |
| Page does not open from Windows | Check the VM IP (`ip -4 addr show`), the VMware network mode, and `sudo ufw status`. |

## Notes

- No real password is stored in this repo. It lives only in `/etc/pwcheck.env`
  (mode 640, owner root, group = the app user).
- The Table 7 measurements (boot time, idle RAM, VM disk size, behaviour after
  `systemctl stop pwcheck`, running 4 copies) are sent separately to Seif.
