---- MODULE MC_pre_fixed_r16_R16B_gitlab_delete_balanced ----
EXTENDS EventPath
N_v == 4
Kind_v == [i \in 0..3 |-> <<"issue", "issue", "issue", "issue">>[i + 1]]
Name_v == [i \in 0..3 |-> <<"#1", "#2", "#3", "#4">>[i + 1]]
Parent_v == [i \in 0..3 |-> <<(-1), (-1), (-1), (-1)>>[i + 1]]
Target_v == [i \in 0..3 |-> <<(-1), (-1), (-1), (-1)>>[i + 1]]
HeadOf_v == [i \in 0..3 |-> <<"", "", "", "">>[i + 1]]
HistEmpty_v == [i \in 0..3 |-> <<FALSE, FALSE, FALSE, FALSE>>[i + 1]]
Created0_v == [i \in 0..3 |-> <<3, 2, 1, 0>>[i + 1]]
Hist0_v == [i \in 0..3 |-> <<<<[u |-> 4, v |-> <<"a", "open">>]>>, <<[u |-> 4, v |-> <<"a", "open">>]>>, <<[u |-> 4, v |-> <<"a", "open">>]>>, <<[u |-> 2, v |-> <<"a", "open">>]>>>>[i + 1]]
InitT_v == 4
S0_v == 4
SeedChange_v == FALSE
Recon_v == FALSE
Script_v == <<[k |-> "set", i |-> 1, ch |-> <<<<1, "b">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "tick", i |-> 0, ch |-> <<>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "delete", i |-> 0, ch |-> <<>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>], [k |-> "set", i |-> 3, ch |-> <<<<2, "closed">>>>, same |-> FALSE, write |-> FALSE, head |-> "", mrs |-> <<>>, cvals |-> <<>>]>>
Modes0_v == [li \in 0..3 |-> <<"p", "w", "w", "w">>[li + 1]]
System_v == "gitlab"
Lost_v == 0
Dup_v == 0
Stale_v == 0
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
Mix_v == ""
MixBack_v == 1
DateAfterPage_v == FALSE
SplitAtt_v == FALSE
Lag404Base_v == FALSE
R_v == [seed_fill |-> TRUE, nr_emits |-> TRUE, ci_all_heads |-> TRUE, no_page_cap |-> TRUE, cap_complete |-> FALSE, note_seed_silent |-> TRUE, parent_no_skip |-> TRUE, dedupe_position |-> TRUE, gone_on_404 |-> TRUE, restart_requeue |-> TRUE, check_order |-> TRUE, safety_net |-> TRUE, fuse_off_catchup |-> FALSE, late_always |-> FALSE, equal_date_due |-> TRUE, equal_date_confirm |-> FALSE, ci_seed |-> TRUE, parent_cascade |-> TRUE, gone_moved |-> TRUE, run_attempt |-> TRUE, late_after_404 |-> FALSE, equal_date_any |-> FALSE, net_reads_open_mrs |-> TRUE, removed_run |-> TRUE, fuse_new_body |-> FALSE, equal_date_settle |-> TRUE, equal_date_record |-> TRUE, appr_settle |-> FALSE, older_run_skip |-> TRUE, fuse_forge_evidence |-> TRUE, record_same_call |-> FALSE, gone_settled |-> FALSE, pages_agree |-> FALSE, composite |-> TRUE, settle_from_answer |-> TRUE, signal_only |-> TRUE, mark_from_send |-> TRUE, consumer_baseline |-> TRUE, signal_whole |-> TRUE, branch_settle |-> TRUE, run_finish_settle |-> TRUE, target_lift |-> TRUE, seed_signal |-> TRUE, key_paging |-> FALSE]
Bait_v == ""
====
