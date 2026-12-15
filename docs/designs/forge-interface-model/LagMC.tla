---------------------------- MODULE LagMC ----------------------------
EXTENDS LagPath
CInitSettledAnswerBound == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0 /\ l < 600) /\ Class = "settled" /\ Anchor = "answer" /\ BoundLag = TRUE /\ DateMoves = TRUE
CInitSettledAnswerAny   == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "settled" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = TRUE
CInitSettledSendBound   == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0 /\ l < 600) /\ Class = "settled" /\ Anchor = "send" /\ BoundLag = TRUE /\ DateMoves = TRUE
CInitRecordAny          == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "record" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = TRUE
CInitSignalAny          == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "signal" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = TRUE
CInitBaitOlderAny       == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "bait-older" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = TRUE
\* r15 B2: fields that move no date (branch head, run finished status)
CInitNoDateSettledBound == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0 /\ l < 600) /\ Class = "settled" /\ Anchor = "answer" /\ BoundLag = TRUE /\ DateMoves = FALSE
CInitNoDateSignalAny    == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "signal" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = FALSE
CInitNoDateSettledAny   == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0) /\ Class = "settled" /\ Anchor = "answer" /\ BoundLag = FALSE /\ DateMoves = FALSE
CInitNoDateAtOnceBound  == Settle = 600 /\ MaxV = 4 /\ (\E l \in Int : Lag = l /\ l >= 0 /\ l < 600) /\ Class = "at-once" /\ Anchor = "answer" /\ BoundLag = TRUE /\ DateMoves = FALSE
=======================================================================
