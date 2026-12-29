## By level

| level | scenarios | tasks | actual share (min/mean/max) | stale pub | stale ours | aware pub | aware ours |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 10% | 630 | 18176 | 0.043 / 0.155 / 0.500 | 83.90% | 83.29% | 94.84% | 94.45% |
| 30% | 630 | 18176 | 0.067 / 0.314 / 0.833 | 78.37% | 77.90% | 93.44% | 93.04% |
| 50% | 630 | 18176 | 0.125 / 0.519 / 1.000 | 74.26% | 73.80% | 92.35% | 91.91% |

## By operator and level

| operator | level | scenarios | tasks | actual share (mean) | stale pub | stale ours | aware pub | aware ours |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rename | 10% | 158 | 4549 | 0.155 | 84.39% | 83.73% | 98.53% | 98.18% |
| rename | 30% | 158 | 4549 | 0.313 | 78.79% | 78.26% | 98.42% | 98.04% |
| rename | 50% | 158 | 4549 | 0.519 | 74.43% | 73.91% | 98.33% | 97.85% |
| renest | 10% | 158 | 4549 | 0.155 | 84.17% | 83.60% | 98.46% | 98.18% |
| renest | 30% | 158 | 4549 | 0.313 | 78.63% | 78.08% | 98.40% | 97.98% |
| renest | 50% | 158 | 4549 | 0.519 | 74.37% | 73.95% | 98.35% | 97.93% |
| retype | 10% | 156 | 4529 | 0.155 | 82.78% | 82.20% | 98.30% | 97.88% |
| retype | 30% | 156 | 4529 | 0.314 | 77.43% | 77.13% | 98.34% | 98.01% |
| retype | 50% | 156 | 4529 | 0.519 | 73.79% | 73.39% | 98.26% | 97.90% |
| remove | 10% | 158 | 4549 | 0.155 | 84.24% | 83.62% | 84.08% | 83.58% |
| remove | 30% | 158 | 4549 | 0.313 | 78.63% | 78.13% | 78.63% | 78.15% |
| remove | 50% | 158 | 4549 | 0.519 | 74.46% | 73.93% | 74.50% | 73.99% |

## How far the actual share missed its target

- 10%: 239 of 630 scenarios off by more than 5 points, 108 by more than 10, worst 0.400
- 30%: 386 of 630 scenarios off by more than 5 points, 278 by more than 10, worst 0.533
- 50%: 483 of 630 scenarios off by more than 5 points, 292 by more than 10, worst 0.500
- collections under 20 documents: 133 of 158

scenarios with tasks: 1890; databases: 158; operators: {'rename': 474, 'renest': 474, 'retype': 468, 'remove': 474}
