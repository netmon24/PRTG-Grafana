> This page is a copy of `docs/en/deployment.md` in the repository. Please make changes there; the wiki is regenerated from it.

# Deploying on a server

Deutsch: [Ausrollen](Ausrollen)

This guide installs PRTG-Grafana on a server where **Docker is already running**. There are two ways to do it: with the command line (way A) or with **Portainer** (way B). Both pull the ready-made images from the GitHub registry. Nothing is built on the server, and you do not need the source code.

> **Requirement for any use outside a test network: TLS.** You sign in to the portal with a password and enter API keys of your PRTG servers there. Over `http` both travel unencrypted across the network. Therefore run the portal on `0.0.0.0` only after you have completed section 7 (your own certificate, Let's Encrypt, or a proxy in front). Plain `http` is meant for a machine in a lab or for a demonstration.

**What was tested:** On 13.11.2026 the guide was worked through in a fresh, empty Docker (Docker 29.9.3 with Compose 5.7.1, ARM64): log in to the registry, pull the image, start with Docker (way A) and with Portainer 2.45.3 (way B), create a customer and a PRTG server in the portal, look at and check the organization and dashboards in Grafana, and confirm that data arrives. Way B was also clicked through in the browser (administrator, registry, stack with web editor and environment variables, update with re-pull); sections 4 and 7 follow this interface. A Linux server with an Intel/AMD processor (Debian 13, x86-64, Docker 29.5.3 with Portainer 2.39.3 and other services already running) was also deployed and updated on 13.11.2026, there through the Portainer API instead of the interface; the notes on this are in sections 1, 2, 6 and 9. **Not tested:** the setup with a real domain and the interface of Portainer 2.39. Places where a value is only an estimate are marked as "estimate".

## 1. Requirements

| What | Value |
|---|---|
| Server | Linux with x86-64 or ARM64 (the image exists for both) |
| Docker | Docker Engine 24 or newer with the Compose plugin (`docker compose`, not `docker-compose`) (estimate for the minimum version) |
| Memory, disk space | 2 GB RAM, 10 GB disk space to start with; space requirements and extrapolation are in the operator handbook (section "Limits of this version", size and hardware). The space grows with the number of sensors and the retention time |
| Space for the images | at least 3 GB free for the three images alone (collector, InfluxDB, Grafana; Grafana is the largest at about 1.4 GB). If `/var` is on its own small partition (Debian installer), at least 5 GB free |
| Network | The server reaches the PRTG core on port 1616 and `ghcr.io` on port 443 |
| Time | Time synchronization active (NTP), otherwise timestamps and certificates do not match |

Check whether Docker is installed:

```bash
docker version
docker compose version
```

If Docker is missing, first follow the official installation guide for your distribution: `https://docs.docker.com/engine/install/`. After that, `sudo systemctl enable --now docker` makes Docker start again after a server reboot. The services then start again on their own (`restart: unless-stopped`).

Check the free space before you start, otherwise pulling the images aborts (section 9):

```bash
df -h /var/lib/docker /var/lib/containerd
```

### Server with other services already running

If the host already runs other software (Grafana, InfluxDB, Portainer), check the used ports beforehand. The defaults of Grafana (3000) and InfluxDB (8086) are often taken there:

```bash
ss -ltn
docker ps --format '{{.Names}}  {{.Ports}}'
```

Without command-line access, the Docker API of Portainer returns the same list (`containers/json`). For ports that are taken, choose other values in the `.env` or in the environment variables of the stack. Example from a tested server where 3000, 8086, 8000 and 9443 were taken:

| Variable | Default | Example |
|---|---|---|
| `GRAFANA_PORT` | 3000 | 3100 |
| `INFLUX_PORT` | 8086 | 18086 (with `INFLUX_BIND=127.0.0.1`) |
| `PORTAL_PORT` | 8088 | 8088 (free) |
| `ACME_HTTP_PORT` | 80 | 80 (free) |

**Watchtower:** If Watchtower runs on the host, whether our containers are affected depends on its mode. In "monitor only" mode (`WATCHTOWER_MONITOR_ONLY=true`) it restarts nothing. If it should never touch our services in continuous operation, set the label `com.centurylinklabs.watchtower.enable=false` on the services. Note that the version is pinned through `PRTG_GRAFANA_VERSION` (section 6) and that an automatic switch to new images should not replace controlled operation anyway.

## 2. Set up access to the registry (once)

The images are at `ghcr.io/netmon24/prtg-grafana`. **If the package is public, skip this section** and go straight to section 3. If it is private, whoever pulls the images needs an **access token (classic)** from GitHub:

1. GitHub, Settings, Developer settings, **Personal access tokens (classic)**, create a new token with only the `read:packages` permission. Set an expiry date.
2. If the organization is protected by SSO: authorize the token for `netmon24` under **Configure SSO**.
3. The account must have read access to the package. The package is linked to the repository, so read access to the repository `netmon24/PRTG-Grafana` is enough.

The name of the token does not matter. It is never stored in files, only in the Docker login.

**Do not store the token in Portainer:** If you do not want the token in the Portainer database, do not add a registry. Pull the images once beforehand instead, either with `docker login ghcr.io` on the host and `docker compose pull`, or through the Docker API of Portainer with the header `X-Registry-Auth` (base64url of user, token and `ghcr.io`). The price: **every update needs another pull with the token** before the stack is updated.

## 3. Way A: Docker on the command line

**Log in** (the token comes through standard input so that it does not end up in the shell history):

```bash
echo "$GITHUB_TOKEN" | docker login ghcr.io -u <GitHub-user> --password-stdin
```

**Get the files.** `docker-compose.yml` and `.env.example` are enough:

```bash
sudo mkdir -p /opt/prtg-grafana && sudo chown "$USER" /opt/prtg-grafana
cd /opt/prtg-grafana
git clone https://github.com/netmon24/PRTG-Grafana.git .
```

(`git clone` asks for a user name and the token as the password. Alternatively, download both files individually from GitHub.)

**Create `.env`:**

```bash
cp .env.example .env
```

Set the required values. Generate random values with `openssl rand -hex 24`:

| Variable | Meaning |
|---|---|
| `GRAFANA_ADMIN_PASSWORD` | Password of the Grafana administrator |
| `INFLUX_ADMIN_PASSWORD` | Password of the InfluxDB administrator |
| `INFLUX_ADMIN_TOKEN` | Administrator token of InfluxDB, 48 random characters are enough |
| `PORTAL_ADMIN_PASSWORD` | Password for signing in to the portal |
| `PORTAL_SECRET_KEY` | encrypts the API keys in the portal, **never change it after first use**, keep it safe |

**Characters in values:** Do not use a dollar sign (`$`) in passwords. Docker Compose and Portainer read it as the start of a variable and cut off the rest. Random values from `openssl rand -hex 24` are not a problem.

**Changing passwords later:** `GRAFANA_ADMIN_PASSWORD` and `INFLUX_ADMIN_PASSWORD` apply only at the very first start of the respective database. A new value in the `.env` does **not** change the password in the service. Change it in the service first (Grafana: `docker compose exec grafana grafana cli admin reset-admin-password '<new>'`; InfluxDB: `docker compose exec influxdb influx user password --name admin --password '<new>'`) and then enter the same value in the `.env`, because the portal uses it to sign in to Grafana. The portal password (`PORTAL_ADMIN_PASSWORD`) also applies only until it is changed in the portal under **Settings**. `INFLUX_ADMIN_TOKEN` cannot be changed afterwards through the `.env`.

**Retention:** `INFLUX_RETENTION_DAYS` applies to newly created buckets. For existing ones, the portal extends the retention at the next start and when a customer is saved. It does not shorten it, because that deletes data; do that by hand in InfluxDB (`influx bucket update`).

Almost always needed on a server:

| Variable | Purpose |
|---|---|
| `PORTAL_BIND=0.0.0.0` | Otherwise the portal is reachable only on the server itself (default `127.0.0.1`). Outside a test network only together with TLS (section 7). |
| `PRTG_GRAFANA_VERSION` | Which version runs. Without an entry, the version of the Compose file applies. Pin it for production. |

By default Grafana listens on all interfaces (port 3000, `GRAFANA_PORT`; local only with `GRAFANA_BIND=127.0.0.1`), InfluxDB only locally (`INFLUX_BIND`). **The response server for Let's Encrypt also occupies port 80 of the server** (`ACME_HTTP_PORT`, `ACME_HTTP_BIND`); it answers only open challenges and returns 404 otherwise. If port 80 is taken or should stay closed, set `ACME_HTTP_BIND=127.0.0.1`. Open the portal and Grafana to the network only after you have set up TLS in section 7 or a proxy is in front.

**Check and start:**

```bash
docker compose config --quiet && echo "File is valid"
docker compose pull
docker compose up -d
docker compose ps
```

`docker compose ps` shows four services: `influxdb`, `grafana`, `collector`, `portal`. InfluxDB and Grafana are "healthy" after about a minute. The `setup` service is not among them; the portal takes care of the setup.

Continue with section 5.

## 4. Way B: Portainer

The labels are the English texts of Portainer 2.45.3. Other versions differ slightly.

**Portainer itself, if new:** Newer Portainer versions (tested 2.45.3) ask for a **setup token** during first setup. It is in the log of the Portainer container: `docker logs portainer 2>&1 | grep setup_token`. Paste it on the setup page before you create the administrator. After that, Portainer asks about **Edge Compute**: **Skip**. In **Quick Setup** choose **Get Started**.

**Add the registry in Portainer:**

1. In the menu on the left under Administration, **Registries**, then **Add registry**, provider **Custom registry**.
2. Name `ghcr`, Registry URL `ghcr.io`, switch **Authentication** on, Username = GitHub user, Password = the token from section 2.
3. **Add registry**. Portainer uses the login automatically when an image `ghcr.io/…` is pulled.

**Create the stack:**

1. On the start page click the environment **local**, in the menu on the left **Stacks**, then **Add stack**.
2. Name: `prtg-grafana`. The name becomes the prefix of the volumes (section 8).
3. **Build method: Web editor**. Copy the content of the file `docker-compose.yml` into it. It contains no `build`, because it only pulls images, so it works in the web editor.
4. Under **Environment variables** enter the values from the table in section 3: the five required values `GRAFANA_ADMIN_PASSWORD`, `INFLUX_ADMIN_PASSWORD`, `INFLUX_ADMIN_TOKEN`, `PORTAL_ADMIN_PASSWORD`, `PORTAL_SECRET_KEY`, plus `PORTAL_BIND=0.0.0.0` and `PRTG_GRAFANA_VERSION`. With **Advanced mode** you paste several lines in the format `NAME=value` at once, and **Simple mode** switches back so that they appear as individual fields. With **Load variables from .env file** you load a finished `.env`.
5. **Deploy the stack**. If a required value is missing, Portainer aborts with the text from the Compose file, for example "PORTAL_SECRET_KEY is missing in the .env".

Variant: **Build method: Repository** with `https://github.com/netmon24/PRTG-Grafana`, authentication with the GitHub user and token, and the path `docker-compose.yml`. This is worthwhile if you want changes to the Compose file to be picked up automatically. You still enter the environment values in Portainer.

The values are then stored in the Portainer database. Anyone who is an administrator there can see them. You should also store the portal password and `PORTAL_SECRET_KEY` in a password manager.

When it starts, you see the four containers under **Containers**: `prtg-grafana-influxdb-1`, `…-grafana-1`, `…-collector-1`, `…-portal-1`. InfluxDB and Grafana become "healthy" after about a minute.

## 5. First steps after the start

1. Open the portal: `http://<server>:8088` (port `PORTAL_PORT`; with TLS from section 7 `https://...`), sign in with `PORTAL_ADMIN_USER` (default `admin`) and `PORTAL_ADMIN_PASSWORD`.
2. **Add customer**, then **Add core server**: address `https://<core>:1616`, API key of the new PRTG interface. **Test connection**. With a self-signed certificate the portal shows the fingerprint, and one click trusts it.
   A Grafana organization with dashboards is created only when the customer has at least one core. A customer alone sets up nothing.
3. Open Grafana: `http://<server>:3000`, user `admin`, password `GRAFANA_ADMIN_PASSWORD`. Select the customer's organization at the top left. After about two minutes the dashboards fill up.

Checklist if something is missing: In the portal, **Overview** shows a status light per core with the last error message. Dashboard 1 shows the data freshness. Messages and their meaning are in the operator handbook under "If something goes wrong".

## 6. Updating and rolling back

Make a **backup** before every update (section 8).

**Command line:**

```bash
# in /opt/prtg-grafana: enter the new version in the .env, then
docker compose pull
docker compose up -d
docker compose ps
```

**Portainer:** Open the stack, tab **Editor**, in the collapsible section **Environment variables** set `PRTG_GRAFANA_VERSION` to the new version, **Update the stack**. In the dialog "Are you sure?" switch on **Re-pull image and redeploy** and choose **Update**. Portainer recreates the containers; the volumes remain.

**New dashboards need a new tag.** The bundled dashboards are inside the image. If a version adds new dashboards, you will see them only once `PRTG_GRAFANA_VERSION` points to that version. When switching, it is enough to recreate the portal and the collector; InfluxDB and Grafana keep running. The portal then updates the bundled dashboards itself; in a tested update this happened when the next core was created in the portal, no separate call was needed.

**Dashboard folders:** If a version changes the folders (for example `Core Health` and `Sensor Dashboard` instead of an earlier folder), the portal moves the bundled dashboards. The old folder stays behind empty and can be deleted by hand in Grafana. Your own copies in `Custom` are not touched.

Which versions exist is listed in `CHANGELOG.md` and under **Packages** of the organization on GitHub. The tag `latest` always points to the newest version. For production, pin the number so that a restart never pulls a new version unnoticed.

**Going back to the previous version:** Set `PRTG_GRAFANA_VERSION` to the old number and restart as above. The data stays in the volumes. If the new version changed the data format, this is stated in the CHANGELOG; in that case you also restore the backup from before the update.

**Keeping Grafana and InfluxDB current:** The Compose file names Grafana (`grafana/grafana-oss:12.4.3`) with a fixed version number and InfluxDB as `influxdb:2.7`. Both packages receive security fixes continuously that do not arrive with a new version of this package. The bundled dashboards were tested with Grafana 12.4.3 (all queries against the demo data set without errors; the display in the browser not panel by panel). The image of this package is scanned with Trivy when it is published, and the release aborts on fixable findings of high or critical severity. Grafana and InfluxDB are checked by a weekly run (`.github/workflows/sicherheit.yml`) for information only. As of 15.11.2026, Trivy also reported fixable findings in the operating system for these vendor images (for example curl, gnutls); they can only be fixed with newer vendor images. Before production, raise the version numbers to the latest ones, and do not expose Grafana and the portal unprotected to the open internet (section 7).

## 7. Securing access from the network (requirement for production)

Without one of the first two options, the portal does not belong on the network.

**Order for the initial setup:** The certificate is set up in the portal, but the portal should not be openly on the network beforehand. Therefore leave `PORTAL_BIND=127.0.0.1` (default) at first and open the portal through an SSH tunnel: `ssh -L 8088:127.0.0.1:8088 <user>@<server>`, then `http://localhost:8088`. Set up the certificates there, restart the services as shown, and only then set `PORTAL_BIND=0.0.0.0`. For Let's Encrypt the response server on port 80 must already be running; it does so from the first start.


- **Your own certificates or Let's Encrypt:** In the portal on the **Certificates** page, choose the mode per service. For Let's Encrypt the name must point to the server and **port 80** of the server must be reachable from the internet and free. If port 80 is already taken, set `ACME_HTTP_PORT` to another port and forward from 80 to it on the router. Details are in the operator handbook.
- **Operator's proxy:** You can also place your own reverse proxy (for example the one used by Portainer) in front of Grafana and the portal. Both services then stay on `http` and the proxy terminates TLS.
- **Session cookie:** If the portal runs over `https`, it sets the cookie with the `Secure` attribute (in addition to `HttpOnly` and `SameSite=Strict`). This also applies behind a proxy if the proxy sends the header `X-Forwarded-Proto: https`. Most proxies do; with nginx and Traefik it is one line of configuration. If the header is missing, the cookie stays without `Secure` and the browser sends it along when switching to `http`.
- **Firewall:** Open only what is needed: Grafana (3000), portal (8088), port 80 only for Let's Encrypt. InfluxDB (8086) stays internal, `INFLUX_BIND` stays on `127.0.0.1`. Docker publishes ports past the server's firewall. Therefore restrict access through `*_BIND` or the rules in the `DOCKER-USER` chain.

## 8. Backing up and restoring

Five volumes need to be backed up. They are named `<stack name>_<volume>`. On the command line the stack is named like the directory (`prtg-grafana`), in Portainer like the stack (`prtg-grafana`). `docker volume ls` shows the names.

| Volume | Content | Loss means |
|---|---|---|
| `influx-data` | all measurements | Data gone |
| `grafana-data` | organizations, users, your own dashboards | Set up again |
| `portal-data` | customers, cores, encrypted API keys | Enter again |
| `tls-certs` | certificates and keys | Upload or obtain again |
| `collector-token` | write token of the collector | the portal issues a new one |

In addition, keep `PORTAL_SECRET_KEY` and the `.env` in a safe place. Without the key, the backed-up API keys cannot be read.

**Back up** (stop `influx-data` briefly beforehand so that the file is consistent):

```bash
docker compose stop influxdb collector
for v in influx-data grafana-data portal-data tls-certs collector-token; do
  docker run --rm -v prtg-grafana_$v:/v:ro -v "$PWD":/b alpine \
    tar czf /b/$v-$(date +%F).tgz -C /v .
done
docker compose start influxdb collector
```

**Restore** into an empty volume (stop the services first: `docker compose down`, without `-v`):

```bash
docker volume create prtg-grafana_portal-data
docker run --rm -v prtg-grafana_portal-data:/v -v "$PWD":/b:ro alpine \
  tar xzf /b/portal-data-2026-11-12.tgz -C /v
docker compose up -d
```

The example shows `portal-data`; for the other volumes replace the name and file. Together with `portal-data`, the matching `PORTAL_SECRET_KEY` must always be restored as well. File permissions and owners are preserved when restoring. In Portainer you run the same commands on the server. Afterwards, store the files outside the server.

**Deleting the stack:** If you want to keep the data, do **not** tick "Remove associated volumes" under **Remove** in Portainer (if your Portainer version has no such option, the volumes stay; `docker volume ls` shows them). On the command line, `docker compose down -v` also deletes the volumes, `docker compose down` leaves them.

## 9. If something does not work

| Message or observation | Cause and remedy |
|---|---|
| `denied` or `unauthorized` when pulling | Login is missing or expired, the token lacks `read:packages`, the SSO authorization is missing, or the account has no read access to the repository |
| `no space left on device` when pulling an image | The disk is too small or full, usually the partition under `/var/lib/containerd` or `/var/lib/docker`. Free up space or move Docker (see below, "Disk too small") |
| `manifest unknown` | The version from `PRTG_GRAFANA_VERSION` does not exist. Check the number without `v` |
| `no matching manifest for linux/…` | The architecture is missing. The image exists for x86-64 and ARM64; others (such as 32-bit ARM) do not run |
| `PORTAL_SECRET_KEY fehlt in der .env` | Required value not set (way A: `.env` in the same directory as the Compose file, way B: environment variable in the stack) |
| `port is already allocated` or `address already in use` | The host port is taken. Change `GRAFANA_PORT`, `PORTAL_PORT`, `INFLUX_PORT` or `ACME_HTTP_PORT` |
| Portal not reachable from the network | `PORTAL_BIND` is set to `127.0.0.1` (default). Set it to `0.0.0.0` and restart, check the firewall |
| Portal shows "Setup failed" or Grafana has no dashboards | After the start, the portal retries the setup for about three minutes (Grafana and InfluxDB need a little time after a restart) and then gives up. After that, run `docker compose restart portal` or save a customer in the portal; the cause is in `docker compose logs portal` |
| A core reports 503, "The PRTG license is inactive" | The license of the PRTG core is inactive or expired; PRTG then blocks the whole API v2. Activate the license in the core (operator handbook, troubleshooting) |
| A service keeps restarting | Read `docker compose logs <service>` or, in Portainer, the **Logs** of the container |
| Dashboards stay empty | Portal, Overview: status light and last error message of the core. Then the handbook, "If something goes wrong" |

### Disk too small (Docker on its own small partition)

Most common cause on Debian: `/var` is its own partition of a few GB (installer default) and too small for the images. If you enlarge the virtual disk in the hypervisor, only unpartitioned space appears after the last partition. A proven solution without a server reboot, with a few minutes of interruption (the containers start again on their own). **Back up first** (section 8) and carry out the steps only with administrator rights and with care:

1. Create a new partition in the free area. Example for an MBR disk `/dev/sda` with an extended partition: `echo ',,L' | sudo sfdisk --append --no-reread /dev/sda`, then `sudo partx --add /dev/sda`. Without `--no-reread`, `sfdisk` refuses while the disk is mounted. Error messages from `partx` about already known partitions are harmless.
2. Create a file system (`mkfs.ext4 -L dockerdata <partition>`), mount it under `/srv/docker` and add it to `/etc/fstab` by UUID.
3. Stop Docker and containerd, copy the directories `/var/lib/docker` and `/var/lib/containerd` with `cp -a` to `/srv/docker/docker` and `/srv/docker/containerd`, and rename the old directories to `*.old`.
4. Add two bind mounts to `/etc/fstab` (`/srv/docker/docker` onto `/var/lib/docker`, `/srv/docker/containerd` onto `/var/lib/containerd`), start the services, check with `docker ps`, and only then delete the `*.old` directories.

**Measuring pitfall:** While Docker is running, `du` on `/var/lib/docker` also counts the mounted overlay file systems of the containers (in the example 1.6 GB instead of 32 MB with Docker stopped). Therefore compare source and copy only with Docker stopped.

More in the operator handbook ([operator-handbook.md](Operator-Handbook)).
