<p align="left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/netmon24-logo-white.svg">
    <img src="docs/assets/netmon24-logo.svg" alt="netmon24" height="48">
  </picture>
</p>

# PRTG-Grafana

Deutsch: [README.md](README.md)

Your PRTG data, free to analyze: this package from netmon24 fetches measurements and states from one or more PRTG servers, stores them for a year and shows them in ready-made Grafana dashboards. Customers and colleagues can build their own views from them without programming anything.

PRTG is **read only**. Nothing is created, changed or paused in PRTG.

Current version: 0.4.0. It runs with Docker, and the ready-made images are available for free in the GitHub registry.

## What you get

- **13 ready-made dashboards**, for example overview, availability per device, sensor and channel history, disks, certificates, websites.
- **Your own views through PRTG tags:** assign a tag in PRTG, choose it in Grafana, save it as your own dashboard. Several tags can be combined with “or” and “and”.
- **Several customers kept apart:** each customer has their own Grafana organization and their own data storage. A customer sees only their own data.
- **A management portal in the browser:** add customers and PRTG servers, test the connection, confirm certificates, set intervals and filters. You do not have to edit files for this.
- **Encryption** for Grafana, the database and the portal, with your own certificate or Let's Encrypt.
- **German and English:** the language is chosen per customer in the portal. It applies to the Grafana organization and to all dashboards, including their descriptions and notes. The portal itself follows the browser language of each administrator.

## Getting started

On a server with Docker or Portainer: step by step in the guide **[docs/en/deployment.md](docs/en/deployment.md)**. The short version for one machine:

1. Copy the file `.env.example` to `.env` and fill in the required values. `openssl rand -hex 24` works well for passwords and keys.
2. Start `docker compose up -d`. This pulls the images from `ghcr.io/netmon24/prtg-grafana`.
3. Open the portal in the browser (`http://localhost:8088`) and sign in with the user and password from the `.env`.
4. Add a **customer** and a **PRTG server** for it: address (`https://<server>:1616`), API key and certificate. Check with **Test connection**.
5. Open Grafana (`http://localhost:3000`, user `admin`) and choose the organization of the customer. After about two minutes the dashboards are filled.

Everything else, that is database, access keys, Grafana organization and dashboards, is set up by the portal when you save.

## What you can configure

| Setting | Where | Default |
|---|---|---|
| Port of Grafana and who may access it | `.env`: `GRAFANA_PORT`, `GRAFANA_BIND` | 3000, on the network |
| Whether the database is reachable from outside | `.env`: `INFLUX_BIND` (`127.0.0.1` = internal only, `0.0.0.0` = open) | internal only |
| Passwords and access keys | `.env` | required |
| How long data is kept | `.env`: `INFLUX_RETENTION_DAYS` | 365 days |
| Port of the portal and who may access it | `.env`: `PORTAL_PORT`, `PORTAL_BIND` | 8088, internal only |
| PRTG servers, API keys, certificates, polling interval, filters | **Portal** | every 60 seconds |
| Language of Grafana and the dashboards | **Portal**, per customer | German |
| Encryption for Grafana, database and portal | **Portal**, page Certificates | off |

The value `PORTAL_SECRET_KEY` protects the API keys stored in the portal. Keep it safe and do not change it after first use, otherwise the keys become unreadable.

## The dashboards

![Overview with demo data](docs/bilder/dashboard-gesamtuebersicht.png)

*Overview with three demo cores (German interface). All names and values are made up.*

![Availability with demo data](docs/bilder/dashboard-verfuegbarkeit.png)

*Availability per device, also with demo data.*

1. **Overview:** how all sensors are doing, what the open problems are.
2. **Availability:** per device status and availability in percent for 24 hours, 7, 30 and 365 days.
3. **Tag view:** the template for your own views. Guide: [docs/en/tag-guide.md](docs/en/tag-guide.md).
4. **Sensor and channel history:** the history of a measured value, compared with yesterday and the previous week.
5. **Messages and events:** when which sensor changed its status.
6. **Probe and core health:** how the PRTG probe and the PRTG server itself are doing.
7. **Sensor status:** all sensors at a glance, with a table.
8. **Group status:** one tile per group.
9. **Disks and storage space:** used and free per drive.
10. **DNS and Active Directory:** status and response times.
11. **Certificates:** how long they remain valid.
12. **Websites:** status, response code and load time.
13. **Device status:** a filter template for your own views.

The thresholds for yellow and red in dashboards 6 to 13 are suggestions. Each dashboard states which values apply. You can change them in a copy of your own.

Two things you should know:

- **Availability** is calculated from the polls that take place every minute. It can therefore differ from the figure PRTG itself shows. A short outage between two polls stays invisible.
- The **events** in dashboard 5 are derived from the status changes. PRTG provides no message texts through this interface.

## If something does not work

- The operator handbook explains troubleshooting, backup and encryption: [docs/en/operator-handbook.md](docs/en/operator-handbook.md).
- How the data gets from PRTG into the database is shown in [docs/en/data-flow.md](docs/en/data-flow.md).
- **A PRTG server delivers no data and reports error 503?** First check the **license of the PRTG server**. If it has expired or is inactive, PRTG blocks the whole interface, even with a valid API key. The portal then shows “The PRTG license is inactive”. After you renew the license, the poll fetches data again on its own.
- To try things out without PRTG, a demo server is included: `cd collector && uv run python ../scripts/demo_stub.py`. In the portal you then enter `http://host.docker.internal:<port>` and set the certificate to “Do not verify”.
- You start the tests with `cd collector && uv run pytest`.

## Security

- PRTG is only ever read.
- API keys are stored encrypted in the portal and appear neither in the interface nor in the logs.
- The portal has no access to Docker.
- `.env` and `cores.yaml` do not belong in Git. Both contain your credentials.
- Please do not report security vulnerabilities in public, but as described in [SECURITY.md](SECURITY.md).

## License and trademarks

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Copyright 2026 netmon24 GmbH & Co. KG.

PRTG and Paessler are trademarks of Paessler GmbH and are mentioned here only for description. This project is not affiliated with Paessler. Grafana and InfluxDB are trademarks of their respective owners.
