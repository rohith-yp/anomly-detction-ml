# Model Benchmark

- Generated at: 2026-04-21T15:13:11.796431+00:00
- Runtime mode: customer_local
- Sample video: C:\Users\abdal\AppData\Local\Temp\vigil-benchmark-p_t9g_as\benchmark-sample.mp4

## Hardware

- platform: Windows-10-10.0.26200-SP0
- python: 3.10.9
- cpu: Intel64 Family 6 Model 158 Stepping 10, GenuineIntel
- physical_cores: 6
- logical_cores: 12
- memory_gb: 15.92

## Results

### violence

- success_rate: 1.0
- mean_wall_latency_ms: 1183.36
- mean_model_latency_ms: 455.67
- target_latency_ms: 1800
- health_state: active

### crash

- success_rate: 1.0
- mean_wall_latency_ms: 1189.13
- mean_model_latency_ms: 486.0
- target_latency_ms: 1800
- health_state: active

### people_count

- success_rate: 1.0
- mean_wall_latency_ms: 2061.73
- mean_model_latency_ms: 1378.67
- target_latency_ms: 1200
- health_state: active
- recommendation: Tune sampling/window/FPS settings first to reduce detector work without changing the model family.
- recommendation: Only move to a smaller or replacement model after tuning and quantization options are exhausted.
