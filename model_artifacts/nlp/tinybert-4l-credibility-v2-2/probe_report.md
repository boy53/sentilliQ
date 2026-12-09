# Verification Probe Report: `tinybert-4l-credibility-v2-2` v`2.2.0`

- **Calibrated**: `True` (temperature=`1.18`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `7/7`
- **Uncertain**: `0/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9706` | `0.9412` | 1363.2 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.8523` | `0.7046` | 41.7 ms | YES |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9535` | `0.907` | 33.3 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1687` | `0.6626` | 34.0 ms | YES |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.0927` | `0.8146` | 40.6 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.0949` | `0.8102` | 38.2 ms | YES |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.123` | `0.754` | 37.4 ms | YES |
