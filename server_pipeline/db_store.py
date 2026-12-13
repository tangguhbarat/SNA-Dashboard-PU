"""
Transactional SQLite Master Warehouse (`data/kemenpu_master.db`)
================================================================
- Seeds automatically from existing `data/enriched_corpus_for_sna.parquet`
- Deduplicates scraped multi-platform CSVs by normalized URL (`norm_url`)
- Tracks unlabeled new rows (`is_labeled = 0`) for fast 30-minute IndoBERT labeling
- Appends Gemini-verified uncertain samples to `data/gold_standard_active_learning.csv`
- Exports clean `data/enriched_corpus_for_sna.parquet` for Streamlit Cloud
"""

import os
import re
import csv
import hashlib
import sqlite3
from datetime import datetime, timezone, timedelta
import pandas as pd

WIB = timezone(timedelta(hours=7))

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(ROOT_DIR, "data")
SCRAPE_DIR = os.path.join(ROOT_DIR, "ScrapeData")
DB_PATH = os.path.join(DATA_DIR, "kemenpu_master.db")
PARQUET_PATH = os.path.join(DATA_DIR, "enriched_corpus_for_sna.parquet")
ACTIVE_LEARNING_CSV = os.path.join(DATA_DIR, "gold_standard_active_learning.csv")

PARQUET_COLUMNS = [
    "platform", "topic", "keyword", "user_id", "author", "handle", "url",
    "raw_content", "cleaned_content", "created_at", "likes", "comments",
    "shares", "reposts", "views", "total_engagement", "location",
    "raw_indobert_sentiment", "predicted_sentiment", "sentiment_name",
    "sentiment_label", "sentiment_score", "emotion", "emotion_9",
    "emotion_confidence", "emotion_sentiment", "date", "date_str",
    "year_month", "reach", "detected_region", "issue_category",
]


def normalize_url_key(url: str, raw_content: str = "", author: str = "", platform: str = "") -> str:
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    u = str(url or "").strip()
    if u and u.lower() not in ("nan", "none", "null", "#") and len(u) > 10:
        u_clean = u.replace("/photo/", "/video/")
        try:
            parts = urlsplit(u_clean)
            drop_params = {"fbclid", "igsh", "igshid", "si", "feature", "ref", "refsrc", "_rdr"}
            kept_q = [
                (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)
                if not k.lower().startswith("utm_") and k.lower() not in drop_params
            ]
            rebuilt = urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(kept_q), ""))
            if len(rebuilt) > 12:
                return rebuilt
        except Exception:
            return u_clean.rstrip("/").lower()
    # Fallback deterministic hash when URL is absent (e.g. certain RSS snippets)
    sig = f"{platform}|{author}|{re.sub(r'\\s+', ' ', str(raw_content or '').strip())[:180]}".lower()
    return "hash://" + hashlib.sha1(sig.encode("utf-8", errors="ignore")).hexdigest()


def _safe_int(val, default=0) -> int:
    try:
        if pd.isna(val):
            return default
        s = str(val).strip().replace(",", "")
        if not s:
            return default
        return max(0, min(500_000_000, int(float(s))))
    except Exception:
        return default


def _safe_float(val, default=0.0) -> float:
    try:
        if pd.isna(val):
            return default
        return float(val)
    except Exception:
        return default


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=60.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS posts (
            norm_url TEXT PRIMARY KEY,
            platform TEXT,
            topic TEXT,
            keyword TEXT,
            user_id TEXT,
            author TEXT,
            handle TEXT,
            url TEXT,
            raw_content TEXT,
            cleaned_content TEXT,
            created_at TEXT,
            likes INTEGER DEFAULT 0,
            comments INTEGER DEFAULT 0,
            shares INTEGER DEFAULT 0,
            reposts INTEGER DEFAULT 0,
            views INTEGER DEFAULT 0,
            total_engagement INTEGER DEFAULT 0,
            location TEXT DEFAULT '',
            raw_indobert_sentiment TEXT DEFAULT 'Netral',
            predicted_sentiment TEXT DEFAULT 'Netral',
            sentiment_name TEXT DEFAULT 'Netral',
            sentiment_label INTEGER DEFAULT 1,
            sentiment_score REAL DEFAULT 0.0,
            emotion TEXT DEFAULT 'Neutral',
            emotion_9 TEXT DEFAULT 'Neutral',
            emotion_confidence REAL DEFAULT 0.0,
            emotion_sentiment TEXT DEFAULT 'Netral',
            date_str TEXT,
            year_month TEXT,
            reach INTEGER DEFAULT 0,
            detected_region TEXT DEFAULT 'Nasional / Terpusat',
            issue_category TEXT DEFAULT 'Isu Umum Infrastruktur',
            is_labeled INTEGER DEFAULT 0,
            updated_at TEXT
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_labeled ON posts(is_labeled);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_date ON posts(date_str);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_posts_platform ON posts(platform);")
    conn.execute(
        """
        UPDATE posts SET location = ''
        WHERE location != '' AND (
            LOWER(TRIM(location)) IN ('locations', 'lokasi', 'explore', 'instagram', 'menteri pu', 'kemenhub', 'dody hanggodo', 'menteri dody')
            OR (platform = 'News' AND LENGTH(location) > 26)
        );
        """
    )
    conn.commit()
    return conn


def seed_from_parquet_if_empty(db_path: str = DB_PATH, parquet_path: str = PARQUET_PATH) -> int:
    """Imports existing enriched_corpus_for_sna.parquet on first initialization."""
    conn = get_connection(db_path)
    cur = conn.cursor()
    existing_cnt = cur.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    if existing_cnt > 0 or not os.path.exists(parquet_path):
        conn.close()
        return existing_cnt

    df = pd.read_parquet(parquet_path)
    now_iso = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    records = []
    for row in df.to_dict("records"):
        url_str = str(row.get("url", "") or "").strip()
        raw_c = str(row.get("raw_content") or row.get("cleaned_content") or "").strip()
        clean_c = str(row.get("cleaned_content") or raw_c).strip()
        if len(clean_c) < 5:
            continue
        plat = str(row.get("platform", "Other") or "Other").strip()
        auth = str(row.get("author", "Anonim") or "Anonim").strip()
        norm_u = normalize_url_key(url_str, raw_c, auth, plat)

        d_str = str(row.get("date_str", "") or "").strip()[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", d_str):
            m = re.search(r"(\d{4}-\d{2}-\d{2})", str(row.get("created_at", "") or str(row.get("date", ""))))
            d_str = m.group(1) if m else datetime.now(WIB).strftime("%Y-%m-%d")
        ym_str = d_str[:7]

        likes = _safe_int(row.get("likes", 0))
        comments = _safe_int(row.get("comments", 0))
        shares = _safe_int(row.get("shares", 0))
        reposts = _safe_int(row.get("reposts", 0))
        views = _safe_int(row.get("views", 0))
        tot_eng = likes + comments + shares + reposts
        reach = views + likes * 3 + comments * 5 + shares * 10 + reposts * 10

        sent_name = str(row.get("sentiment_name") or row.get("predicted_sentiment") or "Netral")
        emo_name = str(row.get("emotion") or row.get("emotion_9") or "Neutral")

        records.append((
            norm_u,
            plat,
            str(row.get("topic", "Kementerian_PU") or "Kementerian_PU"),
            str(row.get("keyword", "") or ""),
            str(row.get("user_id", "") or ""),
            auth,
            str(row.get("handle", "") or ""),
            url_str,
            raw_c,
            clean_c,
            str(row.get("created_at", f"{d_str} 12:00:00 WIB") or f"{d_str} 12:00:00 WIB"),
            likes, comments, shares, reposts, views, tot_eng,
            str(row.get("location", "") or ""),
            str(row.get("raw_indobert_sentiment") or sent_name),
            sent_name,
            sent_name,
            _safe_int(row.get("sentiment_label", 1), default=1),
            _safe_float(row.get("sentiment_score", 0.0)),
            emo_name,
            emo_name,
            _safe_float(row.get("emotion_confidence", 0.85)),
            str(row.get("emotion_sentiment") or sent_name),
            d_str,
            ym_str,
            reach,
            str(row.get("detected_region") or "Nasional / Terpusat"),
            str(row.get("issue_category") or "Isu Umum Infrastruktur"),
            1,
            now_iso,
        ))

    conn.executemany(
        """
        INSERT OR IGNORE INTO posts VALUES (
            ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
        )
        """,
        records,
    )
    conn.commit()
    final_cnt = cur.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    conn.close()
    return final_cnt


PLATFORM_CSV_MAP = {
    "News": "scraped_News_Only.csv",
    "Twitter": "scraped_Twitter_Only.csv",
    "Facebook": "scraped_Facebook_Only.csv",
    "Instagram": "scraped_Instagram_Only.csv",
    "Threads": "scraped_Threads_Only.csv",
    "YouTube": "scraped_YouTube_Only.csv",
    "TikTok": "scraped_TikTok_Only.csv",
}

_PU_FOREIGN_SCRIPT_RE = re.compile(
    r"[\u0E00-\u0E7F\u0400-\u04FF\uAC00-\uD7AF\u3040-\u30FF\u4E00-\u9FFF]"
)
_PU_NEWS_INDEX_RE = re.compile(
    r"^(?:nan|none|null)\s*\|\s*(?:kumpulan\s+topik|berita\s+terbaru|berita\s+terkini)|"
    r"^berita\s+(?:terkini\s+harian|terbaru\s+hari\s+ini)\b.*(?:\(\d+\)|\bterbaru\s+hari\s+ini\b)",
    re.I,
)
_PU_FALLBACK_DINAS_RE = re.compile(
    r"\b(?:dinas[\s-]+pu(?:pr)?|dpupr|dputr|kadis[\s-]+pu(?:pr)?|dinas[\s-]+pekerjaan[\s-]+umum)\b",
    re.I,
)
_PU_FALLBACK_VERT_RE = re.compile(
    r"\b(?:kemen[\s-]*pu|kementerian|menteri|dody|hanggodo|balai|bbws|bws|bbpjn|bpjn|bp2jk|bppw|ditjen|cipta\s+karya|bina\s+marga|sda\b|apbn|inpres\s+jalan\s+daerah|ijd|insan[\s-]+pu|hari[\s-]+(?:bakti|bhakti)[\s-]+pu(?:pr)?)\b",
    re.I,
)
_PU_FALLBACK_MENPU_RE = re.compile(
    r"\b(?:ment(?:eri|ri)[\s-]+(?:pekerjaan[\s-]+umum|pu\w*)|menpu|wamen[\s-]+pu|dod+y[\s-]+hanggodo|diana[\s-]+kusumastuti)\b",
    re.I,
)
_PU_FALLBACK_KEMENPU_RE = re.compile(
    r"\b(?:kemen[\s-]*pu(?:pr)?\w*|kement(?:eri|ri)an[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)|pu[\s-]+ri|pupr|ditjen[\s-]+(?:bina[\s-]+marga|sumber[\s-]+daya[\s-]+air|cipta[\s-]+karya)|bbws|bws|bbpjn|bpjn|insan[\s-]+pu|hari[\s-]+(?:bakti|bhakti)[\s-]+pu(?:pr)?)\b|pu\.go\.id",
    re.I,
)


def _get_pu_relevance_fn():
    try:
        from tools.relevance_filter import classify_pu_relevance as _clf
        return _clf
    except Exception:
        return None


def _get_pu_detect_topic():
    colab_dir = os.path.join(ROOT_DIR, "colab_cells")
    if os.path.isdir(colab_dir):
        import sys
        if colab_dir not in sys.path:
            sys.path.insert(0, colab_dir)
        try:
            from cell_02_config import detect_topic as _dt
            return _dt
        except Exception:
            pass
    return None


def evaluate_pu_relevance(
    text: str,
    author: str = "",
    handle: str = "",
    detect_topic_fn=None,
    rel_fn=None,
) -> tuple[bool, str | None, str]:
    """Menilai apakah konten benar-benar relevan dengan Kementerian PU / Menteri PU (prioritas modul Git-tracked)."""
    if rel_fn is None:
        rel_fn = _get_pu_relevance_fn()
    if rel_fn is not None:
        return rel_fn(text, author=author, handle=handle)

    c = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(c) < 8:
        return False, None, "TEKS_TERLALU_PENDEK"
    if _PU_NEWS_INDEX_RE.search(c):
        return False, None, "HALAMAN_INDEKS_BERITA"
    if len(_PU_FOREIGN_SCRIPT_RE.findall(c)) >= 4 and not _PU_FALLBACK_VERT_RE.search(c):
        return False, None, "AKSARA_ASING_NON_PU"

    if detect_topic_fn is None:
        detect_topic_fn = _get_pu_detect_topic()

    if detect_topic_fn is not None:
        t = detect_topic_fn(c)
        if t in ("Kementerian_PU", "Menteri_PU"):
            return True, t, "RELEVAN"
        return False, None, "DI_LUAR_KONTEKS_PU"

    if _PU_FALLBACK_DINAS_RE.search(c) and not _PU_FALLBACK_VERT_RE.search(c):
        return False, None, "DINAS_PEMDA_NON_KEMENPU"
    if _PU_FALLBACK_MENPU_RE.search(c):
        return True, "Menteri_PU", "RELEVAN"
    if _PU_FALLBACK_KEMENPU_RE.search(c):
        return True, "Kementerian_PU", "RELEVAN"
    return False, None, "DI_LUAR_KONTEKS_PU"


def ingest_scraped_csvs(platforms=None, scrape_dir: str = SCRAPE_DIR, db_path: str = DB_PATH) -> dict:
    """
    Reads scraped_<Platform>_Only.csv files, filters valid KemenPU posts,
    inserts brand-new rows with is_labeled=0, and updates engagement on existing rows.
    """
    # Optional topic & date normalizers from colab_cells if present
    colab_dir = os.path.join(ROOT_DIR, "colab_cells")
    detect_topic_fn = None
    parse_wib_fn = None
    if os.path.isdir(colab_dir):
        import sys
        if colab_dir not in sys.path:
            sys.path.insert(0, colab_dir)
        try:
            from cell_02_config import detect_topic as _dt, parse_to_standard_wib as _pw
            detect_topic_fn = _dt
            parse_wib_fn = _pw
        except Exception:
            pass

    rel_fn = _get_pu_relevance_fn()
    target_plats = platforms or list(PLATFORM_CSV_MAP.keys())
    conn = get_connection(db_path)
    cur = conn.cursor()
    now_iso = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    today_str = datetime.now(WIB).strftime("%Y-%m-%d")

    stats = {"inserted_new": 0, "updated_existing": 0, "rejected_irrelevant": 0, "by_platform": {}}

    for plat in target_plats:
        csv_name = PLATFORM_CSV_MAP.get(plat)
        if not csv_name:
            continue
        csv_path = os.path.join(scrape_dir, csv_name)
        if not os.path.exists(csv_path):
            continue

        try:
            try:
                df_csv = pd.read_csv(csv_path, encoding="utf-8-sig", low_memory=False)
            except Exception:
                df_csv = pd.read_csv(csv_path, low_memory=False)
        except Exception as e:
            print(f"[DB-INGEST] Skip {csv_name}: {e}")
            continue

        if df_csv.empty:
            continue

        plat_new = 0
        for row in df_csv.to_dict("records"):
            raw_c = str(row.get("content") or row.get("raw_content") or row.get("description") or "").strip()
            desc_c = str(row.get("description") or "").strip()
            if plat in ("News", "YouTube") and desc_c and desc_c not in raw_c:
                full_text = f"{raw_c} | {desc_c}".strip(" |")
            else:
                full_text = raw_c
            clean_c = re.sub(r"\s+", " ", full_text).strip()
            if len(clean_c) < 8:
                continue

            url_str = str(row.get("url") or "").strip()
            auth = str(row.get("author") or row.get("source") or row.get("handle") or "Anonim").strip()
            if not auth or auth.lower() in ("nan", "none"):
                auth = "Anonim"
            handle = str(row.get("handle") or "").strip()
            if handle.lower() in ("nan", "none"):
                handle = ""

            # Strict relevance gate: tolak konten nyasar / berita kementerian lain / pemda murni sebelum masuk SQLite
            is_rel, detected_t, _ = evaluate_pu_relevance(
                clean_c, author=auth, handle=handle, detect_topic_fn=detect_topic_fn, rel_fn=rel_fn
            )
            if not is_rel or detected_t not in ("Kementerian_PU", "Menteri_PU"):
                stats["rejected_irrelevant"] += 1
                continue
            topic_val = detected_t

            norm_u = normalize_url_key(url_str, clean_c, auth, plat)

            c_raw = str(row.get("created_at") or row.get("date") or "").strip()
            wib_str, d_str = None, None
            if parse_wib_fn is not None and c_raw:
                wib_str, d_str, _ = parse_wib_fn(c_raw, platform_name=plat)
            has_explicit_date = bool(d_str)
            if not d_str:
                m_d = re.search(r"(\d{4}-\d{2}-\d{2})", c_raw)
                if m_d:
                    d_str = m_d.group(1)
                    has_explicit_date = True
                else:
                    d_str = today_str
            if not wib_str:
                wib_str = f"{d_str} 12:00:00 WIB"
            ym_str = d_str[:7]

            likes = _safe_int(row.get("likes", 0))
            comments = _safe_int(row.get("comments", 0))
            shares = _safe_int(row.get("shares", 0))
            reposts = _safe_int(row.get("reposts", 0))
            views = _safe_int(row.get("views", 0))
            likes, comments, shares = sanitize_fb_engagement(plat, likes, comments, shares)
            tot_eng = likes + comments + shares + reposts
            reach = views + likes * 3 + comments * 5 + shares * 10 + reposts * 10
            loc_str = str(row.get("location") or "").strip()
            if loc_str.lower() in ("nan", "none"):
                loc_str = ""

            exists = cur.execute("SELECT is_labeled, date_str FROM posts WHERE norm_url = ?", (norm_u,)).fetchone()
            if exists is None:
                cur.execute(
                    """
                    INSERT INTO posts (
                        norm_url, platform, topic, keyword, user_id, author, handle, url,
                        raw_content, cleaned_content, created_at, likes, comments, shares,
                        reposts, views, total_engagement, location, date_str, year_month,
                        reach, is_labeled, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)
                    """,
                    (
                        norm_u, plat, topic_val, str(row.get("keyword") or ""),
                        str(row.get("post_id") or row.get("user_id") or ""),
                        auth, handle, url_str, clean_c, clean_c, wib_str,
                        likes, comments, shares, reposts, views, tot_eng,
                        loc_str, d_str, ym_str, reach, now_iso,
                    ),
                )
                plat_new += 1
                stats["inserted_new"] += 1
            else:
                if has_explicit_date and exists[1] != d_str:
                    cur.execute(
                        """
                        UPDATE posts
                        SET created_at = ?,
                            date_str = ?,
                            year_month = ?,
                            likes = MAX(likes, ?),
                            comments = MAX(comments, ?),
                            shares = MAX(shares, ?),
                            reposts = MAX(reposts, ?),
                            views = MAX(views, ?),
                            total_engagement = MAX(total_engagement, ?),
                            reach = MAX(reach, ?),
                            location = CASE WHEN (location IS NULL OR location = '') AND ? != '' THEN ? ELSE location END,
                            updated_at = ?
                        WHERE norm_url = ?
                        """,
                        (wib_str, d_str, ym_str, likes, comments, shares, reposts, views, tot_eng, reach, loc_str, loc_str, now_iso, norm_u),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE posts
                        SET likes = MAX(likes, ?),
                            comments = MAX(comments, ?),
                            shares = MAX(shares, ?),
                            reposts = MAX(reposts, ?),
                            views = MAX(views, ?),
                            total_engagement = MAX(total_engagement, ?),
                            reach = MAX(reach, ?),
                            location = CASE WHEN (location IS NULL OR location = '') AND ? != '' THEN ? ELSE location END,
                            updated_at = ?
                        WHERE norm_url = ?
                        """,
                        (likes, comments, shares, reposts, views, tot_eng, reach, loc_str, loc_str, now_iso, norm_u),
                    )
                stats["updated_existing"] += 1

        conn.commit()
        stats["by_platform"][plat] = plat_new

    conn.close()
    return stats


def sanitize_fb_engagement(plat: str, likes: int, comments: int, shares: int) -> tuple[int, int, int]:
    """Memperbaiki artefak 500.000 & pengali 1.000x ('48 komentar' -> 48000, '1 menyukai' -> 500000) pada Facebook."""
    likes = max(0, min(int(likes or 0), 500_000))
    comments = max(0, min(int(comments or 0), 500_000))
    shares = max(0, min(int(shares or 0), 500_000))
    if likes < 1000 and comments >= 50_000:
        comments = 0
    if likes < 1000 and shares >= 50_000:
        shares = 0
    if str(plat or "").strip().lower() == "facebook":
        if comments >= 499_000:
            comments = 0
        if shares >= 499_000:
            shares = 0
        if likes >= 499_000 and comments < 500:
            likes = 0
        if comments >= 2000 and (comments % 1000 == 0) and likes < (comments // 5):
            comments //= 1000
        if shares >= 2000 and (shares % 1000 == 0) and likes < (shares // 5):
            shares //= 1000
        if likes >= 1000 and (likes % 1000 == 0) and (
            (comments + shares) <= 5 or likes >= (comments + shares + 1) * 1500
        ):
            likes //= 1000
    return likes, comments, shares


def sanitize_fb_engagement_df(df: pd.DataFrame) -> pd.DataFrame:
    """Sanitasi vektorial artefak engagement Facebook pada DataFrame sebelum ekspor / render UI."""
    if df is None or df.empty or "platform" not in df.columns:
        return df
    is_fb = df["platform"].astype(str).str.lower() == "facebook"
    if not is_fb.any():
        return df
    c_499 = is_fb & (df["comments"] >= 499_000)
    if c_499.any():
        df.loc[c_499, "comments"] = 0
    s_499 = is_fb & (df["shares"] >= 499_000)
    if s_499.any():
        df.loc[s_499, "shares"] = 0
    l_499 = is_fb & (df["likes"] >= 499_000) & (df["comments"] < 500)
    if l_499.any():
        df.loc[l_499, "likes"] = 0
    c_1k = is_fb & (df["comments"] >= 2000) & ((df["comments"] % 1000) == 0) & (df["likes"] < (df["comments"] // 5))
    if c_1k.any():
        df.loc[c_1k, "comments"] = (df.loc[c_1k, "comments"] // 1000).astype("int32")
    s_1k = is_fb & (df["shares"] >= 2000) & ((df["shares"] % 1000) == 0) & (df["likes"] < (df["shares"] // 5))
    if s_1k.any():
        df.loc[s_1k, "shares"] = (df.loc[s_1k, "shares"] // 1000).astype("int32")
    cs_sum = df["comments"] + df["shares"]
    l_1k = is_fb & (df["likes"] >= 1000) & ((df["likes"] % 1000) == 0) & (
        (cs_sum <= 5) | (df["likes"] >= (cs_sum + 1) * 1500)
    )
    if l_1k.any():
        df.loc[l_1k, "likes"] = (df.loc[l_1k, "likes"] // 1000).astype("int32")
    return df


def fetch_unlabeled_posts(limit: int = 5000, db_path: str = DB_PATH) -> list:
    conn = get_connection(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT norm_url, platform, topic, author, location, raw_content, cleaned_content FROM posts WHERE is_labeled = 0 LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_predictions(labeled_rows: list, db_path: str = DB_PATH) -> int:
    if not labeled_rows:
        return 0
    conn = get_connection(db_path)
    now_iso = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
    payload = [
        (
            r.get("translated_content") or None,
            r.get("translated_content") or None,
            r["raw_indobert_sentiment"],
            r["predicted_sentiment"],
            r["sentiment_name"],
            int(r["sentiment_label"]),
            float(r["sentiment_score"]),
            r["emotion"],
            r["emotion_9"],
            float(r["emotion_confidence"]),
            r["emotion_sentiment"],
            r["detected_region"],
            r["issue_category"],
            now_iso,
            r["norm_url"],
        )
        for r in labeled_rows
    ]
    conn.executemany(
        """
        UPDATE posts
        SET raw_content = COALESCE(?, raw_content),
            cleaned_content = COALESCE(?, cleaned_content),
            raw_indobert_sentiment = ?,
            predicted_sentiment = ?,
            sentiment_name = ?,
            sentiment_label = ?,
            sentiment_score = ?,
            emotion = ?,
            emotion_9 = ?,
            emotion_confidence = ?,
            emotion_sentiment = ?,
            detected_region = ?,
            issue_category = ?,
            is_labeled = 1,
            updated_at = ?
        WHERE norm_url = ?
        """,
        payload,
    )
    conn.commit()
    conn.close()
    return len(payload)


def append_active_learning_sample(sample: dict, csv_path: str = ACTIVE_LEARNING_CSV) -> bool:
    """
    Saves Gemini-arbitrated uncertain / hard samples into `gold_standard_active_learning.csv`
    (deduplicated by normalized text hash) so Sunday 02:00 re-training continuously improves!
    """
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    text_clean = re.sub(r"\s+", " ", str(sample.get("cleaned_content", "")).strip())
    if len(text_clean) < 12:
        return False
    text_hash = hashlib.sha1(text_clean.lower().encode("utf-8", errors="ignore")).hexdigest()[:16]

    existing_hashes = set()
    if os.path.exists(csv_path):
        try:
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    existing_hashes.add(row.get("text_hash", ""))
        except Exception:
            pass

    if text_hash in existing_hashes:
        return False

    fieldnames = [
        "text_hash", "platform", "topic", "cleaned_content",
        "gemini_sentiment", "gemini_emotion", "indobert_raw_sentiment",
        "indobert_confidence", "reason", "created_at_wib",
    ]
    write_header = not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0
    with open(csv_path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        writer.writerow({
            "text_hash": text_hash,
            "platform": sample.get("platform", ""),
            "topic": sample.get("topic", "Kementerian_PU"),
            "cleaned_content": text_clean,
            "gemini_sentiment": sample.get("gemini_sentiment", "Netral"),
            "gemini_emotion": sample.get("gemini_emotion", "Neutral"),
            "indobert_raw_sentiment": sample.get("indobert_raw_sentiment", ""),
            "indobert_confidence": round(float(sample.get("indobert_confidence", 0.0)), 4),
            "reason": sample.get("reason", ""),
            "created_at_wib": datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB"),
        })
    return True


def export_active_parquet(
    parquet_path: str = PARQUET_PATH,
    db_path: str = DB_PATH,
    rolling_days: int = 0,
    max_rows: int = 220_000,
) -> pd.DataFrame:
    """
    Exports labeled rows from SQLite into `data/enriched_corpus_for_sna.parquet`
    (and `.csv` backup) while keeping RAM well within Streamlit Cloud's 1 GB limit.
    """
    conn = get_connection(db_path)
    query = "SELECT * FROM posts WHERE is_labeled = 1"
    params = []
    if rolling_days and rolling_days > 0:
        cutoff = (datetime.now(WIB) - timedelta(days=rolling_days)).strftime("%Y-%m-%d")
        query += " AND date_str >= ?"
        params.append(cutoff)
    query += " ORDER BY date_str DESC, total_engagement DESC"
    if max_rows and max_rows > 0:
        query += f" LIMIT {int(max_rows)}"

    df = pd.read_sql_query(query, conn, params=params)
    conn.close()

    if df.empty:
        return df

    # Guardrail otomatis di setiap ekspor Parquet (termasuk fast30 tiap 30 menit):
    # Saring seluruh 7 platform dari konten non-PU & sanitasi outlier artefak ID post
    try:
        from tools.relevance_filter import filter_pu_dataframe
        df = filter_pu_dataframe(df)
        if df.empty:
            return df
    except Exception:
        pass

    for col in ("likes", "comments", "shares", "reposts", "views"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).clip(lower=0, upper=500_000).astype("int32")
    bad_comm = (df["likes"] < 1000) & (df["comments"] >= 50_000)
    bad_sh = (df["likes"] < 1000) & (df["shares"] >= 50_000)
    if bad_comm.any():
        df.loc[bad_comm, "comments"] = 0
    if bad_sh.any():
        df.loc[bad_sh, "shares"] = 0
    df = sanitize_fb_engagement_df(df)
    df["total_engagement"] = (df["likes"] + df["comments"] + df["shares"] + df["reposts"]).astype("int32")
    df["reach"] = (df["views"] + df["likes"] * 3 + df["comments"] * 5 + df["shares"] * 10 + df["reposts"] * 10).astype("int32")

    df["date"] = pd.to_datetime(df["date_str"], errors="coerce")
    for col in PARQUET_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[PARQUET_COLUMNS]

    tmp_parquet = parquet_path + ".tmp"
    try:
        df.to_parquet(tmp_parquet, index=False, compression="zstd", compression_level=9)
    except Exception:
        df.to_parquet(tmp_parquet, index=False)
    os.replace(tmp_parquet, parquet_path)
    return df


def prune_irrelevant_posts(
    db_path: str = DB_PATH,
    parquet_path: str = PARQUET_PATH,
    dry_run: bool = True,
) -> dict:
    """Mengaudit dan (jika dry_run=False) memindahkan baris tidak relevan ke karantina lalu menghapus dari DB."""
    rel_fn = _get_pu_relevance_fn()
    detect_topic_fn = _get_pu_detect_topic()
    conn = get_connection(db_path)
    df = pd.read_sql_query("SELECT * FROM posts", conn)
    if df.empty:
        conn.close()
        return {"total": 0, "kept": 0, "removed": 0, "reconciled": 0, "by_reason": {}, "by_platform": {}, "quarantine_path": None, "samples": []}

    bad_urls = []
    reconcile_updates = []
    reason_counts = {}
    plat_counts = {}
    samples = []
    for row in df.to_dict("records"):
        txt = str(row.get("raw_content") or row.get("cleaned_content") or "").strip()
        auth = str(row.get("author") or "")
        hdl = str(row.get("handle") or "")
        ok, resolved_t, reason = evaluate_pu_relevance(
            txt, author=auth, handle=hdl, detect_topic_fn=detect_topic_fn, rel_fn=rel_fn
        )
        if not ok:
            bad_urls.append(row["norm_url"])
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
            pl = str(row.get("platform") or "Unknown")
            plat_counts[pl] = plat_counts.get(pl, 0) + 1
            if len(samples) < 10:
                samples.append((pl, str(row.get("date_str") or ""), reason, txt[:130]))
        elif resolved_t and resolved_t != row.get("topic"):
            reconcile_updates.append((resolved_t, row["norm_url"]))

    q_path = None
    if not dry_run:
        cur = conn.cursor()
        if reconcile_updates:
            cur.executemany("UPDATE posts SET topic = ? WHERE norm_url = ?", reconcile_updates)
        if bad_urls:
            bad_set = set(bad_urls)
            df_bad = df[df["norm_url"].isin(bad_set)].copy()
            ts = datetime.now(WIB).strftime("%Y%m%d_%H%M%S")
            q_path = os.path.join(DATA_DIR, f"quarantined_irrelevant_{ts}.parquet")
            try:
                df_bad.to_parquet(q_path, index=False, compression="zstd", compression_level=9)
            except Exception:
                df_bad.to_parquet(q_path, index=False)

            for i in range(0, len(bad_urls), 500):
                chunk = bad_urls[i:i + 500]
                ph = ",".join("?" for _ in chunk)
                cur.execute(f"DELETE FROM posts WHERE norm_url IN ({ph})", chunk)
        conn.commit()
        conn.close()
        if bad_urls or reconcile_updates:
            export_active_parquet(parquet_path=parquet_path, db_path=db_path)
    else:
        conn.close()

    return {
        "total": len(df),
        "kept": len(df) - len(bad_urls),
        "removed": len(bad_urls),
        "reconciled": len(reconcile_updates),
        "by_reason": reason_counts,
        "by_platform": plat_counts,
        "quarantine_path": q_path,
        "samples": samples,
    }
