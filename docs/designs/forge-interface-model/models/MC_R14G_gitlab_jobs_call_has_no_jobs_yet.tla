---- MODULE MC_R14G_gitlab_jobs_call_has_no_jobs_yet ----
EXTENDS EventPath
N_v == 1
Kind_v == [i \in 0..0 |-> <<"checks">>[i + 1]]
Name_v == [i \in 0..0 |-> <<"!42@h1">>[i + 1]]
Parent_v == [i \in 0..0 |-> <<(-1)>>[i + 1]]
Target_v == [i \in 0..0 |-> <<(-1)>>[i + 1]]
HeadOf_v == [i \in 0..0 |-> <<"mr">>[i + 1]]
HistEmpty_v == [i \in 0..0 |-> <<FALSE>>[i + 1]]
Created0_v == [i \in 0..0 |-> <<2>>[i + 1]]
Hist0_v == [i \in 0..0 |-> <<<<[u |-> -1, v |-> <<"none">>]>>>>[i + 1]]
InitT_v == 4
S0_v == 4
SeedChange_v == FALSE
Recon_v == FALSE
Script_v == <<[k |-> "set", i |-> 0, ch |-> <<<<1, "running">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "set", i |-> 0, ch |-> <<<<1, "failed">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "set", i |-> 0, ch |-> <<<<1, "running2">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "set", i |-> 0, ch |-> <<<<1, "passed2">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>]>>
Modes0_v == [li \in 0..3 |-> <<"w", "w", "w", "w">>[li + 1]]
System_v == "gitlab"
Lost_v == 0
Dup_v == 0
Stale_v == 1
StaleKinds_v == {}
Restarts_v == 0
Flips_v == <<>>
StaleListMerg_v == FALSE
CacheOn_v == FALSE
PageCap_v == 40
ApprMovesUpd_v == TRUE
Lag404_v == 0
GhGone_v == ""
StreamStops_v == {}
ReplayStream_v == FALSE
MixAppr_v == FALSE
LongLag_v == FALSE
Mix_v == "nojobs"
MixBack_v == 4
DateAfterPage_v == FALSE
SplitAtt_v == FALSE
Lag404Base_v == FALSE
R_v == [seed_fill |-> TRUE, nr_emits |-> TRUE, ci_all_heads |-> TRUE, no_page_cap |-> TRUE, cap_complete |-> FALSE, note_seed_silent |-> TRUE, parent_no_skip |-> TRUE, dedupe_position |-> TRUE, gone_on_404 |-> TRUE, restart_requeue |-> TRUE, check_order |-> TRUE, safety_net |-> TRUE, fuse_off_catchup |-> FALSE, late_always |-> FALSE, equal_date_due |-> TRUE, equal_date_confirm |-> FALSE, ci_seed |-> TRUE, parent_cascade |-> TRUE, gone_moved |-> TRUE, run_attempt |-> TRUE, late_after_404 |-> FALSE, equal_date_any |-> FALSE, net_reads_open_mrs |-> TRUE, removed_run |-> TRUE, fuse_new_body |-> FALSE, equal_date_settle |-> TRUE, equal_date_record |-> TRUE, appr_settle |-> FALSE, older_run_skip |-> TRUE, fuse_forge_evidence |-> TRUE, record_same_call |-> FALSE, gone_settled |-> FALSE, pages_agree |-> FALSE, composite |-> TRUE, settle_from_answer |-> TRUE, signal_only |-> TRUE, mark_from_send |-> TRUE, consumer_baseline |-> TRUE, signal_whole |-> TRUE, branch_settle |-> TRUE, run_finish_settle |-> TRUE, target_lift |-> TRUE, seed_signal |-> TRUE, key_paging |-> TRUE]
Bait_v == ""
====
