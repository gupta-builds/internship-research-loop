import json
import shutil
from pathlib import Path

import pytest
import yaml

from ingestion.normalize import normalize_simplify
from vault_writer.writer import (
    DOSSIERS_MOC_LINK,
    REMOVED_DOSSIERS_MOC_LINK,
    build_frontmatter,
    company_slug,
    dossier_filename,
    dump_frontmatter,
    load_dossier_uids,
    move_dossier_to_viewed,
    render_dossier,
    write_dossier,
)

FIXTURES = Path(__file__).parent / "fixtures"
THROWAWAY_VAULT = FIXTURES / "throwaway_vault"
DOSSIERS_SUBPATH = Path("10_Areas/Career/Internships/List/Dossiers")


@pytest.fixture
def vault_root(tmp_path):
    """Copy of the committed throwaway_vault skeleton in a scratch dir per test,
    so tests never write into (and dirty) the git-tracked fixture."""
    dest = tmp_path / "vault"
    shutil.copytree(THROWAWAY_VAULT, dest)
    return dest


@pytest.fixture
def state_dir(tmp_path):
    return tmp_path / "state"


@pytest.fixture
def listing():
    raw = json.loads((FIXTURES / "simplifyjobs.json").read_text())[0]
    return normalize_simplify(raw)


def test_dossier_filename_sanitizes_illegal_chars():
    name = dossier_filename("Software Engineer", 'Fussball Club Cincinnati LLC ("FC Cincinnati")', set())
    assert name == "Software Engineer - Fussball Club Cincinnati LLC (FC Cincinnati).md"
    assert '"' not in name


def test_dossier_filename_collision_appends_number():
    existing = {"Software Engineer - Acme.md"}
    assert dossier_filename("Software Engineer", "Acme", existing) == "Software Engineer - Acme (2).md"


def test_dossier_filename_collision_increments_past_multiple():
    existing = {"Software Engineer - Acme.md", "Software Engineer - Acme (2).md"}
    assert dossier_filename("Software Engineer", "Acme", existing) == "Software Engineer - Acme (3).md"


def test_write_dossier_writes_expected_file(vault_root, listing):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "Junior-eligible, Summer 2027, Software Engineering")

    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "Other")

    expected_name = dossier_filename(listing.title, listing.company, set())
    expected_path = vault_root / DOSSIERS_SUBPATH / "Other" / expected_name
    assert path == expected_path
    assert path.read_text() == md


def test_write_dossier_routes_into_bucket_subfolder(vault_root, listing):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")

    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "1 - AI & ML")

    assert path.parent == vault_root / DOSSIERS_SUBPATH / "1 - AI & ML"
    assert path.exists()


def test_write_dossier_is_idempotent_on_uid(vault_root, listing, state_dir):
    uid = f"{listing.source}:{listing.raw_id}"
    md_v1 = render_dossier(listing, uid, "2026-07-17", "first pass")
    write_dossier(vault_root, uid, md_v1, listing.title, listing.company, "Other", state_dir=state_dir)

    md_v2 = render_dossier(listing, uid, "2026-07-18", "second pass, re-run same day")
    write_dossier(vault_root, uid, md_v2, listing.title, listing.company, "Other", state_dir=state_dir)

    dossiers_dir = vault_root / DOSSIERS_SUBPATH / "Other"
    files = [f for f in dossiers_dir.iterdir() if f.suffix == ".md"]
    assert len(files) == 1
    assert files[0].read_text() == md_v2


def test_write_dossier_different_uid_same_role_company_gets_collision_suffix(vault_root, listing, state_dir):
    """Same role+company but a genuinely different uid must not overwrite —
    only a re-write of the SAME uid is idempotent."""
    uid1 = f"{listing.source}:{listing.raw_id}"
    write_dossier(vault_root, uid1, render_dossier(listing, uid1, "2026-07-17", "r1"),
                  listing.title, listing.company, "Other", state_dir=state_dir)

    uid2 = f"{listing.source}:some-other-id"
    write_dossier(vault_root, uid2, render_dossier(listing, uid2, "2026-07-17", "r2"),
                  listing.title, listing.company, "Other", state_dir=state_dir)

    dossiers_dir = vault_root / DOSSIERS_SUBPATH / "Other"
    files = sorted(f.name for f in dossiers_dir.iterdir() if f.suffix == ".md")
    assert len(files) == 2


def test_write_dossier_creates_missing_dossiers_dir(tmp_path, listing):
    """vault_root with no pre-existing Dossiers/ folder at all still works."""
    bare_vault = tmp_path / "bare_vault"
    bare_vault.mkdir()
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")

    path = write_dossier(bare_vault, uid, md, listing.title, listing.company, "Other")

    assert path.exists()


def test_write_dossier_records_uid_manifest(vault_root, listing, state_dir):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")

    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "Other", state_dir=state_dir)

    manifest = load_dossier_uids(state_dir)
    assert manifest[str(path.relative_to(vault_root))] == uid


def test_write_dossier_without_state_dir_records_no_manifest(vault_root, listing, tmp_path):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")

    write_dossier(vault_root, uid, md, listing.title, listing.company, "Other")

    assert not (tmp_path / "state" / "dossier_uids.json").exists()


# --- Task G: dossier interlinking (Internship Notes Standard §1) ---

def test_build_frontmatter_includes_moc_link_and_company_tag(listing):
    fm = build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason")

    assert fm["notes"] == [DOSSIERS_MOC_LINK]
    assert f"company/{company_slug(listing.company)}" in fm["tags"]
    # field order: notes immediately after next; preference_tier (Task O)
    # sits between notes and tags; tags stays last.
    keys = list(fm.keys())
    assert keys.index("next") + 1 == keys.index("notes")
    assert keys.index("notes") + 1 == keys.index("preference_tier")
    assert keys.index("preference_tier") + 1 == keys.index("tags")


def test_company_slug_matches_real_standard_examples():
    assert company_slug("Appian") == "appian"
    assert company_slug("Aquatic Capital Management") == "aquatic-capital-management"


def test_company_slug_normalizes_case_and_whitespace_for_same_company_clustering():
    """Two dossiers for the same company (varying casing/whitespace) must
    produce the identical tag — Obsidian's tag pane clusters on exact string
    match, per the Standard's §1 same-company clustering rule."""
    assert company_slug("Aquatic Capital Management") == company_slug("  aquatic capital management  ")
    assert company_slug("Aquatic Capital Management") == company_slug("AQUATIC CAPITAL MANAGEMENT")


def test_render_dossier_frontmatter_contains_moc_link_and_company_tag(listing):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")
    assert DOSSIERS_MOC_LINK in md


# --- Task O: preference_tier frontmatter field ---

def test_build_frontmatter_preference_tier_null_when_no_preferred_companies_given(listing):
    fm = build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason")
    assert fm["preference_tier"] is None


def test_build_frontmatter_preference_tier_matches_real_preferred_company(listing):
    """listing's real company is 'Palantir' (tests/fixtures/simplifyjobs.json)
    — not itself in preferred_companies, so mutate it to a real preferred
    entry to show the matched-tier case."""
    listing.company = "Google"
    fm = build_frontmatter(
        listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason",
        preferred_companies={"Google": "high"},
    )
    assert fm["preference_tier"] == "high"


def test_render_dossier_shows_real_rendered_frontmatter_with_preference_match(listing):
    """Real rendered frontmatter (not just the dict) — confirms preference_tier
    actually serializes into the note, per the Verification section's ask to
    show a real dossier with a preference match."""
    listing.company = "Microsoft"
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(
        listing, uid, "2026-07-17", "reason", preferred_companies={"Microsoft": "high"},
    )
    assert "preference_tier: high" in md
    assert f"company/{company_slug(listing.company)}" in md


# --- Task H: recheck.py moves closed postings to Viewed/, doesn't delete ---

def test_move_dossier_to_viewed_moves_file_and_updates_frontmatter(vault_root, listing, state_dir):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")
    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "Other", state_dir=state_dir)

    new_path = move_dossier_to_viewed(
        vault_root, path, "absent from live feed", "2026-07-30", state_dir=state_dir
    )

    assert not path.exists()
    assert new_path.exists()
    assert new_path.parent == vault_root / DOSSIERS_SUBPATH / "Viewed"

    text = new_path.read_text()
    assert "status: removed" in text
    assert "removed_date: '2026-07-30'" in text or "removed_date: 2026-07-30" in text
    assert "removed_reason: absent from live feed" in text
    assert DOSSIERS_MOC_LINK in text
    assert REMOVED_DOSSIERS_MOC_LINK in text


def test_move_dossier_to_viewed_keeps_the_links_already_in_notes(vault_root, listing, state_dir):
    """archiving appends the Removed link; a link someone added earlier stays."""
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")
    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "Other", state_dir=state_dir)
    _, front, body = path.read_text().split("---\n", 2)
    data = yaml.safe_load(front)
    data["notes"].append("[[Example Company]]")
    path.write_text(f"---\n{dump_frontmatter(data)}---\n{body}")

    new_path = move_dossier_to_viewed(vault_root, path, "active: false upstream", "2026-07-30", state_dir=state_dir)

    assert "[[Example Company]]" in new_path.read_text()


def test_move_dossier_to_viewed_updates_uid_manifest(vault_root, listing, state_dir):
    uid = f"{listing.source}:{listing.raw_id}"
    md = render_dossier(listing, uid, "2026-07-17", "reason")
    path = write_dossier(vault_root, uid, md, listing.title, listing.company, "Other", state_dir=state_dir)

    new_path = move_dossier_to_viewed(
        vault_root, path, "active: false upstream", "2026-07-30", state_dir=state_dir
    )

    manifest = load_dossier_uids(state_dir)
    assert manifest[str(new_path.relative_to(vault_root))] == uid
    assert str(path.relative_to(vault_root)) not in manifest


def test_move_dossier_to_viewed_does_not_overwrite_filename_collision(vault_root):
    """Fix 2, Prompt 5 review (2026-07-30): two dossiers with the identical
    filename can legitimately coexist in two different bucket folders
    (bucket-scoped collision checks at write time only look within one
    bucket folder). Moving both into the single flat Viewed/ folder must not
    let the second move silently overwrite the first — real data loss with
    zero prior test coverage. Constructed directly rather than relying on a
    real collision existing in the current vault."""
    fm_template = """---
company: Acme
title: SWE Intern
url: https://acme.example/{slug}
source: SimplifyJobs
terms: []
locations: []
target_year: []
date_posted:
date_found: '2026-07-17'
matched_reason: reason
status: unreviewed
next:
notes:
  - "[[10_Areas/Career/Internships/List/Dossiers MOC]]"
tags:
  - internship
---
# SWE Intern
Content {label}
"""
    a_dir = vault_root / DOSSIERS_SUBPATH / "Other"
    b_dir = vault_root / DOSSIERS_SUBPATH / "1 - AI & ML"
    a_dir.mkdir(parents=True, exist_ok=True)
    b_dir.mkdir(parents=True, exist_ok=True)
    (a_dir / "SWE Intern - Acme.md").write_text(fm_template.format(slug="a", label="A"))
    (b_dir / "SWE Intern - Acme.md").write_text(fm_template.format(slug="b", label="B"))

    p1 = move_dossier_to_viewed(vault_root, a_dir / "SWE Intern - Acme.md", "absent from live feed", "2026-07-30")
    p2 = move_dossier_to_viewed(vault_root, b_dir / "SWE Intern - Acme.md", "absent from live feed", "2026-07-30")

    assert p1 != p2
    assert p1.exists() and p2.exists()
    assert "Content A" in p1.read_text()
    assert "Content B" in p2.read_text()


# --- deadline_posted / own_deadline (Internship Notes Standard §8) ---

def test_build_frontmatter_sets_own_deadline_seven_days_after_date_found_when_no_posted_deadline(listing):
    fm = build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason")
    assert fm["deadline_posted"] is None
    assert fm["own_deadline"] == "2026-07-24"


def test_build_frontmatter_own_deadline_crosses_a_month_boundary(listing):
    fm = build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-28", "reason")
    assert fm["own_deadline"] == "2026-08-04"


def test_build_frontmatter_stated_deadline_wins_and_leaves_own_deadline_null(listing):
    fm = build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-22", "reason",
                           deadline_posted="2026-09-01")
    assert fm["deadline_posted"] == "2026-09-01"
    assert fm["own_deadline"] is None


def test_build_frontmatter_deadline_fields_sit_right_after_date_found(listing):
    keys = list(build_frontmatter(listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason"))
    assert keys.index("date_found") + 1 == keys.index("deadline_posted")
    assert keys.index("deadline_posted") + 1 == keys.index("own_deadline")
    assert keys.index("own_deadline") + 1 == keys.index("matched_reason")


def test_render_dossier_renders_both_deadline_keys(listing):
    md = render_dossier(listing, f"{listing.source}:{listing.raw_id}", "2026-07-17", "reason")
    assert "deadline_posted:\n" in md  # blank scalar, same as every other null field
    assert "own_deadline: '2026-07-24'" in md
    md2 = render_dossier(listing, f"{listing.source}:{listing.raw_id}", "2026-07-22", "reason",
                         deadline_posted="2026-09-01")
    assert "deadline_posted: '2026-09-01'" in md2
    assert "own_deadline:\n" in md2
