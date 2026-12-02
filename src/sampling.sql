CREATE TABLE IF NOT EXISTS sample_candidates(
 id TEXT PRIMARY KEY, source_url TEXT NOT NULL, source_kind TEXT NOT NULL,
 product_name TEXT, food_type_hint TEXT NOT NULL, claim_text TEXT NOT NULL,
 review_no TEXT, source_locator TEXT, ocr_result_id TEXT REFERENCES ocr_results(id),
 target_group TEXT NOT NULL CHECK(target_group IN ('normal_candidate','enforcement_candidate','unselected')),
 collected_at TEXT NOT NULL, UNIQUE(source_url,claim_text)
);
CREATE TABLE IF NOT EXISTS sample_reviews(
 candidate_id TEXT NOT NULL REFERENCES sample_candidates(id), reviewer TEXT NOT NULL,
 label TEXT NOT NULL CHECK(label IN ('normal','violation','uncertain','out_of_scope')),
 food_type TEXT NOT NULL CHECK(food_type IN ('health_functional','tablet_capsule_general','unknown','out_of_scope')),
 claim_type TEXT NOT NULL, ho INTEGER CHECK(ho BETWEEN 1 AND 5), evidence TEXT NOT NULL,
 reviewed_at TEXT NOT NULL, PRIMARY KEY(candidate_id,reviewer)
);
