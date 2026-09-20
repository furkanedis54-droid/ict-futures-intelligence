# EXP-0025 measurement contract

All observations are computed after the existing H1 rejection has confirmed,
using only facts whose `available_at` or confirmation timestamp is no later
than that entry decision. The observations cannot veto, resize, delay, or alter
the baseline trade.

The source FVG is the direction-compatible 1H gap whose publication timestamp
equals the frozen base signal timestamp and whose proximal boundary equals the
base entry. ATR20 uses only the 20 complete 1H candles preceding that FVG's
publication, plus the earlier close needed for true range. It never includes
the FVG publication candle or later data.

Order blocks and breakers may be derived from the complete dataset for
efficiency, but a zone counts only if it was already created and still active
at the entry timestamp. A future lifecycle resolution must therefore be
interpreted point-in-time: `resolved_at > entry_time` means it was active then.

No aggregate PD-array score will be calculated. Daily value location, FVG
geometry, OB overlap, and breaker overlap remain separate labels because they
partly repeat structure and location information.
