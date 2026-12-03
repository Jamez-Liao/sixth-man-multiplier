# Validation Summary

## End-to-end checks

The two-way extension was built on the validated possession and lineup pipeline and independently reconciled against the supplied analysis outputs.

Key checks completed:

- all 566 Basic offensive team-player results reproduced within supplied CSV rounding
- all 278 screened team-player pairs reproduced for the requested advanced overall comparisons
- M2 and M4 score-context results reproduced
- all 1,112 original offensive evidence labels reproduced
- offensive and defensive player-possession classification independently checked
- source package hash verified unchanged before and after analysis
- dashboard model/context values reconciled to the generated aggregate exports

No required validation check failed.

## Analysis coverage

The upstream possession reconstruction produced 247,003 counted possessions.

245,557 possessions, or 99.41%, met the initial analysis rules. This percentage is rule-based sample coverage, not an independent accuracy estimate.

Advanced matching coverage varies by model. The primary M2 Overall comparison has qualifying offensive and defensive matched samples for all 278 screened team-player pairs.

The stricter M5 exact-opponent-lineup model has lower coverage because of the additional matching restriction.

## Two-way ranking impact

Adding defense materially changes interpretation.

Across the original 278 screened pairs:

- Basic offense-to-net rank Spearman correlation: 0.719
- M2 offense-to-net rank Spearman correlation: 0.674
- only four members of each offensive top ten remain in the corresponding Net top ten

This confirms that an offense-only screen and a two-way screen are not interchangeable.

## Illustrative validated cases

### Bobby Portis — Milwaukee

- Basic Net: -1.2
- M2 Offense: +10.2
- M2 Defensive Impact: +6.5
- M2 Net: +16.7
- 95% Net interval: [+4.9, +33.1]

The matched two-way comparison reveals a positive association that Basic ON/OFF understated.

### Clint Capela — Houston

- Basic Net: +3.9
- M2 Offense: -0.4
- M2 Defensive Impact: +6.9
- M2 Net: +6.5
- 95% Net interval: [-5.1, +20.1]

Defense changes the interpretation, but the joint interval still spans zero.

### De'Anthony Melton — Golden State

- Basic Net: +18.8
- M2 Net: +19.2
- 95% Net interval: [-1.8, +50.2]

This is an example of why a large point estimate does not automatically imply strong evidence.

### Jock Landale — Memphis

- Basic Net: -6.5
- M2 Offense: +2.0
- M2 Defensive Impact: -13.3
- M2 Net: -11.3
- 95% Net interval: [-35.1, +17.1]

The original positive offensive signal does not survive a two-way interpretation, while the interval prevents a definitive negative causal claim.

## Scope of validation

Validation establishes internal reproducibility and consistency with the supplied competition data and analysis definitions.

It does not convert the observational estimates into causal player effects. Coaching usage, opponent assignments and other unobserved basketball context may still influence the estimates. The intended next step for supported or unusual signals is film review.

