CREATE TABLE IF NOT EXISTS collected_pages(
 id TEXT PRIMARY KEY, source_url TEXT NOT NULL, title TEXT NOT NULL,
 source_kind TEXT NOT NULL, collected_at TEXT NOT NULL, access_basis TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collected_images(
 id TEXT PRIMARY KEY, page_id TEXT NOT NULL REFERENCES collected_pages(id),
 source_locator TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
 UNIQUE(page_id,source_locator,sha256)
);
CREATE TABLE IF NOT EXISTS ocr_results(
 id TEXT PRIMARY KEY, image_id TEXT NOT NULL REFERENCES collected_images(id),
 engine TEXT NOT NULL, config_json TEXT NOT NULL, text TEXT NOT NULL,
 mean_confidence REAL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ocr_regions(
 result_id TEXT NOT NULL REFERENCES ocr_results(id), line_no INTEGER NOT NULL,
 text TEXT NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
 confidence REAL NOT NULL, PRIMARY KEY(result_id,line_no)
);
CREATE TABLE IF NOT EXISTS collection_jobs(
 id TEXT PRIMARY KEY, page_id TEXT REFERENCES collected_pages(id), status TEXT NOT NULL,
 detail_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ocr_ad_links(
 ad_id TEXT PRIMARY KEY REFERENCES ads(id), result_id TEXT NOT NULL REFERENCES ocr_results(id),
 review_status TEXT NOT NULL
);
