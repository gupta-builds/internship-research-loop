"""Phase 3 orchestration: schema-drift check -> fetch -> filter -> dedup ->
validate -> write (Jarvis checkout) -> push (Jarvis, retry-safe) -> mark seen
ONLY on confirmed push -> run log -> push (this repo) -> GH issue on
schema-drift, push failure, or a systemic (not routine) write-gate rejection.

Invoked by .github/workflows/run.yml as `python run_pipeline.py`.
"""
import json
import os
import subprocess
from functools import cmp_to_key

import requests
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.classify import BUCKET_FOLDERS, classification_callout, classify
from core.debate import compute_bucket_urgency, debate_compare
from core.filter import load_profile, matched_term_in_free_text, matches
from core.git_ops import GitPushError, commit_and_push_with_retry
from core.identity import company_matches_preference, compute_uid
from core.relevance import stage1_reject, stage2_confirm
from core.run_log import (
    append_excluded_log,
    append_run_log,
    append_weekly_rollup,
    append_write_gate_excluded_log,
    format_weekly_rollup,
    load_recent_runs,
    should_run_weekly_rollup,
)
from core.identity import cross_source_key
from core.schema_drift import SchemaDriftError
from core.schema_drift import check_all as check_schema_drift
from ingestion.freehire import fetch_freehire
from ingestion.interndock import fetch_interndock_drop, fetch_interndock_drop_candidates, normalize_interndock
from ingestion.posting_page import (
    extract_content,
    extract_deadline,
    fetch_posting_markdown,
    opt_exclusion,
    phd_only_exclusion,
)
from ingestion.sources import (
    fetch_ai_jobs,
    fetch_applyguy,
    fetch_ashby,
    fetch_greenhouse,
    fetch_josegael,
    fetch_lever,
    fetch_simplify,
    fetch_vanshb03,
    fetch_zshah101,
)
from vault_writer.validate import check_format_compliance, validate
from vault_writer.writer import DOSSIER_SUBPATH, render_dossier, scan_dossiers, write_dossier

SOURCES = (
    ("SimplifyJobs", fetch_simplify),
    ("Jose-Gael-Cruz-Lopez", fetch_josegael),
    ("vanshb03", fetch_vanshb03),
    ("zshah101", fetch_zshah101),
    ("ApplyGuy", fetch_applyguy),
    ("Greenhouse", fetch_greenhouse),
    ("Ashby", fetch_ashby),
    ("Lever", fetch_lever),
    ("Freehire", fetch_freehire),
    ("AIJobs", fetch_ai_jobs),
)

# 2026-07-25 decision: turning on 4 sources at once produced a one-time backlog
# (186 new candidates, 171 write-gate-passing) far above the steady-state <100/
# month Firecrawl budget Phase 6 was sized for. Neither absorbing the whole
# backlog in one run (dumps 100+ dossiers on a promotion queue already at zero)
# nor pre-seeding seen_ids to silently skip it (throws away real, currently-
# open postings — the reason these sources were added) was acceptable. Cap
# instead, and let it drain over several runs. No structured deadline field
# exists across all 6 sources (Greenhouse sometimes has one via metadata, the
# other 5 sources never do) — most-recently-posted first is the prioritization
# that's actually available everywhere, not a compromise on the chosen rule.
#
# Revised 2026-07-29 (Task A): split per bucket instead of one flat number —
# a tunable dict, not magic numbers spread through the function. Still caps
# at roughly 10/run to protect Firecrawl budget and review throughput; a
# bucket with 0 eligible candidates this run never lets another bucket borrow
# its unused slots (each bucket only draws from its own ordered queue).
MAX_NEW_WRITES_PER_RUN = {"AI/ML": 3, "Fullstack": 3, "CyS & Finance": 3, "Other": 1}

# Per-bucket vault capacity, per the original design (Dossiers-to-Create.md,
# Source of Truth.md) — but per the user's explicit 2026-07-29 override, this
# is a NOTIFICATION mechanism, never a write refusal: the false-exclusion-
# worse-than-false-inclusion asymmetry that governs every other gate in this
# codebase applies here too (a hard-refusal cap would silently drop a real,
# currently-open posting for no benefit — the scarce resource is human review
# attention, not vault storage). See run_once()'s bucket_at_capacity handling.
BUCKET_CAPACITY = 50
# Global total across List/Dossiers/ excluding Viewed/. 150/170 are logged in
# the run record only (informational); 190/200 additionally file a GitHub
# issue the first time each is crossed (same "notify once" state as buckets).
GLOBAL_INFO_THRESHOLDS = (150, 170)
GLOBAL_ISSUE_THRESHOLDS = (190, 200)
CAPACITY_STATE_FILENAME = "capacity_notified.json"

# All-or-nothing exact quota (2026-09-07 decision, on direct human
# instruction — this session). Unlike MAX_NEW_WRITES_PER_RUN's per-bucket
# ceiling above ("write up to N, take what's available"), this is an exact
# per-run target: either every bucket fills exactly, or nothing writes this
# run at all (see _select_exact_quota). Real counts checked directly via
# mcp__jarvis__vault_list against gupta-builds/Jarvis on 2026-09-07: 285
# live dossiers (AI/ML 134, Fullstack 42, CyS & Finance 49, Other 60),
# excluding Viewed/ — discovery has been outrunning promotion, and this
# quota is meant to create real, predictable batch-size pacing pressure the
# old ceiling never did (a ceiling only caps a spike; it doesn't guarantee
# a batch actually lands). Deliberately NOT layered inside
# MAX_NEW_WRITES_PER_RUN as an inner bound: the old Other ceiling (1) is
# smaller than this quota's Other target (2), so combining them would make
# Other structurally unfillable forever and, under all-or-nothing, would
# make every run write nothing. MAX_NEW_WRITES_PER_RUN/_prioritize_and_cap
# are kept (not deleted) as a still-real, still-tested, currently-unreached
# selection mechanism — same precedent as debate.py's own bucket_urgency
# stage-2 "not dead code" note.
QUOTA_PER_RUN = {"AI/ML": 2, "Fullstack": 1, "CyS & Finance": 1, "Other": 2}

# Hard-pause threshold (2026-09-07 decision, this session, on direct human
# instruction) — a deliberate, one-time reversal of this codebase's own
# founding "notification, never a write refusal" asymmetry, scoped
# specifically to total dossier volume (see the dated note added to
# Source of Truth.md the same day for the full reasoning). At/over this
# total (excluding Viewed/, computed BEFORE this run does anything), the
# loop disables run.yml itself via `gh workflow disable run` and writes
# nothing this run, regardless of quota-fillability. 300 was chosen
# deliberately close to the real 285-dossier total confirmed live on
# 2026-09-07, so the loop pauses again soon after landing at most a few
# more all-or-nothing batches.
HARD_PAUSE_TOTAL_THRESHOLD = 300


def _prioritize_and_cap(new_listings: list, budget: dict, preferred_companies: dict = None) -> tuple:
    """Scoped per-bucket per the tunable budget dict — each bucket fills only
    from its own ordered queue, so an empty bucket this run can't let another
    bucket's items borrow its slots. Bucket is the same degraded-signal
    classify() (title/category only, no fetched content yet)
    validate_and_write() itself falls back to before a posting's content is
    fetched — pacing doesn't need the refined, content-informed bucket, only
    the final written folder does. Returns (this_run, deferred) — deferred
    items are simply not passed to validate_and_write and therefore never
    marked seen, so dedup_new() naturally re-offers them next run without any
    extra state to manage.

    Ordering within each bucket is now the Task L "debate" comparator
    (preferred-company tier -> bucket fill-need -> recency) instead of a bare
    recency sort — preferred_companies=None degrades to the original
    recency-only order (every candidate ties at stage 1, and stage 2 never
    fires within a single bucket's own list regardless, so recency alone
    decides), which is also exactly what every pre-Task-L caller/test gets
    for free."""
    by_bucket = {}
    for uid, listing in new_listings:
        bucket, _ = classify(listing.title, listing.category, "", listing.company)
        by_bucket.setdefault(bucket, []).append((uid, listing))

    bucket_urgency = compute_bucket_urgency(new_listings, budget)
    cmp_key = cmp_to_key(lambda x, y: debate_compare(x, y, preferred_companies or {}, bucket_urgency))

    preferred_companies = preferred_companies or {}
    this_run, deferred = [], []
    for bucket, items in by_bucket.items():
        ordered = sorted(items, key=cmp_key)
        limit = budget.get(bucket, 0)
        selected, remainder = ordered[:limit], ordered[limit:]
        # Task A (Phase 4, 2026-08-23 decision): a reserved preferred-company
        # slot, additive on top of the bucket's normal budget — never carved
        # from it, so no non-preferred candidate loses ground to make room.
        # Real cause: Citadel's posting classified into 'Other' (a generic
        # "Software Engineer Intern" title hits no bucket-specific regex) —
        # the smallest budget (1/run) — and kept losing recency ties to
        # OTHER preferred companies' fresher arrivals, since preference_tier
        # is a binary gate with no further differentiation (see the Task 7
        # audit's Archive entry). debate_compare already sorts every
        # preferred candidate ahead of every non-preferred one within a
        # bucket, so remainder[0] being preferred means it's the single
        # best-ranked preferred candidate that still lost the normal-budget
        # debate — grant it one extra slot. If multiple preferred candidates
        # are competing for it, debate_compare's existing recency tie-break
        # already picked the winner; this doesn't redesign that.
        if remainder and company_matches_preference(remainder[0][1].company, preferred_companies):
            selected = selected + remainder[:1]
            remainder = remainder[1:]
        this_run.extend(selected)
        deferred.extend(remainder)
    return this_run, deferred


def _select_exact_quota(new_listings: list, quota: dict, preferred_companies: dict = None) -> tuple:
    """All-or-nothing counterpart to _prioritize_and_cap (2026-09-07
    decision) — reuses the same bucket-partition + debate_compare ordering,
    but selects EXACTLY quota[bucket] per bucket rather than "up to". A
    bucket absent from quota is never touched by this selection (its
    candidates land in deferred untouched), same convention
    _prioritize_and_cap's budget.get(bucket, 0) already uses.

    Returns (this_run, deferred, shortfall). shortfall is
    {bucket: missing_count} for any bucket whose real candidate pool this
    run is smaller than its quota target. If shortfall is non-empty,
    this_run is [] — a partial fill (e.g. 4-of-5) is never written, per the
    2026-09-07 all-or-nothing decision. deferred is only the candidates that
    lost a real comparison (ranked below their bucket's cut, or in a bucket
    absent from quota); the ones that WOULD have been selected, including
    every candidate of the short bucket itself, are held back without
    counting toward MAX_DEBATE_LOSSES. They lost to nobody — a thin pool
    would otherwise exclude them permanently after MAX_DEBATE_LOSSES runs
    with nothing ever written (Session 1 Finding 1, 2026-10-03, reproduced
    against the real functions; fix 2026-10-04).

    Deliberately does NOT carry over _prioritize_and_cap's reserved
    preferred-company slot (Task A): that mechanic adds one extra write on
    top of the budget, which would break "exactly N, never a
    differently-distributed N+1" — see test_select_exact_quota_does_not_
    grant_a_reserved_slot_unlike_prioritize_and_cap for the locked-in
    regression."""
    by_bucket = {}
    for uid, listing in new_listings:
        bucket, _ = classify(listing.title, listing.category, "", listing.company)
        by_bucket.setdefault(bucket, []).append((uid, listing))

    bucket_urgency = compute_bucket_urgency(new_listings, quota)
    cmp_key = cmp_to_key(lambda x, y: debate_compare(x, y, preferred_companies or {}, bucket_urgency))

    selected_by_bucket = {}
    shortfall = {}
    for bucket, target in quota.items():
        ordered = sorted(by_bucket.get(bucket, []), key=cmp_key)
        if len(ordered) < target:
            shortfall[bucket] = target - len(ordered)
        selected_by_bucket[bucket] = ordered[:target]

    this_run = [item for bucket in quota for item in selected_by_bucket[bucket]]
    selected_uids = {uid for uid, _listing in this_run}
    deferred = [(uid, listing) for uid, listing in new_listings if uid not in selected_uids]
    return ([] if shortfall else this_run), deferred, shortfall


def count_dossiers_by_bucket(vault_root) -> dict:
    """Real per-bucket file counts in the vault checkout — Viewed/ isn't one
    of BUCKET_FOLDERS' values, so it's excluded automatically, matching the
    Standard's '201 total excluding Viewed/' scope."""
    vault_root = Path(vault_root)
    counts = {}
    for bucket, folder in BUCKET_FOLDERS.items():
        d = vault_root / DOSSIER_SUBPATH / folder
        counts[bucket] = len(list(d.glob("*.md"))) if d.is_dir() else 0
    return counts


def load_capacity_notified(state_dir) -> dict:
    path = Path(state_dir) / CAPACITY_STATE_FILENAME
    if not path.exists():
        return {"buckets": [], "global": []}
    return json.loads(path.read_text())


def save_capacity_notified(state_dir, notified: dict) -> None:
    path = Path(state_dir) / CAPACITY_STATE_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(notified, indent=2, sort_keys=True) + "\n")

RUN_LOG_MD_SUBPATH = Path("10_Areas/Career/Internships/List/Run Log.md")

# Task N (Prompt 5) — a candidate that loses the debate comparator's sort
# (falls outside its bucket's budget, i.e. ends up in _prioritize_and_cap's
# "deferred" list) accumulates a loss count across runs. 5 was the original
# choice, to give a real posting several genuine chances across multiple
# hourly runs before conceding it structurally can't out-rank the field.
#
# Raised 5 -> 48 (Phase 4, 2026-08-23 decision): the 2026-08-21 burst (see
# NEWLY_EXCLUDED_ALERT_THRESHOLD's citation below) converted 287 candidates
# to permanent exclusion in about 5 hours — 5 consecutive hourly losses left
# no real review window once a genuine arrival burst hit. 48 consecutive
# hourly losses (~2 days) keeps the same "several genuine chances" intent
# while leaving actual human review time before anything is permanently
# excluded. Still a tunable to retune from real data, same as every other
# tunable in this codebase.
MAX_DEBATE_LOSSES = 48
DEBATE_LOSSES_FILENAME = "debate_losses.json"
EXCLUDED_UIDS_FILENAME = "excluded_uids.json"
EXCLUDED_LOG_SUBPATH = Path("10_Areas/Career/Internships/List/Excluded — Losing The Debate.md")

# InternDock (Task 1, 2026-08-24) — which guide URLs have already been
# Firecrawl-fetched, so a confirmed drop or confirmed non-drop is each
# checked at most once, ever. See discover_interndock()'s docstring below.
INTERNDOCK_SEEN_GUIDES_FILENAME = "interndock_seen_guides.json"

# Task (Phase 4, 2026-08-23 dossier audit): a per-run alert when a burst of
# new candidates all cross MAX_DEBATE_LOSSES together — real incident,
# 2026-08-21: 287 of the excluded log's 304 total entries (94%) were
# excluded on that single day, TikTok alone contributing 106. The gap this
# surfaces isn't "one company needs its own cap" — it's that a transient
# candidate backlog converts into permanent exclusion within
# MAX_DEBATE_LOSSES runs (~5 hours) with no signal to a human that it's
# happening. 20 is comfortably above the normal handful-per-run trickle
# (every other run in logs/runs.jsonl carries newly_excluded_count of 0-2)
# while still catching a burst early, not just after the fact in a manual
# audit.
NEWLY_EXCLUDED_ALERT_THRESHOLD = 20


def should_alert_on_exclusion_spike(newly_excluded_count: int) -> bool:
    return newly_excluded_count > NEWLY_EXCLUDED_ALERT_THRESHOLD


def load_debate_losses(state_dir) -> dict:
    path = Path(state_dir) / DEBATE_LOSSES_FILENAME
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def save_debate_losses(state_dir, losses: dict) -> None:
    path = Path(state_dir) / DEBATE_LOSSES_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(losses, indent=2, sort_keys=True) + "\n")


def load_excluded_uids(state_dir) -> set:
    path = Path(state_dir) / EXCLUDED_UIDS_FILENAME
    if not path.exists():
        return set()
    return set(json.loads(path.read_text()))


def save_excluded_uids(state_dir, excluded: set) -> None:
    path = Path(state_dir) / EXCLUDED_UIDS_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(excluded), indent=2) + "\n")


def load_interndock_seen_guides(state_dir) -> set:
    path = Path(state_dir) / INTERNDOCK_SEEN_GUIDES_FILENAME
    if not path.exists():
        return set()
    return set(json.loads(path.read_text()))


def save_interndock_seen_guides(state_dir, seen: set) -> None:
    path = Path(state_dir) / INTERNDOCK_SEEN_GUIDES_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(seen), indent=2) + "\n")


def discover_interndock(http_get, interndock_fetch_fn, state_dir) -> list:
    """New InternDock Listings from any not-yet-processed drop-shaped guide
    URL. interndock_fetch_fn(url) -> [{title,url,company,location}, ...] (a
    closure over the Firecrawl key, built at the __main__ call site — same
    injection pattern as fetch_page_fn) or None to turn InternDock discovery
    off entirely, same "absence means off" convention as fetch_page_fn/
    opt_cache_path.

    Idempotent by design, not time-gated: every candidate guide URL is
    Firecrawl-fetched at most once ever — state persists which have already
    been processed, drop or not, so a confirmed non-drop (a career-advice
    article sharing a drop-shaped slug) isn't re-fetched every run either.
    Real drops appear roughly every several weeks (the two dated ones
    confirmed this round are about 6 weeks apart), so running this check
    every hour costs nothing beyond one free sitemap.xml GET; the Firecrawl
    spend only happens the rare time a genuinely new candidate URL appears —
    that decouples cost from cadence, so no separate schedule needed.

    Fails open on the sitemap fetch itself (a real, if unlikely, InternDock
    outage must not halt the whole run the way a core single-feed source's
    schema-drift failure does — InternDock is opportunistic, not central)."""
    if interndock_fetch_fn is None or state_dir is None:
        return []
    try:
        candidates = fetch_interndock_drop_candidates(http_get)
    except requests.RequestException:
        return []
    seen_guides = load_interndock_seen_guides(state_dir)
    new_candidates = [c for c in candidates if c not in seen_guides]
    listings = []
    for url in new_candidates:
        for posting in interndock_fetch_fn(url):
            listings.append(normalize_interndock(posting))
        seen_guides.add(url)  # mark seen either way — a confirmed non-drop must not be re-fetched next run
    if new_candidates:
        save_interndock_seen_guides(state_dir, seen_guides)
    return listings


def update_debate_losses(losses: dict, deferred: list, written_uids: list) -> tuple:
    """Returns (updated_losses, newly_excluded: [(uid, listing), ...]).
    Increments the loss count for every deferred uid (a candidate that lost
    this run's per-bucket comparator sort); removes any uid that won (got
    written) this run entirely — it's in seen_ids.json now, its loss history
    is moot. A uid whose count reaches MAX_DEBATE_LOSSES is returned in
    newly_excluded and removed from losses — callers add it to the excluded
    set and log it; this function only does the counting."""
    losses = dict(losses)
    for uid in written_uids:
        losses.pop(uid, None)
    newly_excluded = []
    for uid, listing in deferred:
        losses[uid] = losses.get(uid, 0) + 1
        if losses[uid] >= MAX_DEBATE_LOSSES:
            newly_excluded.append((uid, listing))
            del losses[uid]
    return losses, newly_excluded


WRITE_GATE_FAILURES_FILENAME = "write_gate_failures.json"
WRITE_GATE_EXCLUDED_LOG_SUBPATH = Path("10_Areas/Career/Internships/List/Excluded — Failed The Write Gate.md")

# Task (Prompt 20, 2026-08-28 decision): a uid that structurally CANNOT pass
# the write gate (a dead URL, a company+title already vaulted from another
# source) still wins its bucket's debate_compare ranking every run — it's
# never "deferred" (that only happens to items _prioritize_and_cap itself
# cuts for budget reasons), so it never touches debate_losses.json or
# MAX_DEBATE_LOSSES, and it's never written, so it never reaches
# seen_ids.json either. Confirmed against the real incident this is built
# from: SimplifyJobs:de926b0a-99e7-4dbd-94cd-334ec565be9f failed
# url_liveness (HTTP 403) in every single one of the 186 runs it appeared in
# between 2026-08-10 and 2026-08-28 (18 days), while sitting in none of
# debate_losses.json, excluded_uids.json, or seen_ids.json the entire time —
# it occupied one of its bucket's limited MAX_NEW_WRITES_PER_RUN slots every
# run, forever, pushing a real competing candidate into deferred (and toward
# a debate loss it didn't otherwise deserve) in its place.
#
# Scoped to the two checks confirmed to repeat identically run over run for
# the SAME structural reason — also real, not hypothetical: logs/runs.jsonl's
# 684 records show url_liveness rejected 3274 times and cross_source_duplicate
# 2801 times. required_fields/format_compliance are deliberately excluded —
# SYSTEMIC_REJECTION_CHECKS below already means OUR normalizer/template is
# broken, not the uid; excluding the uid would hide our bug instead of
# surfacing it (and both are 0/684 in the same log, i.e. have never actually
# fired). not_duplicate is excluded too: dedup_new's own seen_ids/
# seen_this_run check already guarantees a new_listings item can't be in
# seen_ids, so this check structurally can't fail for the same uid across two
# runs — and, in the same 684-run log, it never has (0 occurrences).
WRITE_GATE_FAILURE_CHECKS = {"url_liveness", "cross_source_duplicate"}
# A dead link doesn't deserve MAX_DEBATE_LOSSES' 48-run benefit of the doubt
# — that number exists for genuinely ambiguous ranking losses (see that
# constant's own comment above). Dead-is-dead in a way out-ranked isn't. 3
# consecutive same-check failures is enough real confirmation (the cited
# SimplifyJobs case failed its check 186/186 times it ever appeared, with
# zero recoveries) while still tolerant of a single transient network blip
# on any one run.
WRITE_GATE_FAILURE_THRESHOLD = 3


def load_write_gate_failures(state_dir) -> dict:
    path = Path(state_dir) / WRITE_GATE_FAILURES_FILENAME
    if not path.exists():
        return {}
    return json.loads(path.read_text())


ZERO_MATCH_STREAKS_FILENAME = "zero_match_streaks.json"

# Task 3 (Prompt 19, 2026-08-28): a per-source alert when a source keeps
# fetching real postings but nothing survives the filter — the exact shape
# of the real Ashby incident this task was built from: fetch_counts frozen
# at 4 and filter_match_counts frozen at 0 for 115 consecutive hourly runs
# (2026-08-21 through 2026-08-28) before a human noticed by reading
# logs/runs.jsonl by hand. Investigated live (Prompt 19 Task 1) and NOT
# schema drift: 2 of the 4 postings are legitimately Canada-based
# (location_eligible correctly rejects them) and the other 2 are
# legitimately permanently excluded by the debate comparator
# (MAX_DEBATE_LOSSES) — a real, if coincidental, correctly-filtered
# outcome. But the pipeline had no way to tell that apart from a silent
# schema break without a human noticing. 24 (one day of hourly runs) is
# comfortably shorter than the 115 runs it actually took a human to notice
# this pass, while still long enough that a source's normal hour-to-hour dry
# spells (no new postings that hour) don't trip it on their own — this only
# fires once a source stays at exactly zero for a full day despite still
# fetching real data.
ZERO_MATCH_STREAK_ALERT_THRESHOLD = 24


def load_zero_match_streaks(state_dir) -> dict:
    path = Path(state_dir) / ZERO_MATCH_STREAKS_FILENAME
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def save_write_gate_failures(state_dir, failures: dict) -> None:
    path = Path(state_dir) / WRITE_GATE_FAILURES_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(failures, indent=2, sort_keys=True) + "\n")


def update_write_gate_failures(failures: dict, rejections: list, written_uids: list, now_iso: str) -> tuple:
    """Returns (updated_failures, newly_excluded: [(uid, check, reason), ...]).
    Tracks only WRITE_GATE_FAILURE_CHECKS — see that constant's citation for
    why the other checks are excluded. A uid that wins (gets written) this
    run has its failure history cleared entirely, same "a win wipes the
    slate" semantics as update_debate_losses's written_uids handling above —
    a dead URL can come back alive, a cross-source duplicate can leave the
    vault.

    A uid whose failing check CHANGES between runs restarts its streak at 1
    rather than continuing to accumulate: the count only means something as
    consecutive-same-reason evidence of one structural problem, not two
    different one-off failures added together."""
    failures = {k: dict(v) for k, v in failures.items()}
    for uid in written_uids:
        failures.pop(uid, None)
    newly_excluded = []
    for r in rejections:
        check = r["check"]
        if check not in WRITE_GATE_FAILURE_CHECKS:
            continue
        uid = r["uid"]
        entry = failures.get(uid)
        if entry is None or entry["check"] != check:
            failures[uid] = {"check": check, "count": 1, "first_seen": now_iso}
        else:
            entry["count"] += 1
        if failures[uid]["count"] >= WRITE_GATE_FAILURE_THRESHOLD:
            newly_excluded.append((uid, check, r["reason"]))
            del failures[uid]
    return failures, newly_excluded


def save_zero_match_streaks(state_dir, streaks: dict) -> None:
    path = Path(state_dir) / ZERO_MATCH_STREAKS_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(streaks, indent=2, sort_keys=True) + "\n")


def update_zero_match_streaks(streaks: dict, fetch_counts: dict, filter_match_counts: dict) -> tuple:
    """Returns (updated_streaks, newly_alerting: [source_name, ...]).

    Per source: fetch_count > 0 and filter_match_count == 0 increments the
    streak; filter_match_count > 0 resets it to 0 and marks the source as
    having "ever_matched" — a source that has never once produced a match
    isn't drifting, it's just structurally not matching anything, and never
    alerts (permissive-by-default, same spirit as core/filter.py's own
    gates: only an affirmative bad signal — a real regression from matching
    to not — fires this). fetch_count == 0 this run leaves the streak
    untouched: a single fetch hiccup (a transient RequestException already
    swallowed upstream in fetch_greenhouse/fetch_ashby/fetch_lever) shouldn't
    reset real streak progress, but it's not new zero-match signal either.

    Fires exactly once per streak, at the run the streak first reaches the
    threshold (`==`, not `>=`) — otherwise a source stuck at zero would
    re-file the same issue every run forever, the same "notify once, not
    every run" shape as run_once()'s bucket_at_capacity handling."""
    streaks = {k: dict(v) for k, v in streaks.items()}
    newly_alerting = []
    for name, fetch_count in fetch_counts.items():
        if fetch_count == 0:
            continue
        entry = streaks.setdefault(name, {"streak": 0, "ever_matched": False})
        if filter_match_counts.get(name, 0) > 0:
            entry["streak"] = 0
            entry["ever_matched"] = True
        else:
            entry["streak"] += 1
            if entry["ever_matched"] and entry["streak"] == ZERO_MATCH_STREAK_ALERT_THRESHOLD:
                newly_alerting.append(name)
    return streaks, newly_alerting

# A required_fields or format_compliance rejection means OUR normalizer/writer
# produced something malformed — a real bug, worth an issue. url_liveness and
# not_duplicate rejections are routine (a stale posting, an already-seen item)
# and would spam an issue on every ordinary run if treated the same way.
SYSTEMIC_REJECTION_CHECKS = {"required_fields", "format_compliance"}


def load_seen_ids(state_path) -> set:
    path = Path(state_path)
    if not path.exists():
        return set()
    return set(json.loads(path.read_text()))


def save_seen_ids(state_path, seen_ids: set) -> None:
    path = Path(state_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(seen_ids), indent=2) + "\n")


def build_matched_reason(listing, profile: dict) -> str:
    if listing.source == "SimplifyJobs":
        term = ", ".join(sorted(set(listing.terms) & set(profile["terms"])))
        return f"{term}, {listing.category}" if listing.category else term
    if listing.source == "Jose-Gael-Cruz-Lopez":
        return "Junior-eligible" if listing.target_year else "unrestricted (no class-year field)"
    if listing.source == "vanshb03":
        term = ", ".join(listing.terms)
        return f"{term}, {listing.sponsorship}" if listing.sponsorship else term
    if listing.source in ("zshah101", "ApplyGuy"):
        # Unlike zshah101 (terms always non-empty on a match), ApplyGuy's own
        # literal "Not specified" season maps to empty terms at normalize
        # time and _matches_applyguy passes it permissively (real on ~39% of
        # live entries, e.g. the live Point72 "Quantitative Developer Intern"
        # dossier, source=ApplyGuy, terms=[] — confirmed 2026-09-06) — so
        # category alone, with no leading ", ", must still be a valid reason.
        term = ", ".join(listing.terms)
        if term and listing.category:
            return f"{term}, {listing.category}"
        return term or listing.category or "matched"
    if listing.source in ("Greenhouse", "Ashby", "Lever", "Freehire", "AIJobs", "InternDock"):
        return matched_term_in_free_text(listing, profile) or "matched"
    return "matched"


def fetch_and_filter(profile: dict, http_get=None, excluded_ids: frozenset = frozenset()) -> dict:
    """Returns {source_name: {"fetch_count": int, "matched": [Listing, ...]}}.
    excluded_ids (Task N, Prompt 5) drops a uid that already lost the debate
    comparator MAX_DEBATE_LOSSES consecutive times here, before it's even
    counted as matched — the earliest seam available, so an excluded uid
    never reaches the Firecrawl content-fetch in validate_and_write either."""
    results = {}
    for name, fetch_fn in SOURCES:
        listings = fetch_fn(http_get)
        results[name] = {
            "fetch_count": len(listings),
            "matched": [
                l for l in listings
                if matches(l, profile) and not stage1_reject(l.title, l.raw_text)
                and compute_uid(l) not in excluded_ids
            ],
        }
    return results


def dedup_new(matched_by_source: dict, seen_ids: set, excluded_ids: frozenset = frozenset()):
    """Returns ([(uid, listing), ...] for genuinely new items, already_seen_count).
    excluded_ids is also checked here (belt-and-suspenders with
    fetch_and_filter's own check above) so nothing slips through if a caller
    ever builds matched_by_source some other way."""
    new = []
    already_seen = 0
    seen_this_run = set()
    for _name, info in matched_by_source.items():
        for listing in info["matched"]:
            uid = compute_uid(listing)
            if uid in excluded_ids:
                continue
            if uid in seen_ids or uid in seen_this_run:
                already_seen += 1
                continue
            seen_this_run.add(uid)
            new.append((uid, listing))
    return new, already_seen


def validate_and_write(new_listings, profile: dict, jarvis_dir, seen_ids: set, date_found: str,
                       http_head=None, fetch_page_fn=None, opt_cache=None, state_dir=None):
    """Renders + validates each new listing; writes the ones that pass into
    the Jarvis checkout. Does NOT push and does NOT mutate seen_ids — the
    caller must only do that after a confirmed push. Returns
    (written_uids: list[str], rejections: list[dict]).

    fetch_page_fn (url -> markdown or raises) enables the discovery-time
    posting fetch: one Firecrawl call per new validated match serves both the
    dossier's content section and the OPT-eligibility check. Fail-open — any
    fetch failure writes the thin dossier and never blocks discovery. Ordering
    is deliberate: the fetch runs only AFTER the write gate passes, so the
    18-a-run dead-URL rejections never cost a Firecrawl credit.

    opt_cache (uid -> {verdict, signal, checked}) persists across runs: an
    OPT-rejected posting is never marked seen (so it's retried hourly), and
    the cache is what stops that retry from re-fetching the same page every
    hour. Checked per-posting, not per-company — Palantir's US Government and
    Commercial roles differ on exactly this axis (verified 2026-07-18)."""
    opt_cache = opt_cache if opt_cache is not None else {}
    # Cross-source dedup truth is the files actually in the checkout (they
    # diverged from seen_ids after the 2026-07-18 manual cleanup), plus
    # whatever this run writes — first source in SOURCES order wins.
    dossier_keys = {
        cross_source_key(fm.get("company", ""), fm.get("title", ""), fm.get("url", ""))
        for fm in scan_dossiers(jarvis_dir)
    }
    written_uids = []
    rejections = []
    for uid, listing in new_listings:
        cached = opt_cache.get(uid)
        if cached and cached.get("verdict") == "excluded":
            rejections.append({"uid": uid, "check": "opt_eligibility",
                              "reason": f"{cached['signal']} (cached {cached['checked']})"})
            continue
        markdown = render_dossier(listing, uid, date_found, build_matched_reason(listing, profile),
                                  preferred_companies=profile.get("preferred_companies"))
        result = validate(listing, uid, markdown, seen_ids, http_head=http_head, dossier_keys=dossier_keys)
        if not result.passed:
            rejections.append({"uid": uid, "check": result.check, "reason": result.reason})
            continue
        posting_content = ""
        # Degraded-signal default: no content fetched yet (or ever, if
        # fetch_page_fn is None) — title/category alone still classify,
        # since every write needs a bucket. Refined below once/if real
        # posting content comes back.
        bucket, signal = classify(listing.title, listing.category, "", listing.company)
        if fetch_page_fn is not None:
            try:
                page_md = fetch_page_fn(listing.url)
            except Exception:
                page_md = ""  # fail-open: thin dossier beats a blocked run
            if page_md:
                posting_content = extract_content(page_md)
                # Adjacent-field content confirmation (Task A stage 2): needs
                # the fetched page, so it runs here rather than at the cheap
                # title-only stage1_reject seam in fetch_and_filter.
                if not stage2_confirm(listing.title, listing.company, posting_content):
                    rejections.append({"uid": uid, "check": "cs_relevance",
                                       "reason": "adjacent-field posting, no software signal in content"})
                    continue
                opt_signal = opt_exclusion(page_md)
                if opt_signal:
                    opt_cache[uid] = {"verdict": "excluded", "signal": opt_signal, "checked": date_found}
                    rejections.append({"uid": uid, "check": "opt_eligibility", "reason": opt_signal})
                    continue
                degree_signal = phd_only_exclusion(page_md)
                if degree_signal:
                    rejections.append({"uid": uid, "check": "degree_eligibility", "reason": degree_signal})
                    continue
                opt_cache[uid] = {"verdict": "eligible", "signal": None, "checked": date_found}
                bucket, signal = classify(listing.title, listing.category, posting_content, listing.company)
                enriched = render_dossier(listing, uid, date_found,
                                          build_matched_reason(listing, profile), posting_content,
                                          classification_callout(bucket, signal),
                                          preferred_companies=profile.get("preferred_companies"),
                                          # raw page_md, not posting_content: extract_content() caps at
                                          # CONTENT_LIMIT and drops label lines a stated deadline can sit in.
                                          deadline_posted=extract_deadline(page_md, date_found))
                # The gate validated the thin render; re-check format on the
                # enriched one — an extraction bug degrades to thin, never
                # writes malformed markdown into the vault.
                if check_format_compliance(enriched).passed:
                    markdown = enriched
        write_dossier(jarvis_dir, uid, markdown, listing.title, listing.company, BUCKET_FOLDERS[bucket],
                     state_dir=state_dir)
        written_uids.append(uid)
        dossier_keys.add(cross_source_key(listing.company, listing.title, listing.url))
    return written_uids, rejections


def file_github_issue(repo: str, title: str, body: str, run_gh=None) -> None:
    run_gh = run_gh or (lambda args: subprocess.run(args, capture_output=True, text=True))
    run_gh(["gh", "issue", "create", "--repo", repo, "--title", title, "--body", body])


def open_issue_bodies(repo: str, run_gh=None) -> str:
    """Every open issue body in one string; "" when gh fails, so nothing goes unreported."""
    run_gh = run_gh or (lambda args: subprocess.run(args, capture_output=True, text=True))
    # shortcut: reads the newest 500 open issues (57 open on 2026-12-24); paginate if that is ever passed
    result = run_gh(["gh", "issue", "list", "--repo", repo, "--state", "open", "--limit", "500",
                     "--json", "body", "--jq", ".[].body"])
    return result.stdout if result.returncode == 0 else ""


def disable_workflow(repo: str, workflow: str = "run", run_gh=None) -> None:
    """Same injection shape as file_github_issue — real `gh workflow
    disable` call by default, swappable for a fake in tests. "run" matches
    run.yml's own `name: run` (unambiguous among this repo's 5 workflows,
    same identifier a human already used once to pause it by hand)."""
    run_gh = run_gh or (lambda args: subprocess.run(args, capture_output=True, text=True))
    run_gh(["gh", "workflow", "disable", workflow, "--repo", repo])


def run_once(
    *,
    jarvis_dir,
    state_path,
    runs_log_path,
    now: datetime,
    profile: dict = None,
    http_get=None,
    http_head=None,
    push_fn=commit_and_push_with_retry,
    issue_fn=file_github_issue,
    open_issues_fn=open_issue_bodies,
    issue_repo: str = "gupta-builds/internship-research-loop",
    fetch_page_fn=None,
    opt_cache_path=None,
    state_dir=None,
    interndock_fetch_fn=None,
    quota: dict = None,
    budget: dict = None,
    disable_workflow_fn=disable_workflow,
) -> dict:
    profile = profile or load_profile()
    quota = quota if quota is not None else QUOTA_PER_RUN
    timestamp = now.isoformat()
    record = {
        "timestamp": timestamp,
        "fetch_counts": {},
        "filter_match_counts": {},
        "new_count": 0,
        "already_seen_count": 0,
        "deferred_count": 0,
        "written_count": 0,
        "rejections": [],
        "errors": [],
        "halted": False,
        "halt_reason": None,
        "paused": False,
        "pause_reason": None,
        "bucket_at_capacity": [],
        "dossier_total": 0,
        "quota_shortfall": {},
        "newly_excluded_count": 0,
        "write_gate_excluded_count": 0,
        "zero_match_alerts": [],
    }

    # Hard-pause check (2026-09-07 decision) — before ANYTHING else, so a
    # paused run spends zero fetch/Firecrawl budget and never lets a
    # partial write land the same run the threshold is crossed. Local glob
    # only (count_dossiers_by_bucket), no network cost either way.
    dossier_total_before = sum(count_dossiers_by_bucket(jarvis_dir).values())
    if dossier_total_before >= HARD_PAUSE_TOTAL_THRESHOLD:
        record["paused"] = True
        record["dossier_total"] = dossier_total_before
        record["pause_reason"] = (
            f"dossier_total {dossier_total_before} at/over the "
            f"{HARD_PAUSE_TOTAL_THRESHOLD}-dossier hard-pause threshold"
        )
        append_run_log(runs_log_path, record)
        disable_workflow_fn(issue_repo)
        issue_fn(
            issue_repo,
            f"Hard-paused: run.yml disabled at {timestamp} ({dossier_total_before} dossiers)",
            f"List/Dossiers/ (excluding Viewed/) reached {dossier_total_before}, at/over the "
            f"{HARD_PAUSE_TOTAL_THRESHOLD}-dossier hard-pause threshold. `run.yml` has been disabled "
            "via `gh workflow disable run` — nothing was fetched or written this run. This is a "
            "deliberate, one-time reversal of this repo's usual notification-never-refusal principle "
            "for total dossier volume specifically (see the dated 2026-09-07 note in Source of "
            "Truth.md). Re-enable with `gh workflow enable run` once the promotion backlog is worked "
            "down.",
        )
        return record

    excluded_ids = load_excluded_uids(state_dir) if state_dir is not None else set()

    try:
        check_schema_drift(http_get)
        seen_ids = load_seen_ids(state_path)
        matched_by_source = fetch_and_filter(profile, http_get, excluded_ids=excluded_ids)
        # Not one of the uniform SOURCES fetchers — needs Firecrawl plus its
        # own persisted state, not just http_get (see discover_interndock's
        # docstring). Added last so it naturally has lowest cross-source-
        # duplicate write-priority: InternDock's value is companies the
        # direct per-company sources don't already reach, not going first.
        interndock_listings = discover_interndock(http_get, interndock_fetch_fn, state_dir)
        interndock_matched = [
            l for l in interndock_listings
            if matches(l, profile) and not stage1_reject(l.title, l.raw_text)
            and compute_uid(l) not in excluded_ids
        ]
        matched_by_source["InternDock"] = {"fetch_count": len(interndock_listings), "matched": interndock_matched}
    except (SchemaDriftError, requests.RequestException) as exc:
        # RequestException too — a deleted repo, DNS failure, or 5xx used to
        # crash the process before any run-log record or issue existed (the
        # PRD's "source repo goes offline" risk, previously unmitigated).
        record["halted"] = True
        record["halt_reason"] = f"{type(exc).__name__}: {exc}"
        append_run_log(runs_log_path, record)
        issue_fn(
            issue_repo,
            f"Run halted ({type(exc).__name__}) at {timestamp}",
            f"Schema drift or source fetch failure — nothing was fetched, filtered, "
            f"or written this run.\n\n```\n{type(exc).__name__}: {exc}\n```",
        )
        return record

    for name, info in matched_by_source.items():
        record["fetch_counts"][name] = info["fetch_count"]
        record["filter_match_counts"][name] = len(info["matched"])

    if state_dir is not None:
        zero_match_streaks = load_zero_match_streaks(state_dir)
        zero_match_streaks, newly_zero_match_alerting = update_zero_match_streaks(
            zero_match_streaks, record["fetch_counts"], record["filter_match_counts"],
        )
        save_zero_match_streaks(state_dir, zero_match_streaks)
        record["zero_match_alerts"] = newly_zero_match_alerting
        for name in newly_zero_match_alerting:
            issue_fn(
                issue_repo,
                f"{name}: filter_match_count stuck at 0 for {ZERO_MATCH_STREAK_ALERT_THRESHOLD} consecutive runs ({timestamp})",
                f"{name} has kept returning real fetched postings (fetch_count > 0) but none have "
                f"survived the filter for {ZERO_MATCH_STREAK_ALERT_THRESHOLD} consecutive runs, despite "
                "having produced real matches before. This can be a genuine, if coincidental, run of "
                "correctly-filtered postings (see the 2026-08-28 Ashby investigation: Canada-based "
                "postings plus debate-comparator exclusion, not schema drift) — but it's also exactly "
                f"the shape a silent upstream schema change or a broken filter rule would produce. "
                f"Check core/schema_drift.py's coverage for {name} and the real current API response "
                "before assuming it's benign.",
            )

    new_listings, already_seen_count = dedup_new(matched_by_source, seen_ids, excluded_ids=excluded_ids)
    record["new_count"] = len(new_listings)
    record["already_seen_count"] = already_seen_count

    # budget (2026-09-07, added for reseed.py): an explicit escape hatch back
    # to the old "up to N, take what's available" ceiling via
    # _prioritize_and_cap — reseed's whole point is draining a wiped vault
    # with whatever's available, the opposite of exact-quota's "N or
    # nothing." Mutually exclusive with quota; the real hourly run (neither
    # passed) gets the new exact-quota behavior.
    if budget is not None:
        this_run, deferred = _prioritize_and_cap(
            new_listings, budget, preferred_companies=profile.get("preferred_companies")
        )
        quota_shortfall = {}
    else:
        this_run, deferred, quota_shortfall = _select_exact_quota(
            new_listings, quota, preferred_companies=profile.get("preferred_companies")
        )
    record["deferred_count"] = len(deferred)
    record["quota_shortfall"] = quota_shortfall

    opt_cache = {}
    if opt_cache_path and Path(opt_cache_path).exists():
        opt_cache = json.loads(Path(opt_cache_path).read_text())
    written_uids, rejections = validate_and_write(
        this_run, profile, jarvis_dir, seen_ids, now.date().isoformat(), http_head,
        fetch_page_fn=fetch_page_fn, opt_cache=opt_cache, state_dir=state_dir,
    )
    if opt_cache_path and opt_cache:
        Path(opt_cache_path).parent.mkdir(parents=True, exist_ok=True)
        Path(opt_cache_path).write_text(json.dumps(opt_cache, indent=2, sort_keys=True) + "\n")
    record["rejections"] = rejections

    # Task N (Prompt 5): count this run's debate loss for every deferred
    # candidate; a uid that won (got written) has its loss history dropped
    # entirely. A uid crossing MAX_DEBATE_LOSSES moves to the excluded set
    # and gets one line in a reviewable markdown log — not a silent,
    # permanent exclusion.
    if state_dir is not None:
        debate_losses = load_debate_losses(state_dir)
        debate_losses, newly_excluded = update_debate_losses(debate_losses, deferred, written_uids)
        save_debate_losses(state_dir, debate_losses)
        record["newly_excluded_count"] = len(newly_excluded)
        if newly_excluded:
            excluded_ids = load_excluded_uids(state_dir)
            excluded_ids.update(uid for uid, _listing in newly_excluded)
            save_excluded_uids(state_dir, excluded_ids)
            for uid, listing in newly_excluded:
                line = (
                    f"- **{listing.company}** — {listing.title} — [{listing.url}]({listing.url}) — "
                    f"excluded {now.date().isoformat()} — lost the debate {MAX_DEBATE_LOSSES} consecutive runs"
                )
                append_excluded_log(
                    Path(jarvis_dir) / EXCLUDED_LOG_SUBPATH, line, created_date=now.date().isoformat(),
                    max_losses=MAX_DEBATE_LOSSES,
                )
        if should_alert_on_exclusion_spike(record["newly_excluded_count"]):
            issue_fn(
                issue_repo,
                f"Debate-loss exclusion spike: {record['newly_excluded_count']} in one run ({timestamp})",
                f"{record['newly_excluded_count']} candidates crossed MAX_DEBATE_LOSSES "
                f"({MAX_DEBATE_LOSSES} consecutive losses) and were permanently excluded in this single "
                "run — well above the normal handful-per-run trickle. This usually means a burst of new "
                "candidates arrived together and lost the debate to each other, not that they're "
                "individually undesirable (see the 2026-08-21 incident: 287 of 304 total exclusions "
                "happened in one day). Review the newly-excluded entries in "
                "`Excluded — Losing The Debate.md` before treating any of them as a real quality signal.",
            )

    # Task (Prompt 20): a uid that fails the SAME write-gate check
    # WRITE_GATE_FAILURE_THRESHOLD consecutive runs it appears in is
    # structurally doomed (a dead URL, a company+title already in the vault),
    # not merely out-ranked — see WRITE_GATE_FAILURE_CHECKS's own citation.
    # It joins the SAME excluded_ids set debate losses use (a single source
    # of truth fetch_and_filter/dedup_new already check), so it stops
    # winning a this_run slot every run — logged to its own reviewable
    # markdown, not silently dropped.
    if state_dir is not None:
        write_gate_failures = load_write_gate_failures(state_dir)
        write_gate_failures, newly_wg_excluded = update_write_gate_failures(
            write_gate_failures, rejections, written_uids, timestamp
        )
        save_write_gate_failures(state_dir, write_gate_failures)
        record["write_gate_excluded_count"] = len(newly_wg_excluded)
        if newly_wg_excluded:
            excluded_ids = load_excluded_uids(state_dir)
            excluded_ids.update(uid for uid, _check, _reason in newly_wg_excluded)
            save_excluded_uids(state_dir, excluded_ids)
            for uid, check, reason in newly_wg_excluded:
                line = (
                    f"- `{uid}` — excluded {now.date().isoformat()} — failed `{check}` "
                    f"{WRITE_GATE_FAILURE_THRESHOLD} consecutive runs (last: {reason})"
                )
                append_write_gate_excluded_log(
                    Path(jarvis_dir) / WRITE_GATE_EXCLUDED_LOG_SUBPATH, line,
                    created_date=now.date().isoformat(), threshold=WRITE_GATE_FAILURE_THRESHOLD,
                )

    # Task A resource-limit notification (Standard §5): a bucket at/over
    # capacity or the global total crossing a threshold is surfaced, never a
    # write refusal — the writes above already happened regardless.
    bucket_counts = count_dossiers_by_bucket(jarvis_dir)
    record["bucket_at_capacity"] = sorted(b for b, c in bucket_counts.items() if c >= BUCKET_CAPACITY)
    record["dossier_total"] = sum(bucket_counts.values())

    notified = load_capacity_notified(state_dir) if state_dir is not None else {"buckets": [], "global": []}
    newly_notified = False
    for bucket in record["bucket_at_capacity"]:
        if bucket not in notified["buckets"]:
            notified["buckets"].append(bucket)
            newly_notified = True
            issue_fn(
                issue_repo,
                f"Bucket '{bucket}' at/over its {BUCKET_CAPACITY}-dossier notification threshold ({timestamp})",
                f"'{bucket}' now has {bucket_counts[bucket]} dossiers in List/Dossiers/ — this is a "
                "notification, not a write refusal (a full bucket is a signal to review more urgently, "
                "not a reason to lose a real posting). New matches keep writing into this bucket.",
            )
    for threshold in GLOBAL_ISSUE_THRESHOLDS:
        if record["dossier_total"] >= threshold and threshold not in notified["global"]:
            notified["global"].append(threshold)
            newly_notified = True
            issue_fn(
                issue_repo,
                f"Total dossier count crossed {threshold} ({timestamp})",
                f"List/Dossiers/ (excluding Viewed/) now has {record['dossier_total']} dossiers total.",
            )
    if state_dir is not None and newly_notified:
        save_capacity_notified(state_dir, notified)

    if should_run_weekly_rollup(now):
        week_start = now - timedelta(days=7)
        recent = load_recent_runs(runs_log_path, since=week_start)
        line = format_weekly_rollup(recent, week_start, now)
        append_weekly_rollup(Path(jarvis_dir) / RUN_LOG_MD_SUBPATH, line, created_date=now.date().isoformat())

    pushed = False
    try:
        pushed = push_fn(jarvis_dir, f"Auto-discovered {len(written_uids)} internship(s) — {now.date().isoformat()}")
    except GitPushError as exc:
        record["errors"].append(f"Jarvis push failed: {exc}")
        issue_fn(
            issue_repo,
            f"Jarvis push failed at {timestamp}",
            f"{len(written_uids)} validated dossier(s) were written locally but the push to "
            f"gupta-builds/Jarvis failed after retry:\n\n```\n{exc}\n```\n\n"
            "state/seen_ids.json was NOT updated for these — they'll be retried next run.",
        )

    if written_uids and not pushed:
        # Push failed (or, in principle, never ran) — do NOT mark these as
        # seen. They are still "new" next run and will be retried. This is
        # the ordering guarantee: seen-state only advances on confirmed push.
        pass
    else:
        seen_ids.update(written_uids)
        record["written_count"] = len(written_uids)

    save_seen_ids(state_path, seen_ids)
    append_run_log(runs_log_path, record)

    systemic = [r for r in rejections if r["check"] in SYSTEMIC_REJECTION_CHECKS]
    if systemic:
        # A systemic rejection is retried every run on purpose, so only a uid no
        # open issue names yet is filed. 2026-11-25 to 11-29: one Freehire row
        # with an empty url filed 11 issues.
        reported = open_issues_fn(issue_repo)
        systemic = [r for r in systemic if f"`{r['uid']}`" not in reported]
    if systemic:
        details = "\n".join(f"- `{r['uid']}` ({r['check']}): {r['reason']}" for r in systemic)
        issue_fn(
            issue_repo,
            f"Write-gate rejected {len(systemic)} item(s) on required_fields/format_compliance at {timestamp}",
            f"These indicate a bug in our own normalizer or template rendering, not routine "
            f"upstream noise (a stale URL or an already-seen item wouldn't trigger this):\n\n{details}",
        )

    return record


if __name__ == "__main__":
    REPO_ROOT = Path(__file__).parent
    now = datetime.now(timezone.utc)

    firecrawl_key = os.environ.get("FIRECRAWL_API_KEY")
    result = run_once(
        jarvis_dir=os.environ["JARVIS_DIR"],
        state_path=REPO_ROOT / "state" / "seen_ids.json",
        runs_log_path=REPO_ROOT / "logs" / "runs.jsonl",
        now=now,
        fetch_page_fn=(lambda url: fetch_posting_markdown(url, firecrawl_key)) if firecrawl_key else None,
        opt_cache_path=REPO_ROOT / "state" / "opt_cache.json",
        state_dir=REPO_ROOT / "state",
        interndock_fetch_fn=(lambda url: fetch_interndock_drop(url, firecrawl_key)) if firecrawl_key else None,
    )
    commit_and_push_with_retry(REPO_ROOT, f"Update state + logs — {now.date().isoformat()}")

    if result["halted"] or result["errors"]:
        raise SystemExit(1)
