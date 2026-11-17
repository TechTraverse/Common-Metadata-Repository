| Run | Phase | Queries | Intercept ms | µs per script candidate | µs per hit | R² (both) | R² (script cand. only) | R² (hits only) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| shared-1M | cold | 5 | 1543 | -18.1 | -7.77 | 0.68 | 0.05 | 0.63 |
| shared-1M | warm | 50 | 22 | 19.2 | -0.02 | 0.64 | 0.63 | 0.02 |
| ded-1M | cold | 10 | 384 | 4.3 | -0.37 | 0.81 | 0.36 | 0.80 |
| ded-1M | warm | 56 | 12 | 10.4 | -0.01 | 0.90 | 0.89 | 0.03 |
| ded-3M | cold | 10 | 1668 | -4.9 | -0.55 | 0.69 | 0.18 | 0.68 |
| ded-3M | warm | 56 | 116 | 29.7 | -0.04 | 0.34 | 0.33 | 0.01 |
