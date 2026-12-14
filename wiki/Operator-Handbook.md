> This page is a copy of `docs/en/operator-handbook.md` in the repository. Please make changes there; the wiki is regenerated from it.

# Operator handbook

Deutsch: [Betreiber-Handbuch](Betreiber-Handbuch)

This handbook is for everyone who operates PRTG-Grafana. How to put it on a server is described in [deployment.md](Deployment).

## The four services

| Service | Purpose |
|---|---|
| `influxdb` | The database. All measurements are stored here. |
| `grafana` | The display with the dashboards. |
| `collector` | Fetches the data from PRTG and writes it to the database. |
| `portal` | The administration page in the browser. |

For emergencies there is a fifth, one-time service that sets up everything needed after the fact: `docker compose run --rm setup`.

## First start

1. Make a `.env` from `.env.example` and enter the required values. On a server or with Portainer, follow [deployment.md](Deployment).
2. Start with `docker compose up -d`. With `docker compose ps` you then see four running services; InfluxDB and Grafana show "healthy". If you want to build from the source code, use `-f docker-compose.yml -f docker-compose.dev.yml up -d --build`.
3. In the portal, add a customer and a PRTG server and test the connection.

## New customer or new PRTG server

Add it in the portal. The portal sets up everything needed by itself: the customer's data storage, the access keys, the Grafana organization, the data source and the dashboards. The collector picks up the change by itself; a restart is not necessary.

## Portal users and deleting

- On the **Users** page you add further administrators or delete them. All have the same rights. Your own account and the last administrator cannot be deleted.
- After 5 wrong sign-ins, signing in is blocked for 5 minutes, per sender address. If a proxy is in front of the portal, set `PORTAL_TRUST_PROXY=true`, otherwise the portal sees only the address of the proxy.
- **Deleting a PRTG server or a customer** also removes the stored measurements. For a customer, the Grafana organization, the dashboards and the keys disappear as well. This cannot be undone. Back up first ([deployment.md](Deployment), section 8). To confirm, type the identifier.

## Access for customers

The portal creates a Grafana organization for each customer, but no users. You set up an account in Grafana as administrator (`admin`). The menu names may differ slightly depending on the Grafana version:

1. Under **Administration, Users and access, Users** create a **new user** (name, email, username, password).
2. Open the user and add the customer's organization under **Organizations**. The identifier is the same as in the portal. As the role choose **Viewer** (view only) or **Editor** (may also save own copies, see [tag-guide.md](Tag-Guide)).
3. Remove the user from all other organizations if Grafana has added them there, normally in the main organization. The main organization must not remain the user's home organization.

After that the customer sees only their own organization. They set their own password after the first sign-in (in the profile).

## Certificates

- **PRTG server:** In the portal, edit the server, choose **Test connection** and confirm "Trust this certificate". If the certificate changes later, the test reports "Certificate has changed (fingerprint does not match)". Then you check it again and confirm it again.
- **Grafana, database and portal:** In the portal on the **Certificates** page (see section "Encryption"). The services notice the change after about 30 seconds and restart by themselves. No command is needed.

## If something goes wrong

- In dashboard 1, the panel "Data as of (age of the last poll)" and the table "Collector health per core" show errors per PRTG server.
- In the portal, the overview shows a status light with the last error message for each PRTG server.
- The service logs: `docker compose logs collector portal`.
- `docker compose logs collector` shows one line per PRTG server and polling cycle. If there was an error, the cause follows (level WARNING); for write errors to the database, a line with the response from InfluxDB follows.
- **The database is down:** Then the panels in Grafana show error messages. Grafana cannot replace these texts. That is why, at the bottom right, every dashboard explains in the panel "Note on the display" in simple words what is going on and that the panels will fill again by themselves. Next to it, the panel "Data as of (age of the last poll)" shows how old the last poll is (yellow after 3, red after 10 polls). During this time the collector does not queue anything and skips the polls. As soon as the database runs again (check with `docker compose ps` and `docker compose logs influxdb`), the dashboards fill at the next refresh. The gap in the history remains.
- **Refresh:** All dashboards reload every 5 minutes. You can change this at the top right (5 minutes to 1 hour).
- **The PRTG license is inactive:** If the license of a PRTG server has expired or is inactive, it answers every call to the API with error 503 and the text `LICENSE_INACTIVE`. This also happens with a valid API key, and the normal web interface on port 1616 can often still be opened. The portal and the collector name the cause ("The PRTG license is inactive"). The remedy is in PRTG: activate or renew the license, after which the collector fetches data again by itself. Until then you can switch the server off in the portal, so that dashboard 1 shows no error for it. Checking without credentials works like this: `curl -k https://<server>:1616/api/v2/experimental/probes` shows the error code in the response.
- **Common messages:** "API key rejected (401)" means the key must be created again in the new PRTG interface (port 1616). "Path not found (404)" means the port is wrong. "Certificate not trusted" means you trust it in the portal or store the issuing authority. "InfluxDB reports an error (HTTP 5xx)" means the database could not write, often because the disk is full. Check the free space and `docker compose logs influxdb`. The next poll continues by itself; the missed polls appear as a gap in the histories. "InfluxDB does not accept the data (HTTP 4xx)": check the InfluxDB log.

## Backing up

Back up these five volumes: `influx-data`, `grafana-data`, `portal-data`, `tls-certs` and `collector-token`. Also keep the `PORTAL_SECRET_KEY`. Without it, the stored API keys can no longer be read. The commands for backing up and restoring are in [deployment.md](Deployment), section 8.

## Encryption (TLS) for Grafana, database and portal

In the portal on the **Certificates** page you choose one of three modes for each service:

- **Unsecured (http):** The default, intended for an internal network.
- **https with own certificate:** Upload the certificate and the private key (PEM format, without password). Uploading switches the service over.
- **https with Let's Encrypt:** The portal obtains the certificate and renews it by itself.

Switching needs no file work. The service notices the change within about 30 seconds and restarts; it is briefly unavailable. Collector and portal follow by themselves to https or back to http. When switching back to http, the certificates are kept.

### Setting up Let's Encrypt

1. The name of the service (for example `grafana.company.com`) must point to your server, and **port 80 of the server must be reachable from the internet**. The portal answers the Let's Encrypt challenge through it. The port can be changed with `ACME_HTTP_PORT` if port 80 is taken. Then forward from port 80 to it.
2. In the portal, enter the email address, agree to the terms of use and save. **"Use the test environment" is preselected.** No browser trusts the test certificates, but failed attempts do not use up the limits of the real service. For the real certificate, clear the checkbox and obtain the certificate again.
3. For each service, enter the name and choose "Get certificate now". This takes up to a minute.
4. Renewal runs by itself: The portal checks daily and renews certificates that expire in less than 30 days. The result and any error are shown per service on the page. If a renewal fails, the existing certificate remains unchanged.

Limits: Only verification over port 80 works. Certificates for whole domains (wildcards) and verification over DNS are not available. If you need that, obtain your own certificate, for example with `certbot`, and upload it. After switching, the portal restarts by itself and is then reachable over https.

### Technical notes on security

- The connections between the services do not verify the certificate while a service uses TLS. The certificate is valid for the public name, but the services address each other as `influxdb` and `grafana`. With `INTERNAL_TLS_VERIFY=true` in the `.env` you enforce verification. An explicitly set address (`INFLUX_INTERNAL_URL`, `GRAFANA_INTERNAL_URL`) is always verified, unless `INTERNAL_TLS_VERIFY=false` demands otherwise.
- The private key is in the volume `tls-certs` with permissions 0640 (owner portal, group `TLS_KEY_GID`, default 2000). Grafana reads it through this group. The database gets its own copy at startup, which belongs only to it. The key of the Let's Encrypt account is stored encrypted in the database of the portal. The portal has no access to Docker.
- The small response server on port 80 answers only open Let's Encrypt challenges and everything else with "404".
- If a service does not come back up after switching, `docker compose logs <service>` shows the reason. To switch back, set the mode in the portal to "unsecured". If the portal itself no longer works, delete the file `<service>.enabled` from the volume `tls-certs`.

## Limits of this version

- Dashboard 5 shows status changes derived from the polls. There are no PRTG message texts, because PRTG does not release them through this interface.
- Channel measurements are stored every minute as the current value. A retroactive history from PRTG is not fetched.
- With very many channels (tens of thousands), a poll can take a long time. If it fails, the status data is retained, and the error appears under "Collector health per core".
- Dashboards 6 (Probe and core health) and 10 (DNS and Active Directory) recognize channels by their German name, for example "Zustand", "Speichernutzung" or "Antwortzeit". PRTG delivers the channel names in the language of the interface. With an English or mixed interface, these two dashboards show "No data". Dashboards 9, 11 and 12 know German and English names. Whether PRTG actually delivers the names according to the interface language has not been checked.
- Dashboard 6 expects the standard numbers of PRTG: device 40 (local probe), sensor 1003 (state of the probe) and sensor 1002 (state of the server). If they differ, the dashboard stays empty.
- If a customer has several PRTG servers, the dashboards distinguish objects by server and number. PRTG assigns the numbers per server, so they can repeat between servers.
- **Size and hardware:** The demo server with three PRTG servers and about 1300 sensors at a 60-second interval runs with 2 GB of memory. The space in the volume `influx-data` grows with the number of sensors and channels and with the retention time. Measure after a week with `docker system df -v` and extrapolate to your retention. For larger installations (from a few thousand sensors), plan for more memory and fast disks. This is an estimate and not measured.
- **Speed:** The "All" selection is built so that most panels load in under one second on the demo server (before: 4 to over 30 seconds). History panels need about 3 seconds for the status with 24 hours of data and up to 26 seconds for dashboard 4 with "All" and about 900 series. For a PRTG server with about 10,000 sensors and several days of data, the target of at most 5 seconds is not demonstrated. Select a device or a sensor there. The selection lists for group, device, sensor and channel show all values of the last seven days, regardless of what you selected above them. Grafana aborts queries after 30 seconds. With `GF_DATAPROXY_TIMEOUT` (in seconds) on the `grafana` service you can raise this.
