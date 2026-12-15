------------------------------ MODULE LagPath ------------------------------
(***************************************************************************)
(* Symbolic companion of EventPath.tla for Apalache: one forge field read  *)
(* by event reads that a lagging replica answers, with replica lag and all *)
(* times as unbounded integers. It checks E4's ordering rules for any lag: *)
(*   Class = "record"  : equal dates ordered by a change record that comes *)
(*                       in the same response (Redmine journals);          *)
(*   Class = "settled" : equal dates ordered only by the settled read      *)
(*                       (sent Settle s after the baseline's anchor);      *)
(*   Class = "signal"  : the owner decision of 2026-11-26, a field with no *)
(*                       version: the event carries no value.              *)
(* Anchor = "answer" is the r14 fix (count the settled read's 60 s from    *)
(* the last answer of the read that wrote the baseline), "send" the rule   *)
(* Times are tenths of a second; Settle = 600 is 60 s. DateMoves = FALSE  *)
(* is a field whose changes move no date (a branch head, mergeable, a     *)
(* run's finished status): every answer then has the baseline's date.     *)
(* before it. Lag is a constant; BoundLag adds ASSUME-like Lag < Settle.   *)
(***************************************************************************)
EXTENDS Integers

CONSTANTS
  \* @type: Int;
  Lag,
  \* @type: Int;
  Settle,
  \* @type: Int;
  MaxV,
  \* @type: Str;
  Class,
  \* @type: Str;
  Anchor,
  \* @type: Bool;
  BoundLag,
  \* @type: Bool;
  DateMoves

VARIABLES
  \* @type: Int;
  now,
  \* @type: Int;
  nv,
  \* @type: Int -> Int;
  vt,
  \* @type: Int -> Int;
  val,
  \* @type: Bool;
  inflight,
  \* @type: Int;
  rs,
  \* @type: Int;
  bver,
  \* @type: Int;
  banchor,
  \* @type: Int;
  kver,
  \* @type: Int;
  kval,
  \* @type: Bool;
  regress,
  \* @type: Bool;
  spurious

vars == <<now, nv, vt, val, inflight, rs, bver, banchor, kver, kval, regress, spurious>>
V == 0 .. MaxV

CInit ==
  /\ Settle = 60 /\ MaxV = 4 /\ Lag >= 0 /\ (BoundLag => Lag < Settle)

\* the seed: version 0 at time 0, read and known by consumers, baseline anchored at 0
Init ==
  /\ now = 0 /\ nv = 0
  /\ vt = [v \in V |-> 0] /\ val = [v \in V |-> v]
  /\ inflight = FALSE /\ rs = 0
  /\ bver = 0 /\ banchor = 0 /\ kver = 0 /\ kval = 0
  /\ regress = FALSE /\ spurious = FALSE

\* time moves on by any positive amount
Tick == \E d \in Int : d > 0 /\ now' = now + d /\ UNCHANGED <<nv, vt, val, inflight, rs, bver, banchor, kver, kval, regress, spurious>>

\* time is in tenths of a second: each change has its own instant, and its date (updated_at) is
\* the second it falls in, so several changes may share one date
\* r15 B2: a branch head, mergeable, links and a run's finished status move no date (DateMoves = FALSE)
Date(v) == IF DateMoves THEN vt[v] \div 10 ELSE 0
Change ==
  /\ nv < MaxV
  /\ now > vt[nv]
  /\ nv' = nv + 1
  /\ vt' = [vt EXCEPT ![nv + 1] = now]
  /\ UNCHANGED <<now, val, inflight, rs, bver, banchor, kver, kval, regress, spurious>>

Send ==
  /\ ~inflight
  /\ inflight' = TRUE /\ rs' = now
  /\ UNCHANGED <<now, nv, vt, val, bver, banchor, kver, kval, regress, spurious>>

\* the replica answers the version that was current at some time tau in [rs - Lag, now]:
\* the forge as it was when served, no older than Lag before the send
Current(v, tau) == vt[v] <= tau /\ (v = nv \/ vt[v + 1] > tau)
Answerable(v) == v \in 0 .. nv /\ \E tau \in Int : tau >= rs - Lag /\ tau <= now /\ tau >= 0 /\ Current(v, tau)

\* E4 for one field: date order; equal dates by the class's rule
Accept(v) ==
  LET d == Date(v)
      bd == Date(bver)
      differs == val[v] # val[bver]
  IN IF d < bd THEN Class = "bait-older"   \* bait: the date guard removed
     ELSE IF d > bd THEN TRUE
     ELSE IF ~differs THEN TRUE
     ELSE CASE Class = "record" -> v > bver          \* the record id rises with every change
            [] Class = "settled" -> rs >= banchor + Settle
            [] Class = "signal" -> TRUE              \* no order is claimed for a signal
            [] Class = "at-once" -> TRUE             \* bait: a difference applied at once (branch heads before r15)
            [] OTHER -> FALSE

AnswerApply ==
  /\ inflight
  /\ \E v \in V :
       /\ Answerable(v)
       /\ inflight' = FALSE
       /\ IF Accept(v)
          THEN LET emits == val[v] # val[bver] IN
               /\ bver' = v
               /\ banchor' = IF Anchor = "answer" THEN now ELSE rs
               /\ kver' = IF emits /\ Class # "signal" THEN v ELSE kver
               /\ kval' = IF emits /\ Class # "signal" THEN val[v] ELSE kval
               /\ regress' = (regress \/ (emits /\ Class # "signal" /\ v < kver))
               /\ spurious' = (spurious \/ (emits /\ Class # "signal" /\ val[v] = kval))
          ELSE UNCHANGED <<bver, banchor, kver, kval, regress, spurious>>
  /\ UNCHANGED <<now, nv, vt, val, rs>>

Next == Tick \/ Change \/ Send \/ AnswerApply

\* no event about a state older than one already emitted; no event with no change
NoOlderState == ~regress
NoSpurious == ~spurious
Safety == NoOlderState /\ NoSpurious
=============================================================================
