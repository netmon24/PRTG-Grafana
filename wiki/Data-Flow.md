> This page is a copy of `docs/en/data-flow.md` in the repository. Please make changes there; the wiki is regenerated from it.

# Data flow: from PRTG to InfluxDB

Deutsch: [Datenfluss](Datenfluss)

This page shows what the collector does in each run: fetch data from PRTG, prepare it and store it in InfluxDB. It describes ongoing operation. The setup (buckets, keys, dashboards) is done once by the portal when you add a customer.

```mermaid
flowchart TD
  A["1 Read configuration<br/>portal database, read only, checked every 5 s"] --> B["2 One run per core<br/>interval 60 s, limit 3 × interval"]
  B --> C["3 Fetch inventory<br/>probes, groups, devices, sensors"]
  C --> D["4 Filter and DNS names<br/>tags, groups, sensor types, name patterns"]
  D --> E["5 Fetch channel values<br/>last_measurement of the filtered sensors"]
  E --> F["6 Build data points<br/>five measurements"]
  F --> G["7 Write to InfluxDB<br/>batches of 5000 points"]
  P[("PRTG core<br/>API v2, read only")] <-->|GET| C
  P <-->|GET| E
  G --> I[("InfluxDB<br/>bucket prtg_customer, 365 days")]
  I --> J["Hourly task<br/>share of downtime per device and hour"]
  J --> H[("Bucket prtg_customer_1h")]
  I --> R(["Grafana reads with Flux"])
  H --> R
```

## The steps

1. **Read configuration.** The collector reads customers, servers, interval and filters from the portal database, read only. It checks them every 5 seconds. New and changed PRTG servers run without a restart.
2. **One run per core.** Each PRTG server has its own interval (default 60 seconds, adjustable per server from 10 to 300). A run may take three times the interval at most. A server with an error does not hold up the others.
3. **Fetch inventory.** Probes, groups, devices and sensors come through `/api/v2/experimental`, up to 3000 objects per page. On a server response 5xx the collector retries up to three times. It reports errors 401, 403 and license errors immediately.
4. **Filter and DNS names.** The poll filters (tags, groups, sensor types, name patterns) select the sensors. For each device the collector looks up the DNS name. It remembers the result for one hour, and each lookup may take 5 seconds at most.
5. **Fetch channel values.** The last measured value of the channels of the filtered sensors is added. If this poll fails, the status data is kept and the error is reported.
6. **Build data points.** The data becomes the measurements in the table below.
7. **Write to InfluxDB.** The points go in batches of 5000 into the bucket `prtg_<customer>`. If InfluxDB is not reachable, this poll is lost and the next one continues on its own.

## The measurements

| Measurement | Content |
|---|---|
| `prtg_sensor_status` | Status of each sensor, one point per sensor and poll |
| `prtg_device` | Worst status per device and number of sensors with failure or warning |
| `prtg_channel` | Current value of each channel |
| `prtg_tag_catalog` | List of the PRTG tags, basis of the tag selection in Grafana |
| `collector_run` | Self-monitoring: duration, objects read, points written, number of errors, last error and its neutral error code. Dashboard 1 shows it per server. |

Timestamps are rounded to the second. If the collector writes the same run again, InfluxDB overwrites the points instead of duplicating them.

## Afterwards: rollup and display

A task in InfluxDB calculates the share of downtime per device every hour and stores it in the bucket `prtg_<customer>_1h`. Grafana reads short periods from the 60-second data and long periods from these hourly values. Only this keeps the query time reasonable even over 365 days.
