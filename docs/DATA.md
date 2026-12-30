# Data and window selection

The evaluation covers six datasets and seven scenarios. OYICD contributes two signals from the same 519 recordings. Each request concerns one series at one comparison time. Requests with identical ordered histograms within a scenario share one distinct input.

| Source and scenario | Checkpoint spacing | Requests | Distinct inputs |
| --- | --- | ---: | ---: |
| [Chicago Crimes](https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2) | 8 days | 528 | 528 |
| [Eurostat weekly deaths](https://ec.europa.eu/eurostat/databrowser/view/demo_r_mwk_05/default/table?lang=en) | 1 week | 120 | 120 |
| [HydSys](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems) · PS6 | 3 s | 39,690 | 33,809 |
| [MetroPT2 V2](https://zenodo.org/records/7766691) | 750 readings | 5,622 | 5,590 |
| [OYICD](https://www.kaggle.com/datasets/inIT-OWL/one-year-industrial-component-degradation) · film speed | 0.512 s | 7,266 | 7,264 |
| OYICD · cut lag error | 0.512 s | 7,266 | 7,266 |
| [Scania Component X v3](https://researchdata.se/en/catalogue/dataset/2024-34) | 4 readouts | 250,068 | 250,068 |
| **Total** | | **310,560** | **304,645** |

## Construct a request

Choose one, two or four complete checkpoint intervals on each side of the interval containing the comparison time. Combine the left and right choices independently. Keep every pair with continuous records, complete counts and positive totals on both sides outside the boundary interval. Retain requests with at least two valid pairs. All candidates share one boundary histogram. The [matched comparison](../evaluation/vldb/rerun/windows.py) keeps only requests with nine valid pairs and compares the three equal extensions with the full Cartesian product. Equal extensions imply equal durations when checkpoints are regular and the query bisects the boundary interval.

For a reporting date exactly at a checkpoint, set the boundary histogram to zero and use that checkpoint as both inner endpoints. Sensor requests require a positive boundary count. The [input guide](FORMATS.md) gives the count equations and the scope of the Parquet adapter.

## Construct the archives

- **Chicago Crimes.** Count incidents by district, date and crime category in 2015–2017. Anchor the eight-day grid on 5 January 2015. Query the first and fifteenth of each month in 2016 in 22 districts.
- **Eurostat.** Use weekly counts by age group. Query each month start in 2020–2024. Complete, additive counts yield 60 dates each for Spain and France and none for Germany. Eurostat has no finer reference for recall.
- **HydSys and OYICD.** Form blocks of ten readings at 100 Hz for PS6 and four readings at 250 Hz for OYICD. Query the midpoint of each checkpoint interval.
- **MetroPT2.** For TP3, motor current and oil temperature, take the first ten-reading block ending at or after each hourly target measured from the start. A gap longer than two seconds breaks continuity. Figure 1 uses a separate illustration with ten-minute checkpoints and a pressure boundary of 7 bar.
- **Scania.** Preserve the supplied bins and fractional counts. For `N` valid readouts, query zero-based indices `floor((N−1)/2)` and `floor(3(N−1)/4)`. Increasing times, nondecreasing counts and valid windows leave 25,788 vehicles.

For HydSys, OYICD and MetroPT2, use eight quantile bins per signal and merge duplicate edges. Only these four scenarios also supply a split total from their sampling schedule. The main comparison withholds it for every scenario.

## Obtain source records

Follow the [six-dataset instructions](../evaluation/vldb/README.md#all-six-datasets) for the pinned PdMData checkout, export commands and catalog validation. The [calendar downloader](../evaluation/vldb/download_calendar.py) can fetch live provider data or expand the dated source counts. The [sensor exporter](../evaluation/vldb/export_sensors.py) runs inside PdMData. CoCert reads only the resulting files and never imports that checkout.

The [input inventory](../expected/main-input-inventory.json) gives the published scenario counts. Compare the [input fingerprints](../evaluation/vldb/input-fingerprints.json) in addition to the counts. Two versions of a source can yield the same number of requests with different bin values. The [builder](../evaluation/vldb/rerun/catalog.py) stores each request with a link to the distinct input, a window mask, the optional split total and the exact finer-grid TV when available.
