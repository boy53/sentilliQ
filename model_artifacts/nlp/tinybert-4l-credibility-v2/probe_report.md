# Verification Probe Report: `tinybert-4l-credibility-v2` v`2.0.0`

- **Calibrated**: `True` (temperature=`0.95`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `4/7`
- **Uncertain**: `3/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9677` | `0.9354` | 637.5 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `uncertain` | `0.7336` | `0.4672` | 10.3 ms | no |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.932` | `0.864` | 9.7 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `uncertain` | `0.2626` | `0.4748` | 9.4 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1909` | `0.6182` | 12.6 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.2488` | `0.5024` | 12.1 ms | YES |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `reliable` | `uncertain` | `0.4893` | `0.0214` | 11.5 ms | no |
