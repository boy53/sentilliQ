# Verification Probe Report: `tinybert-4l-credibility-v3-3` v`3.3.0`

- **Calibrated**: `True` (temperature=`1.44`)
- **Confidence Threshold**: `0.5`
- **Decisive & Correct**: `6/7`
- **Uncertain**: `1/7`

| Case | Expected | Predicted | Verdict | Risk | Confidence | Latency | Pass |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1_cancer_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9321` | `0.8642` | 2208.8 ms | YES |
| `fake_2_bank_biometric_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.873` | `0.746` | 413.7 ms | YES |
| `fake_3_free_energy_hoax` | `potentially_fake` | `fake` | `potentially_fake` | `0.9104` | `0.8208` | 213.6 ms | YES |
| `true_1_wmo_climate_report` | `potentially_reliable` | `reliable` | `uncertain` | `0.3359` | `0.3282` | 47.5 ms | no |
| `true_2_statscan_labor_survey` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1719` | `0.6562` | 324.3 ms | YES |
| `true_3_zurich_water_utility` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1199` | `0.7602` | 331.7 ms | YES |
| `true_4_geneva_rail_inspection` | `potentially_reliable` | `reliable` | `potentially_reliable` | `0.1458` | `0.7084` | 525.1 ms | YES |
