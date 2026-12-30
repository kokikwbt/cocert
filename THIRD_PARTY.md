# Sources and attribution

## Derived examples

[Figure 1](examples/metropt2.jsonl) uses MetroPT2 TP3 readings on 13 July 2022. The [trace excerpt](evaluation/vldb/evidence/metropt2.csv.gz) contains 3,027 timestamp and pressure pairs for 19:20–20:10 on the source clock, extracted from the MetroPT2 V2 dataset credited below. We grouped readings below 7 bar and at least 7 bar into ten-minute intervals around 19:43 and retained the bin counts. [Event time source](https://link.springer.com/article/10.1007/s41060-026-01039-3)

The [five additional examples](examples/real-small.jsonl) contain histogram differences from ALPI, HydSys and MetroPT2. These small inputs test the interface. The [example inventory](examples/real-small-provenance.json) identifies the records, and the [evaluation data guide](docs/DATA.md) identifies the six datasets in the paper.

- **ALARM LOGS IN PACKAGING INDUSTRY (ALPI), version 1**, Davide Dalle Pezze, Diego Tosato, Chiara Masiero, Gian Antonio Susto, and Alessandro Beghi (2021). [Provider](https://data.mendeley.com/datasets/4nhx2x67cd/1). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Condition Monitoring of Hydraulic Systems**, Nikolai Helwig, Eliseo Pignanelli, and Andreas Schütze (2015), UCI Machine Learning Repository. [Provider](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **MetroPT2: A Benchmark dataset for predictive maintenance (V2)**, Bruno Veloso, João Gama, Rita Ribeiro, and Pedro Pereira (2022), Zenodo. [Provider](https://zenodo.org/records/7766691). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Calendar source counts

The [dated counts](evaluation/vldb/calendar-counts.json.gz) are derived from provider responses retrieved on 24 November 2026. The archive contains observations before checkpoint construction. It includes no individual incident identifiers or query decisions.

- [City of Chicago, Chicago Police Department, Crimes – 2001 to Present](https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2). We grouped incidents by day, district and primary type for 2015–2017 and stored each count with its keys. See the [City Data Portal](https://data.cityofchicago.org/stories/s/Data-Portal-FAQ/iy9c-7e89) for terms of use.
- [Eurostat, Deaths by week, sex and 5-year age group, demo_r_mwk_05](https://ec.europa.eu/eurostat/databrowser/view/demo_r_mwk_05/default/table?lang=en), European Union. We retained the weekly age counts, category indices and status flags for Spain, France and Germany, 2019–2025, both sexes combined. [Eurostat reuse notice](https://ec.europa.eu/eurostat/help/copyright-notice).

The [sensor providers](docs/DATA.md) distribute the original sensor records separately. Gurobi is optional and requires a valid license.

## Comparison methods

- [AU-DB](src/cocert/baselines/audb.py) adapts the attribute bounds of Feng et al., *Efficient Uncertainty Tracking for Complex Queries with Attribute-level Bounds* (SIGMOD 2021). AU-DB+ is our modification for absolute differences.
- [Density band](src/cocert/baselines/density.py) uses probability bounds with normalization, following Fauß and Zoubir, *On the Minimization of Convex Functionals of Probability Distributions Under Band Constraints* (IEEE Transactions on Signal Processing, 2018).
- [Symb-SMT](src/cocert/baselines/symbolic.py) encodes shared counts in Z3, inspired by the symbolic comparison in [Feng et al., PVLDB 2023](https://www.vldb.org/pvldb/vol16/p1346-feng.pdf). It checks rational satisfying splits directly. It does not produce a portable CoCert proof of unsatisfiability.
- The [additional TV adapters](docs/RECENT_BASELINES.md) include formulations based on [Eris](https://link.springer.com/article/10.1007/s00778-023-00810-3) and [Kallus et al.](https://arxiv.org/abs/1906.00285).

The implementation and documentation use the [MIT License](LICENSE). Provider terms apply to the derived data. [Dependencies](docs/DEPENDENCIES.md) retain their own licenses.
