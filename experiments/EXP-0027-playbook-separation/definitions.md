# EXP-0027 Playbook Identities

The classification timestamp is the closed 4H sweep confirmation. Only the
latest Daily structure break confirmed by that timestamp is used.

| Family | Identity | Interpretation |
| --- | --- | --- |
| `TREND_CONTINUATION` | Signal side equals latest Daily break direction | A 4H liquidity raid and MSS resumption inside Daily structure |
| `HTF_LIQUIDITY_REVERSAL` | Signal side opposes latest Daily break direction | A strong 4H liquidity raid and MSS attempting to reverse Daily structure |
| `UNCLASSIFIED` | No Daily break was available | Preserved separately; never forced into a named playbook |

Daily `BOS` versus `MSS` is reported as context within each family. It does not
create extra votes, alter eligibility, or use trade outcomes to assign identity.
