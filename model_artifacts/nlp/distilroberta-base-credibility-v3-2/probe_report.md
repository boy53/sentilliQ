# Verification Probe Report: `distilroberta-base-credibility-v3-2` v`3.2.0`

- **Calibrated**: `True` (temperature=`1.22`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `4/7`
- **Uncertain**: `3/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9712` | `0.9424` | 1066.6 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9697` | `0.9394` | 53.9 ms | YES |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9781` | `0.9562` | 55.9 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `fake` | `uncertain` | `0.5298` | `0.0596` | 51.3 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1918` | `0.6164` | 51.0 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `fake` | `uncertain` | `0.6493` | `0.2986` | 49.0 ms | no |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `fake` | `uncertain` | `0.6759` | `0.3518` | 48.3 ms | no |
