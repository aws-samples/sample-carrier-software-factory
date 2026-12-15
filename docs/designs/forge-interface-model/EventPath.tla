----------------------------- MODULE EventPath -----------------------------
(***************************************************************************)
(* The event path of the forge-interface design (rules E1 to E9). It was  *)
(* ported from the design's earlier explicit-state Python model, which it *)
(* replaces, and keeps that model's structure: one state variable S holds *)
(* the whole state as a record, and each step of the path is a pure       *)
(* operator from a state to a state. The scenario constants and the rule  *)
(* set R come from a module in models/ (README.md).                        *)
(*                                                                         *)
(* Encoding:                                                               *)
(*  - times are doubled, so a half tick (R14H) is +1;                     *)
(*  - NONE (-1) stands for "none" in times, versions and indexes;         *)
(*  - forge versions are numbered from 0: version v is S.fo[i].h[v+1];    *)
(*  - field indexes are 1-based;                                          *)
(*  - a deleted object's history entry has v = <<>>;                      *)
(*  - absent records (b, K, rc, rd, poll, cache row, cr) have has = FALSE.*)
(***************************************************************************)
EXTENDS Integers, Sequences, FiniteSets, TLC

CONSTANTS
  N, Kind, Name, Parent, Target, HeadOf, HistEmpty, Created0, Hist0, InitT, S0, SeedChange, Recon,
  Script, Modes0, System, Lost, Dup, Stale, StaleKinds, Restarts, Flips,
  StaleListMerg, CacheOn, PageCap, ApprMovesUpd, Lag404, GhGone, StreamStops,
  ReplayStream, MixAppr, LongLag, Mix, MixBack, DateAfterPage, SplitAtt,
  Lag404Base, R, Bait

VARIABLE S

NONE == -1
NR == "-"
UNK == "?"
CHK == "chk"
Obj == 0 .. (N - 1)
LI == 0 .. 3
ListName == <<"issues", "mrs", "notes", "ci">>
LIVE == {"running", "failed", "passed"}

Max(a, b) == IF a >= b THEN a ELSE b
Min(a, b) == IF a <= b THEN a ELSE b
SeqMax(s) == CHOOSE x \in {s[k] : k \in DOMAIN s} : \A k \in DOMAIN s : s[k] <= x
Last(s) == s[Len(s)]

Fields(kind) ==
  CASE kind = "issue"   -> <<"labels", "state">>
    [] kind = "issuel"  -> <<"labels", "state", "links">>
    [] kind = "mr"      -> <<"labels", "appr", "merg">>
    [] kind = "comment" -> <<"body">>
    [] kind = "checks"  -> <<"status">>
    [] kind = "branch"  -> <<"head">>
    [] kind = "runs"    -> <<"p1", "p2">>
NF(i) == Len(Fields(Kind[i]))

ListOf(kind) ==
  CASE kind \in {"issue", "issuel"} -> 0
    [] kind \in {"mr", "branch"}    -> 1
    [] kind = "comment"             -> 2
    [] kind \in {"checks", "runs"}  -> 3

\* the field an MR or issue read takes from its second call (/approvals, /reviews; links)
HasSecond(kind) == kind \in {"mr", "issuel"}
SecondIdx(kind) == IF kind = "mr" THEN 2 ELSE 3

Att(x) == IF x \in {"running2", "failed2", "passed2"} THEN 2 ELSE 1
Strip(x) == CASE x = "running2" -> "running" [] x = "failed2" -> "failed"
              [] x = "passed2" -> "passed" [] OTHER -> x
Add2(x) == CASE x = "running" -> "running2" [] x = "failed" -> "failed2"
             [] x = "passed" -> "passed2" [] OTHER -> x
Rank(x) == CASE x = "none" -> 0 [] x = "running" -> 1 [] OTHER -> 2
OlderRun(new, old) == IF Att(new) # Att(old) THEN Att(new) < Att(old)
                      ELSE Rank(Strip(new)) < Rank(Strip(old))

\* bit helpers for the 2-bit signal mark sg
B0(x) == x % 2
B1(x) == (x \div 2) % 2
BOr(a, b) == Max(B0(a), B0(b)) + 2 * Max(B1(a), B1(b))
ClrB0(x) == 2 * B1(x)
SetB0(x) == 2 * B1(x) + 1

\* ------------------------------------------------------------ rules
ApprRule(Rx) == Rx.composite \/ Rx.appr_settle
RecRule(Rx) == Rx.composite \/ Rx.record_same_call
GoneRule(Rx) == Rx.composite \/ Rx.gone_settled
PagesRule(Rx) == Rx.composite \/ Rx.pages_agree
WithoutPart(Rx, part) ==
  IF ~Rx.composite THEN [Rx EXCEPT ![part] = FALSE]
  ELSE [[Rx EXCEPT !.composite = FALSE, !.appr_settle = TRUE, !.record_same_call = TRUE,
                   !.gone_settled = TRUE, !.pages_agree = TRUE] EXCEPT ![part] = FALSE]

\* the rule record each method runs under (a bait patches one method)
RApply ==
  CASE Bait = "b09" -> [R EXCEPT !.parent_cascade = FALSE]
    [] Bait = "b10" -> [R EXCEPT !.gone_moved = FALSE]
    [] Bait \in {"b22", "b23"} -> WithoutPart(R, "record_same_call")
    [] Bait = "b24" -> WithoutPart(R, "gone_settled")
    [] Bait = "b25" -> WithoutPart(R, "pages_agree")
    [] Bait = "b26" -> [R EXCEPT !.composite = FALSE]
    [] Bait \in {"b27", "b28"} -> [R EXCEPT !.settle_from_answer = FALSE]
    [] Bait = "b21" -> [WithoutPart(R, "appr_settle") EXCEPT !.record_same_call = FALSE]
    [] Bait \in {"b30", "b31"} -> [R EXCEPT !.signal_only = FALSE]
    [] Bait \in {"b32", "b33"} -> [R EXCEPT !.consumer_baseline = FALSE]
    [] Bait \in {"b34", "b35"} -> [R EXCEPT !.signal_whole = FALSE]
    [] Bait = "b36" -> [R EXCEPT !.branch_settle = FALSE]
    [] Bait = "b37" -> [R EXCEPT !.run_finish_settle = FALSE]
    [] OTHER -> R
RAnswer == IF Bait = "b11" THEN [R EXCEPT !.run_attempt = FALSE] ELSE R
RPollEnd == CASE Bait = "b06" -> [R EXCEPT !.equal_date_due = FALSE]
              [] Bait = "b13" -> [R EXCEPT !.net_reads_open_mrs = FALSE]
              [] Bait = "b38" -> [R EXCEPT !.target_lift = FALSE]
              [] OTHER -> R
RPollStart == IF Bait = "b29" THEN [R EXCEPT !.mark_from_send = FALSE] ELSE R
RInit == IF Bait = "b39" THEN [R EXCEPT !.seed_signal = FALSE] ELSE R
RRuns(Rx) == IF Bait = "b14" THEN [Rx EXCEPT !.removed_run = FALSE] ELSE Rx

\* ------------------------------------------------------------ forge
ExistsRaw(fo, i) == Len(fo[i].h) > 0 /\ Last(fo[i].h).v # <<>>
Exists(fo, i) == ExistsRaw(fo, i) /\ (IF Parent[i] = NONE THEN TRUE ELSE ExistsRaw(fo, Parent[i]))
Cur(X, i) == Last(X.fo[i].h)
H(X, i, ver) == X.fo[i].h[ver + 1]
CurVer(X, i) == Len(X.fo[i].h) - 1

MovesUpd(kind, f) ==
  IF kind \in {"checks", "branch", "runs"} THEN FALSE
  ELSE IF f = "merg" THEN FALSE
  ELSE IF f = "appr" THEN ApprMovesUpd
  ELSE IF f = "links" THEN FALSE
  ELSE TRUE

Polled(X, li) == X.mode[li] = "p" \/ X.pend[li] > 0 \/ R.safety_net
Signal(X, i) == IF X.mode[ListOf(Kind[i])] = "w" THEN [X EXCEPT !.net[i] = @ + 1] ELSE X
PushHist(X, i, u, v) == [X EXCEPT !.fo[i].h = Append(@, [u |-> u, v |-> v])]
ApplyCh(vals, ch) ==
  [k \in DOMAIN vals |-> LET J == {j \in DOMAIN ch : ch[j][1] = k}
                         IN IF J = {} THEN vals[k] ELSE ch[CHOOSE j \in J : TRUE][2]]
TouchParent(X, p, tt) == PushHist(X, p, tt, Cur(X, p).v)

ForgeOp(X0, op) ==
  LET X == IF op.same THEN X0 ELSE [X0 EXCEPT !.t = @ + 2]
      tt == X.t
      i == op.i
  IN CASE op.k = "set" ->
            LET c == Cur(X, i)
                mv == \E j \in DOMAIN op.ch : MovesUpd(Kind[i], Fields(Kind[i])[op.ch[j][1]])
                X1 == PushHist(X, i, IF mv /\ c.u # NONE THEN tt ELSE c.u, ApplyCh(c.v, op.ch))
                X2 == IF Kind[i] = "comment" THEN TouchParent(X1, Parent[i], tt) ELSE X1
                X3 == Signal(X2, i)
            IN IF op.write
               THEN [X3 EXCEPT !.cache = [g |-> @.g + 1, row |-> [has |-> FALSE]],
                               !.wv = CurVer(X3, i)]
               ELSE X3
       [] op.k = "create" ->
            LET hasU == Kind[i] \notin {"checks", "branch"}
                X1 == [X EXCEPT !.fo[i] = [c |-> tt, h |-> <<[u |-> IF hasU THEN tt ELSE NONE, v |-> op.cvals]>>,
                                           comp |-> Kind[i] = "mr"]]
                X2 == IF Kind[i] = "comment" THEN TouchParent(X1, Parent[i], tt) ELSE X1
            IN Signal(X2, i)
       [] op.k = "delete" -> Signal(PushHist(X, i, Cur(X, i).u, <<>>), i)
       [] op.k = "tick" -> X
       [] op.k = "push0" -> Signal(PushHist(X, i, NONE, <<op.head>>), i)
       [] op.k = "async" -> PushHist(X, i, Cur(X, i).u, ApplyCh(Cur(X, i).v, op.ch))
       [] op.k = "push" ->
            LET X1 == Signal(PushHist(X, i, NONE, <<op.head>>), i)
                mi == op.mrs[1][1]
                c == Cur(X1, mi)
                X2 == PushHist(X1, mi, c.u, [c.v EXCEPT ![3] = op.mrs[1][2]])
            IN IF op.mrs = <<>> THEN X1 ELSE [X2 EXCEPT !.fo[mi].comp = TRUE]

\* r10: fields with an ordered change record; r11: approvals are not one any more under the approvals rule
RecFields(Rx, kind) ==
  CASE kind = "issue" -> {1, 2}
    [] kind = "mr" -> IF ApprRule(Rx) THEN {1} ELSE {1, 2}
    [] OTHER -> {}
Changed(X, i, k, RF) ==   \* Python version k (>= 1) changes a record field
  LET h == X.fo[i].h IN h[k + 1].v # <<>> /\ h[k].v # <<>> /\ \E x \in RF : h[k + 1].v[x] # h[k].v[x]
Rec(Rx, X, i, ver) ==
  Cardinality({k \in 1 .. ver : Changed(X, i, k, RecFields(Rx, Kind[i]))})
RecShows(Rx, X, i, n, vals) ==
  LET RF == RecFields(Rx, Kind[i])
      h == X.fo[i].h
      Ks == {k \in 1 .. (Len(h) - 1) : Changed(X, i, k, RF) /\ Rec(Rx, X, i, k) = n}
  IN Ks = {} \/ LET k == CHOOSE k \in Ks : TRUE
                IN \A x \in RF : h[k + 1].v[x] # h[k].v[x] => vals[x] = h[k + 1].v[x]

\* ------------------------------------------------------------ answers
NoSnap == [code |-> "ok", ver |-> NONE, upd |-> NONE, vals |-> <<>>, arec |-> NONE, fv |-> <<>>,
           split |-> FALSE, sendv |-> NONE, late |-> FALSE, shape |-> 0]
Code(c) == [NoSnap EXCEPT !.code = c, !.shape = 1]
Answer(X, i, back, mx) ==
  IF ~Exists(X.fo, i)
  THEN IF GhGone # "" /\ Kind[i] = "issue" /\ Len(X.fo[i].h) > 0 THEN Code(GhGone) ELSE Code("404")
  ELSE LET h == X.fo[i].h
           ver == Len(h) - 1 - back
           e == h[ver + 1]
           v1 == IF mx /\ Kind[i] = "mr" /\ ver >= 2 THEN [e.v EXCEPT ![2] = h[ver - 1].v[2]] ELSE e.v
           v2 == IF X.fo[i].comp /\ back = 0 /\ Kind[i] = "mr" THEN [v1 EXCEPT ![3] = CHK] ELSE v1
           v3 == IF Kind[i] = "checks" /\ ~RAnswer.run_attempt THEN <<Strip(v2[1])>> ELSE v2
           v4 == IF Kind[i] = "runs" THEN [k \in DOMAIN v3 |-> IF v3[k] = "gone" THEN "none" ELSE v3[k]] ELSE v3
       IN [NoSnap EXCEPT !.ver = ver, !.upd = e.u, !.vals = v4, !.shape = 3]

GoneNone(x) == IF x = "gone" THEN "none" ELSE x
AnswerMix(X, i, ob, rb, ab, rbacks) ==
  LET h == X.fo[i].h
      cur == Len(h) - 1
  IN IF rbacks # <<>>
     THEN [NoSnap EXCEPT !.ver = cur, !.upd = NONE,
             !.vals = [k \in DOMAIN rbacks |-> GoneNone(h[cur - rbacks[k] + 1].v[k])],
             !.fv = [k \in DOMAIN rbacks |-> cur - rbacks[k]], !.shape = 5]
     ELSE LET vo == cur - ob
              e == h[vo + 1]
              ka == SecondIdx(Kind[i])
              v1 == IF HasSecond(Kind[i]) THEN [e.v EXCEPT ![ka] = h[cur - ab + 1].v[ka]] ELSE e.v
              fv0 == [k \in DOMAIN e.v |-> vo]
              fv1 == IF HasSecond(Kind[i]) THEN [fv0 EXCEPT ![ka] = cur - ab] ELSE fv0
              v2 == IF X.fo[i].comp /\ ob = 0 /\ Kind[i] = "mr" THEN [v1 EXCEPT ![3] = CHK] ELSE v1
          IN [NoSnap EXCEPT !.ver = vo, !.upd = e.u, !.vals = v2, !.arec = Rec(R, X, i, cur - rb),
                            !.fv = fv1, !.shape = 5]

\* ------------------------------------------------------------ due table
\* E3 states: st idle 0, due 1, running 2; more = one more due while running
MakeDue(Rx, X, i, sig, lift) ==
  LET bb == X.b[i]
      dd == X.d[i]
      sb == IF sig THEN 1 ELSE 0
  IN IF Bait = "b01" /\ dd.st = 2 THEN X
     ELSE IF bb.has /\ bb.tomb /\ ~(lift /\ Rx.gone_on_404) THEN X
     ELSE LET X1 == IF bb.has /\ bb.tomb THEN [X EXCEPT !.b[i].tomb = FALSE] ELSE X
              nd == CASE dd.st = 0 -> [dd EXCEPT !.st = 1, !.sg = sb]
                      [] dd.st = 1 -> [dd EXCEPT !.sg = BOr(@, sb)]
                      [] dd.st = 2 -> [dd EXCEPT !.more = 1, !.sg = BOr(@, 2 * sb)]
          IN [X1 EXCEPT !.d[i] = nd]

Finish(Rx, X, i, again, more, chk, stl, sg, found) ==
  LET late == B0(sg) = 1 /\ (Rx.late_always \/ ~found)
      nsg == IF more = 1 THEN B1(sg) ELSE 0
      st == IF again \/ more = 1 \/ late THEN 1 ELSE 0
  IN [X EXCEPT !.d[i] = [st |-> st, more |-> 0, chk |-> chk,
                         stl |-> IF st = 1 THEN stl ELSE 0, sg |-> IF st = 1 THEN nsg ELSE 0]]

\* ------------------------------------------------------------ ghost consumer knowledge
Bad(X, msg) == IF X.bad = "" THEN [X EXCEPT !.bad = msg] ELSE X
FreshK(i, ver) == [has |-> TRUE, tup |-> FALSE, kv |-> [k \in 1 .. NF(i) |-> ver],
                   vals |-> [k \in 1 .. NF(i) |-> UNK]]
BumpK(K0, fi, ver, x) ==
  IF Mix = ""
  THEN [K0 EXCEPT !.kv = [k \in DOMAIN @ |-> Max(ver, @[fi])], !.vals[fi] = x]
  ELSE [K0 EXCEPT !.tup = TRUE, !.kv[fi] = Max(ver, @), !.vals[fi] = x]
Msg(i, fi, what) == what \o " " \o Name[i] \o "." \o Fields(Kind[i])[fi]

\* owner decision of 2026-11-26 (decision 18): a field the forge gives no version for (mergeable,
\* approvals, links; on GitHub also issue and PR labels and state, and a comment body) is signal-only:
\* its event names object and field and carries no value. Past the 60 s bound (LongLag) the ghost
\* records what the mirror got and checks no order; the known version does not move
SigField(kind, f) ==
  IF f \in {"merg", "appr", "links"} THEN TRUE
  ELSE IF kind = "branch" THEN RApply.signal_whole        \* r15 B2: a branch head has no order of its own
  ELSE IF ~RApply.signal_whole /\ System = "github" /\ f = "state" THEN FALSE  \* 68dea0da: state stands in for title etc.
  ELSE System = "github" /\ ((kind \in {"issue", "issuel", "mr"} /\ f \in {"labels", "state"})
                             \/ (kind = "comment" /\ f = "body"))
\* r15 B2: a signal-only field, or (signal_whole) a change this apply orders only by the settled read (X.un).
\* The ghost emits run only inside apply, so they run under apply's rule record.
IsSignal(X, i, fi) ==
  RApply.signal_only /\ (SigField(Kind[i], Fields(Kind[i])[fi]) \/ (RApply.signal_whole /\ fi \in X.un))
GhostEmitV(X, i, ver, fi, x) ==
  LET K0 == IF X.K[i].has THEN X.K[i] ELSE FreshK(i, ver)
      h == X.fo[i].h
      X1 == IF Kind[i] # "runs" /\ ver < Len(h) /\ h[ver + 1].v # <<>>
               /\ h[ver + 1].v[fi] \notin {CHK, "gone"} /\ h[ver + 1].v[fi] # x
            THEN Bad(X, Msg(i, fi, "OLDER STATE: emitted " \o x \o " but the forge held "
                                   \o h[ver + 1].v[fi] \o " at version " \o ToString(ver) \o " on"))
            ELSE X
      X2 == IF ver < K0.kv[fi] THEN Bad(X1, Msg(i, fi, "REGRESSION: version " \o ToString(ver) \o " < known on"))
            ELSE IF K0.vals[fi] = x THEN Bad(X1, Msg(i, fi, "SPURIOUS: consumers already hold " \o x \o " on"))
            ELSE X1
  IN [X2 EXCEPT !.K[i] = BumpK(K0, fi, ver, x)]

GhostEmit(X, i, ver, fi, x) ==
  LET sig == IsSignal(X, i, fi)
      K0 == IF X.K[i].has THEN X.K[i] ELSE FreshK(i, ver)
      h == X.fo[i].h
      v == IF ver >= 1 /\ ver - 1 < Len(h) /\ h[ver].v # <<>> THEN ver - 1 ELSE ver
      xl == IF v < Len(h) /\ h[v + 1].v # <<>> THEN h[v + 1].v[fi] ELSE x
  IN IF sig /\ ~RApply.consumer_baseline
     \* r15 B1 (the doc at 68dea0da): field.changed carries no value and its consumer reads the field live,
     \* from a replica one version behind the one the event read saw (within the 60 s bound)
     THEN [X EXCEPT !.K[i] = [K0 EXCEPT !.vals[fi] = xl]]
     ELSE IF sig /\ LongLag
     \* past the 60 s bound: a signal with no value; the known version does not move
     THEN [X EXCEPT !.K[i] = [K0 EXCEPT !.vals[fi] = x]]
     ELSE GhostEmitV(X, i, ver, fi, x)

GhostSilent(X, i, ver, fi, x) ==
  IF ~X.K[i].has /\ ~(Kind[i] \in {"branch", "checks"} /\ (Kind[i] = "branch" \/ x = "none"))
  THEN Bad(X, "LOST: " \o Name[i] \o " written to the baseline with no event")
  ELSE LET K0 == IF X.K[i].has THEN X.K[i] ELSE FreshK(i, ver)
           X1 == IF K0.vals[fi] # x THEN Bad(X, Msg(i, fi, "LOST: absorbed with no event:")) ELSE X
       IN [X1 EXCEPT !.K[i] = BumpK(K0, fi, ver, x)]

\* ------------------------------------------------------------ event log
Emit(X, i, name, f, x, ver) ==
  LET vs == {X.log[p].v : p \in {p \in DOMAIN X.log : X.log[p].i = i}}
      v0 == 1 + (IF vs = {} THEN 0 ELSE CHOOSE m \in vs : \A y \in vs : y <= m)
      v == IF \E p \in DOMAIN X.pe : X.pe[p].i = i /\ X.pe[p].v = v0 THEN Last(X.pe).v ELSE v0
  IN [X EXCEPT !.pe = Append(@, [i |-> i, name |-> name, f |-> f, x |-> x, v |-> v])]


\* ------------------------------------------------------------ E4 apply
RECURSIVE OpenFields(_, _, _, _, _)
OpenFields(X, i, nv, fvf, k) ==
  IF k > Len(nv) THEN X
  ELSE OpenFields(IF nv[k] # NR THEN GhostEmit(X, i, fvf[k], k, nv[k]) ELSE X, i, nv, fvf, k + 1)

RECURSIVE UpdFields(_, _, _, _, _, _, _, _, _, _)
UpdFields(Rx, X, i, nv, old, fvf, ver, k, nb, hc) ==
  IF k > Len(nv) THEN [s |-> X, nb |-> nb, hc |-> hc]
  ELSE LET x == nv[k]
           f == Fields(Kind[i])[k]
       IN IF x = NR THEN UpdFields(Rx, X, i, nv, old, fvf, ver, k + 1, nb, hc)
          ELSE IF old[k] = NR
          THEN UpdFields(Rx, IF Rx.nr_emits THEN Emit(GhostEmit(X, i, fvf[k], k, x), i, "updated", f, <<x>>, ver)
                             ELSE GhostSilent(X, i, fvf[k], k, x),
                         i, nv, old, fvf, ver, k + 1, [nb EXCEPT ![k] = x], hc)
          ELSE IF x # old[k]
          THEN UpdFields(Rx, Emit(GhostEmit(X, i, fvf[k], k, x), i, "updated", f, <<x>>, ver),
                         i, nv, old, fvf, ver, k + 1, [nb EXCEPT ![k] = x], hc \/ Kind[i] = "branch")
          ELSE UpdFields(Rx, GhostSilent(X, i, fvf[k], k, x), i, nv, old, fvf, ver, k + 1, nb, hc)

RECURSIVE MakeDueMRs(_, _, _, _)
MakeDueMRs(Rx, X, bi, j) ==  \* E7: every open MR that targets branch bi
  IF j >= N THEN X
  ELSE MakeDueMRs(Rx, IF Kind[j] = "mr" /\ Target[j] = bi /\ Exists(X.fo, j) THEN MakeDue(Rx, X, j, FALSE, FALSE) ELSE X,
                  bi, j + 1)

ApplyObj(Rx, X, i, snap, gen, dd, bb) ==
  LET ver == snap.ver
      upd == snap.upd
      vals == snap.vals
      fv == snap.fv
      fvf == [k \in DOMAIN vals |-> IF fv # <<>> THEN fv[k] ELSE ver]
      kind == Kind[i]
      hasB == bb.has
      staleA == (hasB /\ bb.u # NONE /\ upd # NONE /\ upd < bb.u)
                \/ (Rx.check_order /\ kind = "checks" /\ hasB /\ OlderRun(vals[1], bb.v[1]))
                \/ (PagesRule(Rx) /\ kind = "checks" /\ snap.split)
      settleA == ApprRule(Rx) /\ ~staleA /\ HasSecond(kind) /\ hasB /\ dd.stl # 2
                 /\ LET ka == SecondIdx(kind) IN vals[ka] \notin {NR, CHK} /\ bb.v[ka] # NR /\ vals[ka] # bb.v[ka]
      differs == \E k \in DOMAIN vals : vals[k] # CHK /\ vals[k] # NR /\ bb.v[k] # NR /\ vals[k] # bb.v[k]
      eqd == Rx.equal_date_settle /\ ~settleA /\ ~staleA /\ hasB /\ bb.u # NONE /\ upd = bb.u /\ differs
      brcOn == System \in (IF RecRule(Rx) THEN {"redmine"} ELSE {"github", "redmine"}) /\ X.rc[i].has
      arec0 == IF snap.arec = NONE THEN Rec(Rx, X, i, ver) ELSE snap.arec
      arec == IF snap.arec # NONE /\ brcOn /\ arec0 > X.rc[i].n /\ ~RecShows(Rx, X, i, arec0, vals)
              THEN X.rc[i].n ELSE arec0
      eqStale == eqd /\ Rx.equal_date_record /\ brcOn /\ arec < X.rc[i].n
      eqSettle == eqd /\ ~(Rx.equal_date_record /\ brcOn /\ arec # X.rc[i].n) /\ dd.stl # 2
      recNewer == eqd /\ Rx.equal_date_record /\ brcOn /\ arec > X.rc[i].n
      branchSettle == Rx.branch_settle /\ ~(settleA \/ eqSettle) /\ ~(staleA \/ eqStale) /\ kind = "branch"
                      /\ hasB /\ vals # bb.v /\ dd.stl # 2   \* r15 B2: a different head waits for a settled read
      \* r15 B2: only the settled read (or nothing) orders this answer's changes
      unord == hasB /\ ~recNewer /\ (kind = "branch" \/ (bb.u # NONE /\ upd = bb.u))
      stale == staleA \/ eqStale
                \/ (Rx.equal_date_confirm /\ dd.stl = 0 /\ hasB /\ bb.u # NONE /\ upd = bb.u /\ differs)
  IN IF settleA \/ eqSettle \/ branchSettle THEN Finish(Rx, X, i, TRUE, dd.more, dd.chk, 2, ClrB0(dd.sg), FALSE)
     ELSE IF stale
     THEN LET again == dd.stl = 0
              X1 == Finish(Rx, X, i, again, dd.more, dd.chk, IF again THEN 1 ELSE dd.stl,
                           IF again THEN ClrB0(dd.sg) ELSE dd.sg, FALSE)
          IN IF again /\ Rx.late_always /\ B0(dd.sg) = 1 THEN [X1 EXCEPT !.d[i].sg = SetB0(@)] ELSE X1
     ELSE
       LET Xc == [X EXCEPT !.un = IF unord THEN DOMAIN vals ELSE {}]
           nv == [k \in DOMAIN vals |-> IF vals[k] = CHK THEN NR ELSE vals[k]]
           chkflag == \E k \in DOMAIN vals : vals[k] = CHK
           res ==
             IF ~hasB
             THEN CASE kind \in {"issue", "issuel", "mr"} ->
                         LET X1 == OpenFields(Xc, i, nv, fvf, 1)
                             X2 == IF ~X1.K[i].has THEN [X1 EXCEPT !.K[i] = FreshK(i, ver)] ELSE X1
                         IN [s |-> Emit(X2, i, "opened", "", nv, ver), nb |-> nv, hc |-> FALSE]
                    [] kind = "comment" ->
                         [s |-> IF Xc.fo[i].c >= S0
                                THEN Emit(GhostEmit(Xc, i, ver, 1, nv[1]), i, "comment.created", "body", <<nv[1]>>, ver)
                                ELSE IF Rx.note_seed_silent /\ upd < S0
                                THEN GhostSilent(Xc, i, ver, 1, nv[1])
                                ELSE Emit(GhostEmit(Xc, i, ver, 1, nv[1]), i, "comment.edited", "body", <<nv[1]>>, ver),
                          nb |-> nv, hc |-> FALSE]
                    [] kind = "checks" ->
                         [s |-> IF nv[1] # "none"
                                THEN Emit(GhostEmit(Xc, i, ver, 1, nv[1]), i, "pipeline", "status", <<nv[1]>>, ver)
                                ELSE GhostSilent(Xc, i, ver, 1, nv[1]),
                          nb |-> nv, hc |-> FALSE]
                    [] kind = "branch" -> [s |-> GhostSilent(Xc, i, ver, 1, nv[1]), nb |-> nv, hc |-> FALSE]
             ELSE UpdFields(Rx, Xc, i, nv, bb.v, fvf, ver, 1, bb.v, FALSE)
           Y == res.s
           fl0 == IF fv # <<>> THEN SeqMax(fv) ELSE ver
           fl == IF snap.sendv # NONE /\ ~Rx.settle_from_answer THEN Min(fl0, snap.sendv) ELSE fl0
           Y1 == [Y EXCEPT !.log = @ \o Y.pe,
                           !.b[i] = [has |-> TRUE, u |-> upd, v |-> res.nb, tomb |-> FALSE],
                           !.rc[i] = [has |-> TRUE, n |-> IF snap.arec = NONE THEN Rec(Rx, Y, i, ver) ELSE snap.arec,
                                      fl |-> fl]]
           Y2 == Finish(Rx, Y1, i, chkflag, dd.more, IF chkflag THEN Min(dd.chk + 1, 2) ELSE 0, 0, dd.sg, Len(Y.pe) > 0)
           Y3 == IF res.hc THEN MakeDueMRs(Rx, Y2, i, 0) ELSE Y2
       IN IF CacheOn /\ i = 0 /\ gen = Y3.cache.g /\ (~Y3.cache.row.has \/ upd >= Y3.cache.row.u)
          THEN [Y3 EXCEPT !.cache.row = [has |-> TRUE, ver |-> ver, u |-> upd]]
          ELSE Y3

\* E4 for the checks of a commit with several runs (r7 B4); baseline per run: "none" or its last status
RECURSIVE RunFields(_, _, _, _, _, _, _, _, _)
RunFields(X, i, vals, old, fvf, ver, k, nb, skip) ==
  IF k > Len(vals) THEN [s |-> X, nb |-> nb]
  ELSE IF k \in skip \/ vals[k] = "none" THEN RunFields(X, i, vals, old, fvf, ver, k + 1, nb, skip)
  ELSE IF vals[k] # old[k]
  THEN RunFields(Emit(GhostEmit(X, i, fvf[k], k, vals[k]), i, "pipeline", Fields("runs")[k], <<vals[k]>>, ver),
                 i, vals, old, fvf, ver, k + 1, [nb EXCEPT ![k] = vals[k]], skip)
  ELSE RunFields(GhostSilent(X, i, fvf[k], k, vals[k]), i, vals, old, fvf, ver, k + 1, nb, skip)

ApplyRuns(Rx, X, i, snap, dd) ==
  LET ver == snap.ver
      vals == snap.vals
      fvf == [k \in DOMAIN vals |-> IF snap.fv # <<>> THEN snap.fv[k] ELSE ver]
      old == IF X.b[i].has THEN X.b[i].v ELSE <<"none", "none">>
      Ks == DOMAIN vals
      gone(k) == vals[k] = "none" /\ old[k] \in LIVE
      back(k) == vals[k] # "none" /\ old[k] \in LIVE /\ Rank(vals[k]) < Rank(old[k])
      missing == {k \in Ks : (gone(k) /\ Rx.removed_run) \/ (back(k) /\ Rx.older_run_skip)}
      older == {k \in Ks : back(k) /\ Rx.older_run_skip}
      stale == (\E k \in Ks : (gone(k) /\ ~Rx.removed_run) \/ (back(k) /\ ~Rx.older_run_skip))
               \/ (older # {} /\ \A k \in Ks : vals[k] # "none" => k \in older)
      \* r15: two finished statuses of one attempt have no order: only a settled read applies them
      unord == {k \in Ks : k \notin missing /\ vals[k] # "none" /\ old[k] \in LIVE /\ Rank(vals[k]) = 2
                          /\ Rank(old[k]) = 2 /\ Att(vals[k]) = Att(old[k]) /\ vals[k] # old[k]}
      rfs == Rx.run_finish_settle /\ unord # {} /\ ~stale
  IN IF rfs /\ dd.stl # 2 THEN Finish(Rx, X, i, TRUE, dd.more, dd.chk, 2, ClrB0(dd.sg), FALSE)
     ELSE IF stale
     THEN LET again == dd.stl = 0
          IN Finish(Rx, X, i, again, dd.more, dd.chk, IF again THEN 1 ELSE dd.stl,
                    IF again THEN ClrB0(dd.sg) ELSE dd.sg, FALSE)
     ELSE LET res == RunFields([X EXCEPT !.un = IF rfs THEN unord ELSE {}], i, vals, old, fvf, ver, 1, old, missing)
              Y0 == [res.s EXCEPT !.log = @ \o res.s.pe,
                                  !.b[i] = [has |-> TRUE, u |-> NONE, v |-> res.nb, tomb |-> FALSE]]
              Y == IF Rx.run_finish_settle   \* r15: the settled read's anchor for the checks of a commit
                   THEN [Y0 EXCEPT !.rc[i] = [has |-> TRUE, n |-> 0, fl |-> IF snap.fv # <<>> THEN SeqMax(snap.fv) ELSE ver]]
                   ELSE Y0
          IN Finish(Rx, Y, i, FALSE, dd.more, dd.chk, 0, dd.sg, Len(res.s.pe) > 0)

NoRd == [has |-> FALSE]

Apply(Rx, X0, i) ==
  LET snap == X0.rd[i].snap
      gen == X0.rd[i].gen
      X == [X0 EXCEPT !.rd[i] = NoRd, !.pe = <<>>]
      dd == X.d[i]
      bb == X.b[i]
  IN IF snap.code = "404" /\ GoneRule(Rx) /\ bb.has /\ ~bb.tomb /\ dd.stl # 2
     THEN Finish(Rx, X, i, TRUE, dd.more, dd.chk, 2, ClrB0(dd.sg), FALSE)
     ELSE IF snap.code \in {"404", "410", "301"}
     THEN LET gone0 == Rx.gone_on_404 /\ (snap.code = "404" \/ Rx.gone_moved)
              gone == IF gone0 /\ Parent[i] # NONE /\ ~Exists(X.fo, Parent[i]) THEN Rx.parent_cascade ELSE gone0
          IN IF gone
             THEN LET X1 == IF bb.has THEN [X EXCEPT !.b[i].tomb = TRUE] ELSE X
                      late == B0(dd.sg) = 1 /\ Rx.late_after_404 /\ ~bb.has
                  IN [X1 EXCEPT !.d[i] = [st |-> IF late THEN 1 ELSE 0, more |-> 0, chk |-> 0, stl |-> 0, sg |-> 0]]
             ELSE [X EXCEPT !.d[i] = [dd EXCEPT !.st = 1, !.more = 0]]
     ELSE IF Kind[i] = "runs" THEN ApplyRuns(RRuns(Rx), X, i, snap, dd)
     ELSE ApplyObj(Rx, X, i, snap, gen, dd, bb)

\* apply as patched by the bait under test (baits.py)
ApplyB(X, i) ==
  LET snap == X.rd[i].snap
      bb == X.b[i]
  IN CASE Bait = "b03" ->   \* E4 stale guard removed: an older answer disguised with a newer date
            IF snap.code # "404" /\ bb.has /\ bb.u # NONE /\ snap.upd # NONE /\ snap.upd < bb.u
            THEN Apply(R, [X EXCEPT !.rd[i].snap = [NoSnap EXCEPT !.ver = snap.ver, !.upd = bb.u + 1,
                                                                  !.vals = snap.vals, !.shape = 3]], i)
            ELSE Apply(R, X, i)
       [] Bait = "b07" ->
            LET held == snap.code # "404" /\ bb.has /\ bb.u # NONE /\ snap.upd = bb.u /\ snap.vals # bb.v
                Y == Apply([R EXCEPT !.equal_date_confirm = FALSE, !.equal_date_settle = FALSE], X, i)
            IN IF held /\ Y.d[i].st = 0 THEN MakeDue(R, Y, i, FALSE, FALSE) ELSE Y
       [] Bait = "b19" -> [Apply(R, X, i) EXCEPT !.rc = X.rc]
       [] Bait = "b20" ->
            IF Kind[i] = "mr" /\ snap.code \notin {"404", "410", "301"} /\ bb.has /\ bb.u # NONE
               /\ snap.upd # NONE /\ snap.upd > bb.u
            THEN Apply(WithoutPart(R, "appr_settle"), X, i)
            ELSE Apply(R, X, i)
       [] Bait = "b15" ->   \* a run missing from the answer is dropped from the baseline
            LET Y == Apply(R, X, i)
            IN IF Kind[i] = "runs" /\ snap.code = "ok" /\ bb.has /\ Y.b[i].has
               THEN [Y EXCEPT !.b[i].v = [k \in DOMAIN @ |->
                       IF snap.vals[k] = "none" /\ bb.v[k] \in LIVE THEN "none" ELSE @[k]]]
               ELSE Y
       [] OTHER -> Apply(RApply, X, i)

\* ------------------------------------------------------------ polls (E5)
Lists(li) ==   \* which objects a list's rows name
  {i \in Obj : (li = 0 /\ Kind[i] \in {"issue", "issuel"}) \/ (li = 1 /\ Kind[i] = "mr")
               \/ (li = 2 /\ System = "gitlab" /\ Kind[i] \in {"issue", "issuel", "mr"})
               \/ (li = 2 /\ System = "github" /\ Kind[i] = "comment")}
RowSet(X, li) == {i \in Lists(li) : Exists(X.fo, i) /\ Cur(X, i).u >= X.mark[li]}
Gt(X, a, b) == X.fo[a].c > X.fo[b].c \/ (X.fo[a].c = X.fo[b].c /\ a > b)
RowsNow(X, li) ==   \* created desc, then index desc (Python: sort reverse of (created, i))
  LET RS == RowSet(X, li)
  IN [p \in 1 .. Cardinality(RS) |-> CHOOSE i \in RS : Cardinality({j \in RS : Gt(X, j, i)}) = p - 1]

RECURSIVE KidRows(_, _, _, _)
KidRows(X, i, j, rows) ==
  IF j >= N THEN rows
  ELSE KidRows(X, i, j + 1, IF Kind[j] = "comment" /\ Parent[j] = i /\ Exists(X.fo, j)
                            THEN Append(rows, <<j, Cur(X, j).u>>) ELSE rows)

\* r16 B1: key paging (R.key_paging). Each call is defined by its filter, so a row deleted or leaving
\* the filter set while the poll pages moves no other row. By list (E5's table):
\*   "created": GitLab issues, merge requests and the parents of the comments poll, Redmine issues:
\*     created descending, each next call asks for rows created at or before the last row read
\*     (GitLab created_before, Redmine id below the last), repeats dropped by id;
\*   "updated": GitHub issues and comments: updated ascending, each next call moves since to the
\*     last row's updated_at (inclusive), repeats dropped by id, so a block of rows sharing one
\*     second is read until no new id comes (the union rule);
\*   "offset": GitHub pull requests, where no row leaves state=all (check C2 of #436).
KeyKind(li) ==
  IF System = "github" THEN (IF li = 1 THEN "offset" ELSE "updated") ELSE "created"
KeyNext(X, li, pl) ==
  LET RS == RowSet(X, li)
      C == IF KeyKind(li) = "created"
           THEN {i \in RS : pl.last = NONE \/ X.fo[i].c < pl.lk \/ (X.fo[i].c = pl.lk /\ i \notin pl.seen)}
           ELSE {i \in RS : pl.last = NONE \/ Cur(X, i).u > pl.lk \/ (Cur(X, i).u = pl.lk /\ i \notin pl.seen)}
  IN IF C = {} THEN NONE
     ELSE IF KeyKind(li) = "created" THEN CHOOSE i \in C : \A j \in C : j = i \/ Gt(X, i, j)
     ELSE CHOOSE i \in C : \A j \in C : j = i \/ Cur(X, i).u < Cur(X, j).u \/ (Cur(X, i).u = Cur(X, j).u /\ i < j)

PageRows(Rx, X, li, i, rows) ==
  LET bb == X.b[i]
  IN IF li = 2 /\ System = "gitlab"
     THEN IF Rx.parent_no_skip \/ ~bb.has \/ bb.u = NONE \/ Cur(X, i).u > bb.u
          THEN KidRows(X, i, 0, rows) ELSE rows
     ELSE Append(rows, <<i, Cur(X, i).u>>)

ReadPage(Rx, X, li, pl) ==
  LET now == RowsNow(X, li)
      key == Rx.key_paging /\ KeyKind(li) # "offset"
      ki == KeyNext(X, li, pl)
      r == IF ~Rx.no_page_cap /\ pl.p >= PageCap /\ ~(IF key THEN ki = NONE ELSE pl.p >= Len(now))
           THEN [pl EXCEPT !.state = 2]
           ELSE IF key
           THEN IF ki = NONE THEN [pl EXCEPT !.state = 1]
                ELSE [pl EXCEPT !.p = @ + 1, !.rows = PageRows(Rx, X, li, ki, pl.rows), !.seen = @ \cup {ki},
                                !.last = ki, !.lk = IF KeyKind(li) = "created" THEN X.fo[ki].c ELSE Cur(X, ki).u]
           ELSE IF pl.p >= Len(now) THEN [pl EXCEPT !.state = 1]
           ELSE LET i == now[pl.p + 1]
                IN [pl EXCEPT !.p = @ + 1, !.rows = PageRows(Rx, X, li, i, pl.rows), !.seen = @ \cup {i}]
  IN IF Bait = "b04" /\ r.p >= 1 /\ r.state = 0 THEN [r EXCEPT !.state = 1] ELSE r

NoPoll == [has |-> FALSE]
PollStart(X, li) ==
  LET Rx == RPollStart
      p0 == [has |-> TRUE, t0 |-> X.t, p |-> 0, rows |-> <<>>, seen |-> {}, total |-> Cardinality(RowSet(X, li)),
             state |-> 0, dp |-> FALSE, last |-> NONE, lk |-> NONE]
      p1 == ReadPage(Rx, X, li, p0)
      p2 == IF DateAfterPage /\ ~Rx.mark_from_send
            THEN IF X.sc < Len(Script) THEN [p1 EXCEPT !.dp = TRUE] ELSE [p1 EXCEPT !.t0 = @ + 1]
            ELSE p1
      X1 == [X EXCEPT !.poll[li] = p2]
  IN IF X1.pend[li] = 1 THEN [X1 EXCEPT !.pend[li] = 2] ELSE X1

RECURSIVE DueRows(_, _, _, _, _)
DueRows(Rx, X, rows, k, start) ==
  IF k > Len(rows) THEN X
  ELSE LET j == rows[k][1]
           u == rows[k][2]
           bb == X.b[j]
           due == ~bb.has \/ bb.tomb \/ (bb.u # NONE /\ u > bb.u)
                  \/ (Rx.equal_date_due /\ bb.u # NONE /\ u = bb.u /\ (Rx.equal_date_any \/ u >= start))
       IN DueRows(Rx, IF due THEN MakeDue(Rx, X, j, FALSE, TRUE) ELSE X, rows, k + 1, start)

RECURSIVE DueKinds(_, _, _, _)
DueKinds(Rx, X, P(_, _), j) ==
  IF j >= N THEN X ELSE DueKinds(Rx, IF P(X, j) THEN MakeDue(Rx, X, j, FALSE, FALSE) ELSE X, P, j + 1)

\* E7: one read per target branch; r15: an open merge request names its target, so the read lifts a gone mark
RECURSIVE DueLift(_, _, _)
DueLift(Rx, X, j) ==
  IF j >= N THEN X
  ELSE DueLift(Rx, IF Kind[j] = "branch"
                   THEN MakeDue(Rx, X, j, FALSE,
                                Rx.target_lift /\ \E k \in Obj : Kind[k] = "mr" /\ Target[k] = j /\ Exists(X.fo, k))
                   ELSE X, j + 1)

PollEnd(X0, li) ==
  LET Rx == RPollEnd
      X == CASE Bait = "b02" -> [X0 EXCEPT !.poll[li].t0 = X0.t]
             [] Bait = "b12" -> [X0 EXCEPT !.mark[li] = X0.poll[li].t0]
             [] OTHER -> X0
      pl == X.poll[li]
      X1 == [X EXCEPT !.poll[li] = NoPoll]
      complete0 == pl.state = 1 \/ (pl.state = 2 /\ Rx.cap_complete)
      complete == complete0 /\ ~(System \in {"gitlab", "redmine"} /\ Cardinality(pl.seen) < pl.total /\ pl.state = 1)
      X1r == DueRows(Rx, X1, pl.rows, 1, X1.mark[li])
      \* r15 N3: E9's daily reconciliation, over-approximated: every complete poll also makes due each object
      \* of its list whose updated_date is at or after its baseline's, whatever the mark
      inRecon(Z, j) == Exists(Z.fo, j) /\ ((li = 0 /\ Kind[j] \in {"issue", "issuel"}) \/ (li = 1 /\ Kind[j] = "mr")
                                         \/ (li = 2 /\ Kind[j] = "comment"))
                       /\ Z.b[j].has /\ Z.b[j].u # NONE /\ Cur(Z, j).u # NONE /\ Cur(Z, j).u >= Z.b[j].u
      X1s == IF Recon THEN DueKinds(Rx, X1r, inRecon, 0) ELSE X1r
      X2 == [X1s EXCEPT !.mark[li] = pl.t0]
      X3 == IF li = 1
            THEN LET Y == DueLift(Rx, X2, 0)
                 IN IF Rx.safety_net /\ Rx.net_reads_open_mrs
                    THEN DueKinds(Rx, Y, LAMBDA Z, j : Kind[j] = "mr" /\ Exists(Z.fo, j), 0) ELSE Y
            ELSE X2
  IN IF ~complete THEN X1
     ELSE IF X3.pend[li] = 2 THEN [X3 EXCEPT !.pend[li] = 0] ELSE X3

CiPoll(X) == DueKinds(R, X, LAMBDA Z, j : Kind[j] \in {"checks", "runs"} /\ Exists(Z.fo, j)
                                         /\ (HeadOf[j] = "mr" \/ R.ci_all_heads), 0)

\* ------------------------------------------------------------ initial state and seed (E6)
NoB == [has |-> FALSE]
NoK == [has |-> FALSE]
SeedFo == [i \in Obj |-> IF HistEmpty[i] THEN [c |-> NONE, h |-> <<>>, comp |-> FALSE]
                          ELSE [c |-> Created0[i], h |-> Hist0[i], comp |-> FALSE]]
X00 == [t |-> InitT, fo |-> SeedFo, sc |-> 0,
        b |-> [i \in Obj |-> NoB], K |-> [i \in Obj |-> NoK],
        d |-> [i \in Obj |-> [st |-> 0, more |-> 0, chk |-> 0, stl |-> 0, sg |-> 0]],
        rd |-> [i \in Obj |-> NoRd], net |-> [i \in Obj |-> 0],
        bud |-> [lost |-> 0, dup |-> 0, stl |-> 0, rs |-> 0], mode |-> Modes0,
        flipped |-> [k \in DOMAIN Flips |-> 0], mark |-> [li \in LI |-> InitT],
        poll |-> [li \in LI |-> NoPoll], pend |-> [li \in LI |-> 0], log |-> <<>>,
        cache |-> [g |-> 0, row |-> [has |-> FALSE]], cr |-> [has |-> FALSE], wv |-> -1, bad |-> "",
        rc |-> [i \in Obj |-> [has |-> FALSE]], pe |-> <<>>, un |-> {}]
SeedB(i) ==
  LET h == SeedFo[i].h
      ver == Len(h) - 1
      e == h[ver + 1]
      vals == e.v
      kind == Kind[i]
      listv == IF kind = "mr"
               THEN [[vals EXCEPT ![2] = NR] EXCEPT ![3] = IF System = "github" THEN NR
                                                          ELSE IF StaleListMerg /\ ver >= 1 THEN h[ver].v[3]
                                                          ELSE @]
               ELSE vals
  IN CASE kind \in {"issue", "issuel", "mr"} ->
            [has |-> TRUE, u |-> e.u, v |-> IF R.seed_fill THEN vals ELSE listv, tomb |-> FALSE]
       [] kind = "branch" -> [has |-> TRUE, u |-> NONE, v |-> vals, tomb |-> FALSE]
       [] kind \in {"checks", "runs"} /\ R.ci_seed /\ ~(Bait = "b08" /\ kind = "checks" /\ HeadOf[i] = "main") ->
            [has |-> TRUE, u |-> NONE, v |-> vals, tomb |-> FALSE]
       [] OTHER -> NoB
\* r15 B3 (scenario field seed_change): the last pre-seed version is a change made while the seed runs
SeedChanged(i) == SeedChange /\ Exists(SeedFo, i) /\ Kind[i] \in {"issue", "issuel", "mr"} /\ Len(SeedFo[i].h) >= 2
SeedK(i) ==
  LET ver0 == Len(SeedFo[i].h) - 1
      old == SeedChanged(i) /\ ~RInit.seed_signal   \* consumers hold the version before the change
      ver == IF old THEN ver0 - 1 ELSE ver0
      vals == SeedFo[i].h[ver + 1].v
  IN [has |-> TRUE, tup |-> FALSE, kv |-> [k \in DOMAIN vals |-> ver],
      vals |-> [k \in DOMAIN vals |-> IF vals[k] = NR THEN UNK ELSE vals[k]]]
\* with seed_signal the fill read emits field.changed for every compared field, with no value
RECURSIVE SeedLog(_)
SeedLog(j) ==
  IF j >= N THEN <<>>
  ELSE LET vals == SeedFo[j].h[Len(SeedFo[j].h)].v
           ks == {k \in DOMAIN vals : vals[k] # NR}
           evs == IF SeedChanged(j) /\ RInit.seed_signal
                  THEN [p \in 1 .. Cardinality(ks) |->
                          LET k == CHOOSE k \in ks : Cardinality({m \in ks : m < k}) = p - 1
                          IN [i |-> j, name |-> "field.changed", f |-> Fields(Kind[j])[k], x |-> <<vals[k]>>, v |-> 1]]
                  ELSE <<>>
       IN evs \o SeedLog(j + 1)
Init0 ==
  [X00 EXCEPT
     !.b = [i \in Obj |-> IF Exists(SeedFo, i) THEN SeedB(i) ELSE NoB],
     !.rc = [i \in Obj |-> IF Exists(SeedFo, i) /\ Kind[i] \in {"issue", "issuel", "mr"}
                           THEN [has |-> TRUE, n |-> Rec(R, X00, i, Len(SeedFo[i].h) - 1), fl |-> Len(SeedFo[i].h) - 1]
                           ELSE [has |-> FALSE]],
     !.K = [i \in Obj |-> IF Exists(SeedFo, i) THEN SeedK(i) ELSE NoK],
     !.log = SeedLog(0)]

Init == S = Init0

\* ------------------------------------------------------------ transitions
CheckSafety(X) ==
  IF CacheOn /\ X.cache.row.has /\ X.cache.row.ver < X.wv
  THEN Bad(X, "CACHE: a read older than a write's drop was stored in the cache") ELSE X
Go(X) == S' = CheckSafety([X EXCEPT !.pe = <<>>, !.un = {}])
FuseTurnsOn == R.fuse_forge_evidence \/ (R.fuse_new_body /\ ~ReplayStream)

ForgeStep == S.sc < Len(Script) /\ Go([ForgeOp(S, Script[S.sc + 1]) EXCEPT !.sc = @ + 1])

Deliver(i) == S.net[i] > 0 /\ Go(MakeDue(R, [S EXCEPT !.net[i] = @ - 1], i, TRUE, FALSE))
LoseWh(i) == S.net[i] > 0 /\ S.bud.lost < Lost
             /\ Go([S EXCEPT !.net[i] = @ - 1, !.bud.lost = @ + 1])
DupWh(i) == S.net[i] > 0 /\ S.bud.dup < Dup /\ Go([MakeDue(R, S, i, TRUE, FALSE) EXCEPT !.bud.dup = @ + 1])
FinishComp(i) == S.fo[i].comp /\ Go([S EXCEPT !.fo[i].comp = FALSE])
ApplyA(i) == S.d[i].st = 2 /\ S.rd[i].has /\ Go(ApplyB(S, i))

\* send helpers
SetRd(X, i, snap) == [X EXCEPT !.rd[i] = [has |-> TRUE, snap |-> snap, gen |-> X.cache.g], !.d[i].st = 2]
SendWith(X, i, back) ==
  LET X1 == IF X.fo[i].comp /\ X.d[i].chk >= 1 THEN [X EXCEPT !.fo[i].comp = FALSE] ELSE X
      an == Answer(X1, i, back, FALSE)
      an2 == IF Mix \in {"late", "late1"} /\ an.code = "ok"
             THEN [an EXCEPT !.fv = [k \in DOMAIN an.vals |-> an.ver], !.sendv = CurVer(X1, i), !.shape = 8]
             ELSE an
  IN SetRd(X1, i, an2)
Lag(X) == [X EXCEPT !.bud.stl = @ + 1]

SendFresh(i) == S.d[i].st = 1 /\ Go(SendWith(S, i, 0))

Floor(i) == IF S.d[i].stl = 2 /\ ~LongLag /\ S.rc[i].has THEN S.rc[i].fl ELSE 0
SettledOk(i, k) == IF S.d[i].stl # 2 \/ LongLag \/ ~S.rc[i].has THEN TRUE ELSE Len(S.fo[i].h) - k >= S.rc[i].fl
OkEx(i) == Exists(S.fo, i) /\ S.bud.stl < Stale
HV(i, v) == v >= 0 /\ S.fo[i].h[v + 1].v # <<>>

SendLagging(i) ==   \* a lagging replica answers one change behind
  /\ S.d[i].st = 1 /\ S.bud.stl < Stale /\ Kind[i] \in StaleKinds /\ Exists(S.fo, i)
  /\ Len(S.fo[i].h) >= 2 /\ S.fo[i].h[Len(S.fo[i].h) - 1].v # <<>> /\ SettledOk(i, 2)
  /\ Go(Lag(SendWith(S, i, 1)))

SendMixAppr(i) ==   \* r11: the approvals call two changes behind the first call
  /\ S.d[i].st = 1 /\ MixAppr /\ S.bud.stl < Stale /\ Kind[i] = "mr" /\ Exists(S.fo, i)
  /\ Len(S.fo[i].h) >= 3 /\ SettledOk(i, 3)
  /\ Go(Lag(SetRd(S, i, Answer(S, i, 0, TRUE))))

\* r12-r14: per-call replica lag of a multi-call read; spec = <<ob, rb, ab, runbacks>>
Specs(i) ==
  LET MB == 0 .. MixBack
      kind == Kind[i]
  IN IF ~OkEx(i) THEN {}
     ELSE IF Mix = "both" /\ HasSecond(kind)
     THEN {<<bo, 0, ba, <<>>>> : bo \in MB, ba \in MB} \ {<<b, 0, b, <<>>>> : b \in MB}
     ELSE IF Mix = "late" /\ HasSecond(kind) THEN {<<k, 0, k, <<>>>> : k \in 1 .. MixBack}
     ELSE IF Mix = "obj" /\ kind \in {"issue", "issuel", "mr"} THEN {<<k, 0, 0, <<>>>> : k \in 1 .. MixBack}
     ELSE IF Mix = "rec" /\ kind \in {"issue", "issuel", "mr"} /\ ~(RecRule(R) /\ System = "github")
     THEN {<<0, k, 0, <<>>>> : k \in 1 .. MixBack}
     ELSE IF Mix = "runs" /\ kind = "runs" THEN {<<0, 0, 0, <<a, c>>>> : a \in MB, c \in MB} \ {<<0, 0, 0, <<0, 0>>>>}
     ELSE {}
SpecOk(i, sp) ==
  LET cur == CurVer(S, i)
      vs == {cur - sp[1], cur - sp[2], cur - sp[3]} \cup {cur - sp[4][k] : k \in DOMAIN sp[4]}
  IN /\ \A v \in vs : v >= Max(Floor(i), 0) /\ HV(i, v)
     /\ ~(Mix = "rec" /\ Rec(R, S, i, cur - sp[2]) = Rec(R, S, i, cur))
SendMix(i) ==
  /\ S.d[i].st = 1
  /\ \E sp \in Specs(i) :
       /\ SpecOk(i, sp)
       /\ LET am == AnswerMix(S, i, sp[1], sp[2], sp[3], sp[4])
              am2 == IF Mix = "late" THEN [am EXCEPT !.sendv = CurVer(S, i), !.shape = 8] ELSE am
          IN Go(Lag(SetRd(S, i, am2)))

SendNoJobs(i) ==   \* r14: the jobs call from a replica with no job of the pipeline yet
  /\ S.d[i].st = 1 /\ Mix = "nojobs" /\ OkEx(i) /\ Kind[i] = "checks"
  /\ LET cur == CurVer(S, i)
         stv == Strip(S.fo[i].h[cur + 1].v[1])
     IN /\ \E bj \in 1 .. MixBack : LET vj == cur - bj IN vj >= Max(Floor(i), 0) /\ HV(i, vj)
                                                          /\ S.fo[i].h[vj + 1].v[1] = "none"
        /\ stv \notin {"none", "running"}
        /\ Go(Lag(SetRd(S, i, [NoSnap EXCEPT !.ver = cur, !.upd = S.fo[i].h[cur + 1].u, !.vals = <<stv>>,
                                              !.shape = 6])))

SendSplit(i) ==   \* r13 B1: the two jobs pages from two replicas: status from one, attempt from the other
  /\ S.d[i].st = 1 /\ SplitAtt /\ OkEx(i) /\ Kind[i] = "checks"
  /\ \E bs \in 0 .. MixBack, ba \in 0 .. MixBack :
       LET cur == CurVer(S, i) IN
       /\ bs # ba
       /\ Min(cur - bs, cur - ba) >= Max(Floor(i), 0) /\ HV(i, cur - bs) /\ HV(i, cur - ba)
       /\ LET sts == S.fo[i].h[cur - bs + 1].v[1]
              sta == S.fo[i].h[cur - ba + 1].v[1]
              stv == Strip(sts)
              v == IF stv = "none" THEN stv ELSE IF Att(sta) = 2 THEN Add2(stv) ELSE stv
              vv == cur - Min(bs, ba)
          IN Go(Lag(SetRd(S, i, [NoSnap EXCEPT !.ver = vv, !.upd = S.fo[i].h[vv + 1].u, !.vals = <<v>>,
                                               !.split = stv # Strip(sta), !.shape = 6])))

SendLag404(i) ==   \* r6, r12: a lagging replica that does not have the object yet answers 404
  /\ S.d[i].st = 1 /\ S.bud.stl < Lag404 /\ Exists(S.fo, i)
  /\ \/ (Len(S.fo[i].h) = 1 /\ ~S.b[i].has)
     \/ (Lag404Base /\ (HistEmpty[i] \/ Kind[i] = "branch") /\ Len(S.fo[i].h) <= 2 /\ S.b[i].has
         /\ ~S.b[i].tomb /\ (S.d[i].stl # 2 \/ LongLag))
  /\ Go(Lag(SetRd(S, i, Code("404"))))

LateSecond(i) ==   \* r14: the running read's second call answers after the forge moved
  /\ S.d[i].st = 2 /\ S.rd[i].has /\ Mix = "late" /\ HasSecond(Kind[i])
  /\ S.rd[i].snap.shape = 8 /\ ~S.rd[i].snap.late /\ Exists(S.fo, i)
  /\ LET sn == S.rd[i].snap
         ka == SecondIdx(Kind[i])
         c == CurVer(S, i)
     IN /\ c > sn.fv[ka] /\ S.fo[i].h[c + 1].v[ka] # sn.vals[ka]
        /\ Go([S EXCEPT !.rd[i].snap = [sn EXCEPT !.vals[ka] = S.fo[i].h[c + 1].v[ka], !.fv[ka] = c, !.late = TRUE]])
LateSingle(i) ==   \* r14: a one-call read answered after the forge moved
  /\ S.d[i].st = 2 /\ S.rd[i].has /\ Mix = "late1" /\ Kind[i] \in {"issue", "comment", "mr"}
  /\ S.rd[i].snap.shape = 8 /\ ~S.rd[i].snap.late /\ Exists(S.fo, i)
  /\ CurVer(S, i) > S.rd[i].snap.ver
  /\ LET a == Answer(S, i, 0, FALSE)
     IN Go([S EXCEPT !.rd[i].snap = [a EXCEPT !.fv = [k \in DOMAIN a.vals |-> a.ver], !.sendv = S.rd[i].snap.sendv,
                                              !.late = TRUE, !.shape = 8]])

ListActive(li) == \E i \in Obj : ListOf(Kind[i]) = li
PollStep(li) ==
  /\ li # 3 /\ ListActive(li)
  /\ LET pl == S.poll[li] IN
     IF pl.has /\ pl.dp THEN Go([S EXCEPT !.poll[li].t0 = S.t + 1, !.poll[li].dp = FALSE])
     ELSE IF ~pl.has THEN Polled(S, li) /\ Go(PollStart(S, li))
     ELSE IF pl.state = 0 THEN Go([S EXCEPT !.poll[li] = ReadPage(R, S, li, pl)])
     ELSE Go(PollEnd(S, li))
CiPollA == Polled(S, 3) /\ Go(CiPoll(S))

Flip(k) ==
  /\ S.flipped[k] = 0
  /\ LET li == Flips[k][1]
         m == Flips[k][2]
         X1 == [S EXCEPT !.flipped[k] = 1, !.mode[li] = m]
     IN Go(IF S.mode[li] = "p" /\ m = "w" /\ R.fuse_off_catchup THEN [X1 EXCEPT !.pend[li] = 1] ELSE X1)
FuseOn(li) == FuseTurnsOn /\ li \in StreamStops /\ S.mode[li] = "w" /\ Go([S EXCEPT !.mode[li] = "p"])

Restart ==
  /\ S.bud.rs < Restarts
  /\ Go([S EXCEPT !.bud.rs = @ + 1,
                  !.rd = [i \in Obj |-> NoRd],
                  !.d = [i \in Obj |-> IF @[i].st = 2 /\ R.restart_requeue
                                       THEN [S.d[i] EXCEPT !.st = 1, !.more = 0, !.sg = Max(B0(S.d[i].sg), B1(S.d[i].sg))]
                                       ELSE @[i]],
                  !.poll = [li \in LI |-> NoPoll],
                  !.pend = [li \in LI |-> IF @[li] # 0 THEN 1 ELSE 0],
                  !.cr = [has |-> FALSE]])

CallerSend == CacheOn /\ Exists(S.fo, 0) /\ ~S.cr.has
  /\ Go([S EXCEPT !.cr = [has |-> TRUE, g |-> S.cache.g, ver |-> CurVer(S, 0), u |-> Cur(S, 0).u]])
CallerAnswer == CacheOn /\ Exists(S.fo, 0) /\ S.cr.has
  /\ LET ok == (S.cr.g = S.cache.g \/ Bait = "b05") /\ (~S.cache.row.has \/ S.cr.u >= S.cache.row.u)
     IN Go([S EXCEPT !.cache.row = IF ok THEN [has |-> TRUE, ver |-> S.cr.ver, u |-> S.cr.u] ELSE @,
                     !.cr = [has |-> FALSE]])

Next ==
  \/ ForgeStep
  \/ \E i \in Obj : \/ Deliver(i) \/ LoseWh(i) \/ DupWh(i) \/ FinishComp(i) \/ ApplyA(i)
                    \/ LateSecond(i) \/ LateSingle(i)
                    \/ SendFresh(i) \/ SendLagging(i) \/ SendMixAppr(i) \/ SendMix(i) \/ SendNoJobs(i)
                    \/ SendSplit(i) \/ SendLag404(i)
  \/ \E li \in LI : PollStep(li) \/ FuseOn(li)
  \/ CiPollA
  \/ \E k \in DOMAIN Flips : Flip(k)
  \/ Restart \/ CallerSend \/ CallerAnswer

\* fairness for the fault-free path only (the fair drain of the Python model): faults are bounded by budgets
Fairness ==
  /\ WF_S(ForgeStep) /\ WF_S(CiPollA)
  /\ \A i \in Obj : WF_S(Deliver(i)) /\ WF_S(FinishComp(i)) /\ WF_S(SendFresh(i)) /\ WF_S(ApplyA(i))
  /\ \A li \in LI : WF_S(PollStep(li)) /\ WF_S(FuseOn(li))

Spec == Init /\ [][Next]_S
FairSpec == Spec /\ Fairness

\* ------------------------------------------------------------ properties
NoBad == S.bad = ""

\* the consumer of Python's consumer_check: it may see any position again after a crash before its
\* cursor commit. Dedupe by position acts on every position once; dedupe by per-object version drops
\* an event whose version is not above an earlier event's of the same object (crash replays are
\* always dropped by either guard, so only the order of versions matters)
ConsumerOK ==
  R.dedupe_position \/
  \A p, q \in DOMAIN S.log : p < q /\ S.log[p].i = S.log[q].i => S.log[p].v < S.log[q].v

Match ==   \* at quiescence consumers hold every field the forge holds (Python drain's completeness)
  \A i \in Obj : Exists(S.fo, i) =>
    LET vals == Cur(S, i).v IN
    IF ~S.K[i].has THEN Kind[i] = "checks" /\ vals[1] = "none"
    ELSE \A k \in DOMAIN vals :
           \/ vals[k] = "gone"
           \/ (Kind[i] = "runs" /\ vals[k] \in LIVE /\ S.K[i].vals[k] \in LIVE
               /\ Rank(vals[k]) < Rank(S.K[i].vals[k]))
           \/ S.K[i].vals[k] = vals[k]
\* a due-making event from outside the object's own read (a signal, a poll row, E7): idle -> due,
\* or one more read asked while running. A read's own apply never does either.
Redue(i) == (S.d[i].st = 0 /\ S'.d[i].st = 1) \/ (S.d[i].more = 0 /\ S'.d[i].more = 1)
\* the Python drain runs reads to empty, then polls: an object is STUCK when its reads never reach
\* idle on their own. Here: it is idle infinitely often, unless outside events keep making it due
\* (the safety-net poll re-reading an equal-date row every interval is such a loop, and not stuck)
NotStuck == \A i \in Obj : []<>(S.d[i].st = 0) \/ []<><<Redue(i)>>_S
Live == <>[]Match /\ NotStuck
=============================================================================
