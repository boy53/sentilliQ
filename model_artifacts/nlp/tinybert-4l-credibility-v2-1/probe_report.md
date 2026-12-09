# Verification Probe Report: `tinybert-4l-credibility-v2-1` v`2.1.0`

- **Calibrated**: `True` (temperature=`1.15`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `5/7`
- **Uncertain**: `2/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9706` | `0.9412` | 486.8 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.7589` | `0.5178` | 10.6 ms | YES |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9466` | `0.8932` | 8.6 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `uncertain` | `0.2542` | `0.4916` | 11.1 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1712` | `0.6576` | 11.2 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.2432` | `0.5136` | 9.1 ms | YES |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `reliable` | `uncertain` | `0.4712` | `0.0576` | 12.6 ms | no |
