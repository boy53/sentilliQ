# Verification Probe Report: `distilroberta-base-credibility-v3-3` v`3.3.0`

- **Calibrated**: `True` (temperature=`1.26`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `3/7`
- **Uncertain**: `4/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.8452` | `0.6904` | 3379.4 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `uncertain` | `0.6665` | `0.333` | 293.7 ms | no |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9363` | `0.8726` | 305.6 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `uncertain` | `0.4344` | `0.1312` | 135.8 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1404` | `0.7192` | 147.8 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `fake` | `uncertain` | `0.6133` | `0.2266` | 659.9 ms | no |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `fake` | `uncertain` | `0.6243` | `0.2486` | 666.9 ms | no |
