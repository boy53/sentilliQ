# Verification Probe Report: `distilroberta-base-credibility-v3-4` v`3.4.0`

- **Calibrated**: `True` (temperature=`0.98`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `4/7`
- **Uncertain**: `3/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.8232` | `0.6464` | 22451.2 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.8163` | `0.6326` | 51.0 ms | YES |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.95` | `0.9` | 46.2 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `uncertain` | `0.4269` | `0.1462` | 45.3 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.185` | `0.63` | 45.0 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `fake` | `uncertain` | `0.6157` | `0.2314` | 48.6 ms | no |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `fake` | `uncertain` | `0.6759` | `0.3518` | 66.2 ms | no |
