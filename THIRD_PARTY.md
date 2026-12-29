# Sources and attribution

## Derived examples

[Figure 1](examples/metropt2.jsonl) uses MetroPT2 TP3 readings on 13 July 2022. We grouped readings below 7 bar and at least 7 bar into ten-minute intervals around 19:43 and retained the bin counts. [Event time source](https://link.springer.com/article/10.1007/s41060-026-01039-3)

The [five additional examples](examples/real-small.jsonl) contain histogram differences from ALPI, HydSys and MetroPT2. These small inputs test the interface. The [example inventory](examples/real-small-provenance.json) identifies the records, and the [evaluation data guide](docs/DATA.md) identifies the six datasets in the paper.

- **ALARM LOGS IN PACKAGING INDUSTRY (ALPI), version 1**, Davide Dalle Pezze, Diego Tosato, Chiara Masiero, Gian Antonio Susto, and Alessandro Beghi (2021). [Provider](https://data.mendeley.com/datasets/4nhx2x67cd/1). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Condition Monitoring of Hydraulic Systems**, Nikolai Helwig, Eliseo Pignanelli, and Andreas Schütze (2015), UCI Machine Learning Repository. [Provider](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **MetroPT2: A Benchmark dataset for predictive maintenance (V2)**, Bruno Veloso, João Gama, Rita Ribeiro, and Pedro Pereira (2022), Zenodo. [Provider](https://zenodo.org/records/7766691). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Comparison methods

- [AU-DB](src/cocert/baselines/audb.py) adapts the attribute bounds of Feng et al., *Efficient Uncertainty Tracking for Complex Queries with Attribute-level Bounds* (SIGMOD 2021). AU-DB+ is our modification for absolute differences.
- [Density band](src/cocert/baselines/density.py) uses probability bounds with normalization, following Fauß and Zoubir, *On the Minimization of Convex Functionals of Probability Distributions Under Band Constraints* (IEEE Transactions on Signal Processing, 2018).
- [Symb-SMT](src/cocert/baselines/symbolic.py) encodes shared counts in Z3, inspired by the symbolic comparison in [Feng et al., PVLDB 2023](https://www.vldb.org/pvldb/vol16/p1346-feng.pdf). It checks rational satisfying splits directly. It does not produce a portable CoCert proof of unsatisfiability.
- The [additional TV adapters](docs/RECENT_BASELINES.md) include formulations based on [Eris](https://link.springer.com/article/10.1007/s00778-023-00810-3) and [Kallus et al.](https://arxiv.org/abs/1906.00285).

The implementation and documentation use the [MIT License](LICENSE). Provider terms apply to the derived data. [Dependencies](docs/DEPENDENCIES.md) retain their own licenses.
