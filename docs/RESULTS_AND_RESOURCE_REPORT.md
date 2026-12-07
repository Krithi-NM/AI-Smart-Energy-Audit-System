# Measured Results and Resource Report

## Executed validation

- Backend suite: 20 tests passed.
- Frontend production build: passed.
- Python source compilation: passed.
- Research API smoke test: `/api/research/run` returned 200 and ran four configurations on 300 synthetic samples.
- The ESP32 firmware was not compiled because Arduino CLI or PlatformIO is not available in the local environment.
- ESP32 hardware was not connected or measured for this session.

## Results policy

No target metric, superiority claim, firmware resource measurement, hardware throughput result, or physically measured result is fabricated. A live experiment must be run and repeated to establish comparative results.

## Resource measurements

No ESP32 RAM, flash, heap, stack, CPU, throughput or communication measurements are reported because no hardware build or runtime measurement was performed. Backend process memory and CPU were likewise not benchmarked in this session.
