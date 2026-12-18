# ADR 0001: Official RDD2022 Train Set and Custom Anti-Leakage Split

- **Date:** 2026-12-14
- **Status:** Accepted (migrated from D01)

## Context

The RDD2022 release publishes XML ground-truth annotations only for the public `train/` split; `test/` images omit labels. Furthermore, Figshare web pages return HTTP 403 to automated HTTP clients, whereas direct country archives are hosted under `https://bigdatacup.s3.ap-northeast-1.amazonaws.com/2022/CRDDC2022/RDD2022/Country_Specific_Data_CRDDC2022/RDD2022_<Country>.zip`.

## Decision

Register the official S3 country archive URLs in `configs/sources.yaml`, ingest only public `train/` labeled sets in `asfalto.data.download`, and construct a deterministic 80/10/10 (`train`/`val`/`test`) split in `asfalto.data.split` grouped by 64-bit pHash (Hamming distance `<= 6`, `seed=42`) to prevent near-duplicate frame leakage.

## Consequences

- Reproducible offline splits with recorded SHA-256 digests in `data/splits/<dataset>/manifest.json`.
- Blind evaluation on `test/` accurately reflects unseen road segments without relying on unannotated RDD2022 test archives.
