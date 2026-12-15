---- MODULE TieBlock ----
\* E5's GitHub rule for the rows of one updated_at second (issues and comments), checked on its
\* own: EventPath.tla's KeyNext picks the rows of a tie that are not yet read, so it does not page a
\* tie by offset. This module does. From the final review of the design (F1).
\*
\* The rows of the second are in the forge's fixed order 1..K, one row per page (the block is
\* longer than a page). Any subset of them was already read by the key calls before the tie rule
\* started. The forge may remove up to D rows from the second at any time: an issue deleted or
\* transferred, or a row whose updated_at moves to a later second (it is then read by the next
\* key call, at or after the mark). A row cannot join a second that has passed.
\*
\* Rule "equal" (the design): read the second again by offset until two passes in a row return
\* the same ids. Rule "nonew" (before the fix): stop after a pass that returns no id not already
\* read; it skips a row when a deletion shifts the pages.
EXTENDS Naturals, Sequences, FiniteSets
CONSTANTS K, D, Rule
VARIABLES pres, o, pass, before, last, union, dels, done
vars == <<pres, o, pass, before, last, union, dels, done>>

Rows == 1..K
\* The rows still in the second, in the forge's order; an offset page is one element of it.
List(P) == LET f[n \in 0..K] == IF n = 0 THEN <<>> ELSE IF n \in P THEN Append(f[n-1], n) ELSE f[n-1]
           IN f[K]

Init == /\ pres = Rows /\ o = 0 /\ pass = {} /\ union \in SUBSET Rows /\ before = union
        /\ last = {0} /\ dels = 0 /\ done = FALSE

\* One offset page of the current pass.
Read == /\ ~done /\ o < Len(List(pres))
        /\ LET r == List(pres)[o + 1] IN
           /\ pass' = pass \cup {r} /\ union' = union \cup {r} /\ o' = o + 1
        /\ UNCHANGED <<pres, before, last, dels, done>>

\* The pass ends at a short page; the rule decides whether since may move past the second.
EndPass == /\ ~done /\ o >= Len(List(pres))
           /\ LET stop == IF Rule = "nonew" THEN pass \subseteq before ELSE pass = last
              IN IF stop THEN /\ done' = TRUE /\ UNCHANGED <<pres, o, pass, before, last, union, dels>>
                 ELSE /\ o' = 0 /\ pass' = {} /\ before' = union /\ last' = pass
                      /\ UNCHANGED <<pres, union, dels, done>>

Delete == /\ ~done /\ dels < D
          /\ \E r \in pres : pres' = pres \ {r}
          /\ dels' = dels + 1
          /\ UNCHANGED <<o, pass, before, last, union, done>>

Next == Read \/ EndPass \/ Delete \/ (done /\ UNCHANGED vars)
Spec == Init /\ [][Next]_vars
FairSpec == Spec /\ WF_vars(Read) /\ WF_vars(EndPass)

\* When since moves past the second, every row still in it has been read.
AllRead == done => pres \subseteq union
\* The rule ends: since does move past the second.
Ends == <>done
====
