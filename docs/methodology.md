# Methodology

## Scope

The Sixth Man Multiplier evaluates reserve-player signals using the organizer-provided 2025–26 NBA regular-season data.

Basic screening contains all 566 observed team-player reserve pairs. Advanced analysis and the dashboard focus on the 278 pairs that passed the original offensive screening rule. Team spells are kept separate when a player appears for multiple teams.

All results are observational associations intended to prioritize film review, not causal estimates of individual player value.

## Metrics

All rates are expressed per 100 possessions.

- Offensive Rating (ORtg) = 100 × offensive points / offensive possessions
- Defensive Rating (DRtg) = 100 × opponent offensive points / defensive possessions
- Offensive Effect = ORtg ON − ORtg OFF
- Defensive Impact = DRtg OFF − DRtg ON
- Net Effect = Offensive Effect + Defensive Impact

A positive defensive impact means opponents scored less efficiently with the focal player on the floor.

## Comparison models

- M0 — Basic ON/OFF
- M1 — Same Four teammates
- M2 — Same Four + Score Situation (primary dashboard model)
- M3 — Same Four + Same Game
- M4 — Same Four + Same Game + Score Situation
- M5 — Same Four + Same Game + Exact Opponent Lineup

## Same-Four matching

For an ON possession, the focal player is removed from the five-player lineup and the remaining four teammates define the comparison key.

For an OFF possession, all five possible four-player subsets are considered. Only keys with both ON and OFF exposure within the required comparison stratum are retained.

OFF possessions that participate in multiple valid matched groups divide their unit weight across those groups rather than being counted at full weight repeatedly.

Offensive and defensive matching are performed separately. Their matched possessions, games, replacement players and weights can therefore differ.

## Score situation

Score context uses the focal team's margin at the start of the possession:

- Trailing: margin < -5
- Close Game: -5 through +5 inclusive
- Leading: margin > +5

For defensive possessions, the supplied offensive score margin is reversed to the focal team's perspective.

## Sample screens

Basic provisional season screen:

- at least 20 reserve appearances
- at least 500 ON and 500 OFF offensive possessions

Advanced matched-component screen:

- at least 100 unique matched ON possessions
- at least 100 unique matched OFF possessions
- at least 10 ON games
- at least 10 OFF games

A displayed advanced Net estimate requires both offensive and defensive components to satisfy the delivered two-sided sample rule and have an available joint interval.

## Uncertainty

Both Basic and Advanced inference use 1,000 whole-game bootstrap draws.

For advanced models, the same game-level resampling multiplicities are used for offense and defense within each Net replicate. The Net confidence interval is therefore computed directly from the joint bootstrap distribution rather than by adding separate interval endpoints.

Advanced intervals require at least 90% valid bootstrap draws.

## Evidence labels

The delivered M2 evidence framework combines:

- interval direction
- matched-sample qualification
- robustness diagnostics
- leave-one-game-out influence checks
- sensitivity-family agreement
- multiple-comparison adjustment

Evidence labels include Stronger Evidence, Consistent Exploratory Evidence, Limited Evidence, Inconclusive, Insufficient Sample and Unstable Bootstrap where applicable.

A large point estimate can still be Inconclusive when uncertainty or robustness does not support a directional claim.

## Interpretation

The dashboard is a screening and decision-support tool.

It answers:

> Which reserve-player signals survive a fairer two-way comparison and deserve deeper film review?

It does not identify causal player effects, prescribe playing time, or rank the NBA's objectively best sixth men.
