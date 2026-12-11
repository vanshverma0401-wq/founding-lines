# Contributions and provenance

Founding Lines was **developed collaboratively with AI assistance**. Vansh Verma directed the project goals, scope and research interests. AI assistants contributed implementation, testing workflows, analysis, release preparation and documentation.

## Code and reproducibility

The code baseline is development revision `79861b70349292a8d6c05b689a6ea062d0fdd597`. The public source includes an optional hostname policy, portability regressions, current documentation and packaging adjustments. `docs/source-provenance.json` records the original baseline hashes separately from current file hashes. The parent `match.py` and `sim.py` files support the source adapters' local imports.

The repository contains the deterministic engine, authored fixtures, offline demo and the existing working paper. The exploratory two-model observations motivate the planned four-model comparison; they do not establish a global ranking or independent per-decision effects.

## Geography and visual assets

The geographic illustration under `src/data/geography/` uses Natural Earth 1:110m Land, pinned to upstream commit `f1890d9f152c896d250a77557a5751a93d494776` (v5.1.2). **Made with Natural Earth.** The publisher's public-domain terms are at https://www.naturalearthdata.com/about/terms-of-use/. The source manifest and transformation notes remain with the sample.

The simulated terrain, institutions, resources, units and household behavior are fictional. The Iceland silhouette does not validate social behavior or historical claims. The browser graphics are drawn by the project's HTML/SVG/Canvas code; no proprietary game art or model weights are included.

## License

Original project code and documentation are available under the [MIT License](LICENSE). Natural Earth's separate public-domain terms continue to apply to the geographic sample.
