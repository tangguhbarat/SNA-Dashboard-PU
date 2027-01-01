import os
import re
import pandas as pd
# pyrefly: ignore[missing-import]
import numpy as np
# pyrefly: ignore[missing-import]
import streamlit as st

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
PARQUET_PATH = os.path.join(DATA_DIR, 'enriched_corpus_for_sna.parquet')
CSV_PATH = os.path.join(DATA_DIR, 'enriched_corpus_for_sna.csv')

# Indonesian Stopwords
STOPWORDS_ID = {
    'dan', 'yang', 'di', 'ini', 'itu', 'ke', 'dari', 'untuk', 'pada', 'dengan',
    'adalah', 'akan', 'atau', 'juga', 'dalam', 'bisa', 'ada', 'tidak', 'sudah',
    'karena', 'oleh', 'saat', 'para', 'seperti', 'lebih', 'harus', 'kami', 'kita',
    'bagi', 'saja', 'masih', 'tentang', 'telah', 'mereka', 'ia', 'itu', 'hal',
    'tersebut', 'kata', 'agar', 'lalu', 'maka', 'namun', 'serta', 'pun', 'yakni',
    'antara', 'setiap', 'tetapi', 'hingga', 'secara', 'begitu', 'bahwa', 'atas',
    'nya', 'se', 'tak', 'yg', 'gak', 'ga', 'gk', 'udah', 'dah', 'lah', 'dong',
    'kok', 'sih', 'kan', 'tuh', 'nih', 'deh', 'ya', 'lo', 'gue', 'lu', 'gw',
    'https', 'http', 'www', 'com', 'rt', 'amp', 'nan', 'none',
}

TOPIC_STOPWORDS = {
    'kemenpu', 'kementerian', 'pekerjaan', 'umum', 'menteri', 'pu',
    'kemenpupr', 'pupr', 'program', 'pemerintah', 'ri', 'indonesia',
    'dody', 'hanggodo', 'diana', 'kusumastuti', 'basuki', 'hadimuljono',
    'wamen', 'pak', 'bapak', 'bu', 'ibu', 'pejabat', 'sekjen', 'balai'
}

ALL_STOPWORDS = STOPWORDS_ID | TOPIC_STOPWORDS

def clean_pu_entities(text: str) -> str:
    """
    Membersihkan kata entitas (KemenPU, nama Menteri Dody Hanggodo, Wamen Diana, Pak Basuki)
    dari teks agar WordCloud fokus pada ISU SUBSTANTIF yang dibahas masyarakat.
    Contoh: 'kemenpu kurang andal dalam penanggulangan bencana banjir di aceh'
    -> 'kurang andal dalam penanggulangan bencana banjir di aceh'
    """
    if not isinstance(text, str):
        return ""
    
    patterns = [
        r'\bkementerian\s+pekerjaan\s+umum\s+dan\s+perumahan\s+rakyat\b',
        r'\bkementerian\s+pekerjaan\s+umum\s+ri\b',
        r'\bkementerian\s+pekerjaan\s+umum\b',
        r'\bkementerian\s+pupr\b',
        r'\bkementerian\s+pu\b',
        r'\bmenteri\s+pekerjaan\s+umum\b',
        r'\bmenteri\s+dody\s+hanggodo\b',
        r'\bmenteri\s+dody\b',
        r'\bmenteri\s+pu\b',
        r'\bmenteri\s+pupr\b',
        r'\bpak\s+dody\s+hanggodo\b',
        r'\bpak\s+dody\b',
        r'\bbapak\s+dody\s+hanggodo\b',
        r'\bbapak\s+dody\b',
        r'\bpak\s+menteri\b',
        r'\bbapak\s+menteri\b',
        r'\bibu\s+wamen\b',
        r'\bbu\s+wamen\b',
        r'\bibu\s+diana\s+kusumastuti\b',
        r'\bbu\s+diana\s+kusumastuti\b',
        r'\bibu\s+diana\b',
        r'\bbu\s+diana\b',
        r'\bpak\b',
        r'\bbapak\b',
        r'\bbu\b',
        r'\bibu\b',
        r'\bmenteri\b',
        r'\bdody\s+hanggodo\b',
        r'\bdody\b',
        r'\bhanggodo\b',
        r'\bwamen\s+pu\b',
        r'\bwakil\s+menteri\s+pu\b',
        r'\bwakil\s+menteri\b',
        r'\bwamen\b',
        r'\bdiana\s+kusumastuti\b',
        r'\bdiana\b',
        r'\bkusumastuti\b',
        r'\bbasuki\s+hadimuljono\b',
        r'\bpak\s+basuki\b',
        r'\bpak\s+bas\b',
        r'\bbasuki\b',
        r'\bhadimuljono\b',
        r'\bkemenpupr\b',
        r'\bkemenpu\b',
        r'\bpupr\b',
        r'\bpu\s+ri\b',
        r'\bpu\b',
    ]
    cleaned = text
    for pat in patterns:
        cleaned = re.sub(pat, ' ', cleaned, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', cleaned).strip()

EMOTION_LEXICON = {
    'Senang': ['senang', 'bahagia', 'gembira', 'sukacita', 'ceria', 'riang', 'puas',
               'bangga', 'syukur', 'bersyukur', 'senyum', 'tertawa', 'hore', 'mantap',
               'keren', 'asik', 'asyik', 'hebat', 'luar biasa', 'amazing', 'good', 'love',
               'suka', 'yeay', 'yey', 'bravo', 'top', 'joss', 'mantul', 'wah'],
    'Sedih': ['sedih', 'duka', 'pilu', 'nelangsa', 'haru', 'menangis', 'nangis',
              'menyesal', 'kecewa', 'kehilangan', 'tragis', 'muram', 'galau', 'hopeless',
              'menderita', 'derita', 'kasihan', 'miris', 'pedih'],
    'Marah': ['marah', 'kesal', 'geram', 'murka', 'emosi', 'dongkol', 'jengkel',
              'benci', 'muak', 'berang', 'ngamuk', 'amarah', 'dendam', 'kutuk',
              'laknat', 'bangsat', 'brengsek', 'sialan', 'kampret', 'anjing', 'goblog',
              'bodoh', 'tolol', 'idiot', 'goblok', 'busuk', 'bajingan'],
    'Takut': ['takut', 'khawatir', 'cemas', 'was-was', 'ngeri', 'menakutkan', 'horor',
              'panik', 'gentar', 'gelisah', 'waswas', 'ragu', 'phobia', 'teror',
              'ancaman', 'mengancam', 'bahaya', 'berbahaya', 'waspada', 'seram'],
    'Terkejut': ['terkejut', 'kaget', 'heran', 'tercengang', 'terperangah', 'wow',
                 'astaga', 'astagfirullah', 'duh', 'waduh', 'gila', 'anjir', 'njir',
                 'shock', 'speechless', 'ternyata', 'mendadak', 'tiba-tiba'],
    'Jijik': ['jijik', 'mual', 'muak', 'basi', 'busuk', 'jorok', 'kotor', 'sampah',
              'kotoran', 'najis', 'hina', 'rendah', 'menjijikkan', 'ogah', 'eneg',
              'menjemukan', 'bosan', 'ilfeel'],
}

def detect_emotion(text):
    if not isinstance(text, str) or not text.strip():
        return 'Netral'
    text_lower = text.lower()
    scores = {}
    for emotion, keywords in EMOTION_LEXICON.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        if score > 0:
            scores[emotion] = score
    if not scores:
        return 'Netral'
    return max(scores, key=scores.get)

def extract_emojis(text):
    if not isinstance(text, str):
        return []
    # pyrefly: ignore[missing-import]
    import emoji
    return [c for c in text if c in emoji.EMOJI_DATA]

CORPUS_CACHE_VERSION = "2027-01-01-kendal-sutami-fix-v12"
LIVE_GITHUB_REPO = os.environ.get("GITHUB_REPO", "tangguhbarat/SNA-Dashboard-PU").strip()
LIVE_RAW_BASE = f"https://raw.githubusercontent.com/{LIVE_GITHUB_REPO}/data-live/data"


@st.cache_data(ttl=300, show_spinner=False)
def _sync_live_data_if_newer() -> float:
    """
    Checks GitHub's bloat-free `data-live` branch every 5 minutes (`ttl=300`).
    If the Ubuntu server (`100.71.56.44`) published newer scraped & labeled data,
    atomically downloads `enriched_corpus_for_sna.parquet` and SNA summaries
    without restarting Streamlit Cloud!
    """
    import json
    import time
    import urllib.request

    cb = int(time.time() // 60)
    manifest_url = f"{LIVE_RAW_BASE}/live_manifest.json?cb={cb}"
    local_manifest_path = os.path.join(DATA_DIR, "live_manifest.json")
    try:
        req = urllib.request.Request(manifest_url, headers={"Cache-Control": "no-cache", "Pragma": "no-cache"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            remote_manifest = json.loads(resp.read().decode("utf-8", errors="ignore"))
        remote_epoch = int(remote_manifest.get("updated_epoch", 0))
    except Exception:
        return os.path.getmtime(PARQUET_PATH) if os.path.exists(PARQUET_PATH) else 0.0

    local_epoch = 0
    if os.path.exists(local_manifest_path):
        try:
            with open(local_manifest_path, "r", encoding="utf-8") as lf:
                local_epoch = int(json.load(lf).get("updated_epoch", 0))
        except Exception:
            local_epoch = 0

    remote_rows = int(remote_manifest.get("total_rows", 0))
    row_mismatch = False
    if remote_rows > 0 and os.path.exists(PARQUET_PATH):
        try:
            import pyarrow.parquet as pq
            if pq.ParquetFile(PARQUET_PATH).metadata.num_rows != remote_rows:
                row_mismatch = True
        except Exception:
            row_mismatch = True

    if remote_epoch > local_epoch or row_mismatch:
        os.makedirs(DATA_DIR, exist_ok=True)
        files_to_pull = [
            "enriched_corpus_for_sna.parquet",
            "all_topics_sna_summary.json",
            "kementerian_pu_sna_summary.json",
            "menteri_pu_sna_summary.json",
        ]
        parquet_ok = False
        for fname in files_to_pull:
            dst = os.path.join(DATA_DIR, fname)
            tmp_dst = dst + ".dl_tmp"
            try:
                f_url = f"{LIVE_RAW_BASE}/{fname}?v={remote_epoch}"
                req_f = urllib.request.Request(f_url, headers={"Cache-Control": "no-cache"})
                to_sec = 45 if fname.endswith(".parquet") else 15
                with urllib.request.urlopen(req_f, timeout=to_sec) as r_f, open(tmp_dst, "wb") as out_f:
                    out_f.write(r_f.read())
                if os.path.getsize(tmp_dst) > 100:
                    os.replace(tmp_dst, dst)
                    if fname == "enriched_corpus_for_sna.parquet":
                        parquet_ok = True
            except Exception:
                if os.path.exists(tmp_dst):
                    try:
                        os.remove(tmp_dst)
                    except Exception:
                        pass

        # Hanya simpan live_manifest.json bila unduhan Parquet utama sukses!
        if parquet_ok:
            try:
                tmp_m = local_manifest_path + ".dl_tmp"
                with open(tmp_m, "w", encoding="utf-8") as mf:
                    json.dump(remote_manifest, mf, ensure_ascii=False, indent=2)
                os.replace(tmp_m, local_manifest_path)
            except Exception:
                pass

    return os.path.getmtime(PARQUET_PATH) if os.path.exists(PARQUET_PATH) else 0.0


@st.cache_resource(show_spinner=False)
def _load_main_data_cached(file_mtime: float, cache_version: str = CORPUS_CACHE_VERSION):
    if os.path.exists(PARQUET_PATH):
        try:
            df = pd.read_parquet(PARQUET_PATH, engine='pyarrow')
        except Exception:
            df = pd.read_parquet(PARQUET_PATH)
    elif os.path.exists(CSV_PATH):
        df = pd.read_csv(CSV_PATH, low_memory=False)
    else:
        raise FileNotFoundError(f"Data tidak ditemukan di {PARQUET_PATH} atau {CSV_PATH}")

    # Drop heavy unused columns early to minimize memory footprint on Streamlit Cloud
    unused_cols = ['thumbnail', 'duration', 'saves', 'views_text', 'description', 'scraped_at', 'post_type', 'source']
    df.drop(columns=[c for c in unused_cols if c in df.columns], inplace=True, errors='ignore')

    # Standardize textual columns & share string memory between raw_content and cleaned_content
    for col in ['cleaned_content', 'handle', 'url', 'location']:
        if col in df.columns:
            df[col] = df[col].fillna('').astype(str)
    if 'location' in df.columns:
        df['location'] = df['location'].replace({'nan': '', 'None': '', 'none': '', 'NaN': ''})
        df.loc[df['location'].str.strip().str.lower().isin({'locations', 'lokasi', 'explore', 'instagram', 'menteri pu', 'kemenhub', 'dody hanggodo', 'menteri dody'}), 'location'] = ''
    else:
        df['location'] = ''

    if 'cleaned_content' in df.columns:
        if 'raw_content' not in df.columns:
            df['raw_content'] = df['cleaned_content']
        else:
            df['raw_content'] = df['cleaned_content']
    elif 'raw_content' in df.columns:
        df['raw_content'] = df['raw_content'].fillna('').astype(str)

    if 'author' in df.columns:
        df['author'] = df['author'].fillna(df.get('handle', '')).fillna('anonim').astype(str)
        _inv_pat = re.compile(r'[\s\u200b-\u200f\u202a-\u202e\u2060\u3164\u2800\ufeff\u115f\u1160\uffa0\xa0._-]+')
        _empty_auth_mask = df['author'].apply(lambda x: len(_inv_pat.sub('', str(x))) == 0)
        if _empty_auth_mask.any():
            _handles = df.loc[_empty_auth_mask, 'handle'].astype(str) if 'handle' in df.columns else pd.Series('', index=df.index[_empty_auth_mask])
            df.loc[_empty_auth_mask, 'author'] = [
                h.strip() if len(_inv_pat.sub('', str(h))) > 0 and str(h).strip().lower() not in ('nan', 'none') else 'Anonim'
                for h in _handles
            ]

    # Hard relevance guardrail at dashboard load: buang 100% berita kementerian lain / selebriti / pemda murni
    try:
        from tools.relevance_filter import filter_pu_dataframe
        df = filter_pu_dataframe(df)
    except Exception:
        pass

    # Deduplicate normalized URLs without duplicating dataframe memory
    if 'url' in df.columns:
        norm_url = df['url'].str.replace('/photo/', '/video/', regex=False)
        valid_url = norm_url.str.len() > 10
        dup_mask = valid_url & norm_url.duplicated(keep='first')
        if dup_mask.any():
            dup_indices = df.index[dup_mask]
            df.drop(index=dup_indices, inplace=True)
        del norm_url, valid_url, dup_mask

    # Downcast categorical columns to drastically reduce memory on Streamlit Cloud (saves ~40MB)
    if 'platform' in df.columns:
        df['platform'] = df['platform'].fillna('Other').astype(str)
    if 'topic' in df.columns:
        df['topic'] = df['topic'].fillna('Kementerian_PU').astype(str)

    # Clean outlier values (termasuk artefak 500.000 & pengali 1.000x Facebook) and downcast numeric types to int32/int8
    for col in ['likes', 'comments', 'shares', 'reposts', 'views', 'total_engagement', 'reach']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).clip(lower=0, upper=500_000).astype('int32')
        else:
            df[col] = 0

    bad_comm = (df['likes'] < 1000) & (df['comments'] >= 50_000)
    if bad_comm.any():
        df.loc[bad_comm, 'comments'] = 0
    bad_sh = (df['likes'] < 1000) & (df['shares'] >= 50_000)
    if bad_sh.any():
        df.loc[bad_sh, 'shares'] = 0
    if 'platform' in df.columns:
        _is_fb = df['platform'].astype(str).str.lower() == 'facebook'
        if _is_fb.any():
            df.loc[_is_fb & (df['comments'] >= 499_000), 'comments'] = 0
            df.loc[_is_fb & (df['shares'] >= 499_000), 'shares'] = 0
            df.loc[_is_fb & (df['likes'] >= 499_000) & (df['comments'] < 500), 'likes'] = 0
            _c1k = _is_fb & (df['comments'] >= 2000) & ((df['comments'] % 1000) == 0) & (df['likes'] < (df['comments'] // 5))
            if _c1k.any():
                df.loc[_c1k, 'comments'] = (df.loc[_c1k, 'comments'] // 1000).astype('int32')
            _s1k = _is_fb & (df['shares'] >= 2000) & ((df['shares'] % 1000) == 0) & (df['likes'] < (df['shares'] // 5))
            if _s1k.any():
                df.loc[_s1k, 'shares'] = (df.loc[_s1k, 'shares'] // 1000).astype('int32')
            _cs = df['comments'] + df['shares']
            _l1k = _is_fb & (df['likes'] >= 1000) & ((df['likes'] % 1000) == 0) & ((_cs <= 5) | (df['likes'] >= (_cs + 1) * 1500))
            if _l1k.any():
                df.loc[_l1k, 'likes'] = (df.loc[_l1k, 'likes'] // 1000).astype('int32')

    df['total_engagement'] = (df['likes'] + df['comments'] + df['shares'] + df['reposts']).astype('int32')
    df['reach'] = (df['views'] + (df['likes'] * 3) + (df['comments'] * 5) + (df['shares'] * 10) + (df['reposts'] * 10)).astype('int32')

    if 'sentiment_label' in df.columns:
        df['sentiment_label'] = pd.to_numeric(df['sentiment_label'], errors='coerce').fillna(1).astype('int8')
        label_map = {0: 'Negatif', 1: 'Netral', 2: 'Positif'}
        if 'sentiment_name' not in df.columns:
            df['sentiment_name'] = df['sentiment_label'].map(label_map).fillna('Netral')

    if 'date' not in df.columns or df['date'].isna().all():
        df['date'] = pd.to_datetime(df['created_at'].astype(str).str.extract(r'(\d{4}-\d{2}-\d{2})')[0], errors='coerce')
        if df['date'].isna().sum() > 0:
            valid_median = df['date'].dropna().median()
            df['date'] = df['date'].fillna(valid_median)
            
    if 'date_str' not in df.columns:
        df['date_str'] = df['date'].dt.strftime('%Y-%m-%d')
    if 'year_month' not in df.columns:
        df['year_month'] = df['date'].dt.to_period('M').astype(str)

    # Re-apply latest domain sentiment guardrail on historical Negatif rows + collapse-incident false-positives (<0.15s)
    if 'sentiment_name' in df.columns and 'cleaned_content' in df.columns:
        _neg_mask = (df['sentiment_name'] == 'Negatif')
        _collapse_fp_mask = (df['sentiment_name'] != 'Negatif') & df['cleaned_content'].str.contains(
            r'\b(?:ambruk|roboh|runtuh|patah\s+tulang)\b', case=False, regex=True, na=False
        )
        _check_mask = _neg_mask | _collapse_fp_mask
        if _check_mask.any():
            try:
                from src.sentiment_corrector import correct_sentiment, align_emotion_valence_9class
                _chk_idx = df.index[_check_mask]
                _txts = df.loc[_chk_idx, 'cleaned_content'].tolist()
                _cur_sents = df.loc[_chk_idx, 'sentiment_name'].astype(str).tolist()
                _scrs = df.loc[_chk_idx, 'sentiment_score'].tolist() if 'sentiment_score' in df.columns else [0.0] * len(_chk_idx)
                _emos = df.loc[_chk_idx, 'emotion'].astype(str).tolist() if 'emotion' in df.columns else ['Neutral'] * len(_chk_idx)
                _upd_idx, _upd_s, _upd_l, _upd_sc, _upd_e = [], [], [], [], []
                for _i, _t, _cs, _sc, _em in zip(_chk_idx, _txts, _cur_sents, _scrs, _emos):
                    _ns, _nl, _nsc, _ = correct_sentiment(str(_t), _cs, float(_sc or 0.0))
                    if _ns != _cs:
                        _upd_idx.append(_i)
                        _upd_s.append(_ns)
                        _upd_l.append(int(_nl))
                        _upd_sc.append(float(_nsc))
                        _upd_e.append(align_emotion_valence_9class(str(_t), _ns, _em))
                if _upd_idx:
                    df.loc[_upd_idx, 'sentiment_name'] = _upd_s
                    if 'predicted_sentiment' in df.columns:
                        df.loc[_upd_idx, 'predicted_sentiment'] = _upd_s
                    if 'sentiment_label' in df.columns:
                        df.loc[_upd_idx, 'sentiment_label'] = _upd_l
                    if 'sentiment_score' in df.columns:
                        df.loc[_upd_idx, 'sentiment_score'] = _upd_sc
                    if 'emotion' in df.columns:
                        df.loc[_upd_idx, 'emotion'] = _upd_e
                    if 'emotion_9' in df.columns:
                        df.loc[_upd_idx, 'emotion_9'] = _upd_e
            except Exception:
                pass

    # Fail-safe valence alignment: Negative sentiments must never have Joy/Trust/Anticipation
    if 'emotion' in df.columns and 'sentiment_name' in df.columns:
        mismatched = (df['sentiment_name'] == 'Negatif') & (df['emotion'].isin(['Joy', 'Trust', 'Anticipation']))
        if mismatched.any():
            try:
                from src.sentiment_corrector import align_emotion_valence_9class
                df.loc[mismatched, 'emotion'] = [
                    align_emotion_valence_9class(t, s, e)
                    for t, s, e in zip(df.loc[mismatched, 'cleaned_content'], df.loc[mismatched, 'sentiment_name'], df.loc[mismatched, 'emotion'])
                ]
            except Exception:
                pass

    # Detect emotion only if missing (parquet already contains precomputed aligned emotions)
    if 'emotion' not in df.columns:
        df['emotion'] = df['cleaned_content'].apply(detect_emotion)
        try:
            from src.sentiment_corrector import align_emotion_valence_9class
            if 'sentiment_name' in df.columns:
                df['emotion'] = [
                    align_emotion_valence_9class(t, s, e)
                    for t, s, e in zip(df['cleaned_content'], df['sentiment_name'], df['emotion'])
                ]
        except Exception:
            pass

    # Enrich detected_region from native location tag when caption did not mention a region
    if 'location' in df.columns and 'detected_region' in df.columns:
        _has_loc = (df['location'].str.len() > 1) & (df['detected_region'].astype(str) == 'Nasional / Terpusat')
        if _has_loc.any():
            try:
                from src.tab_sentiment_drilldown import extract_affected_region
                df.loc[_has_loc, 'detected_region'] = df.loc[_has_loc, 'location'].map(extract_affected_region)
            except Exception:
                pass

    # Downcast categorical columns to category to save ~200MB RAM on Streamlit Community Cloud
    cat_cols = ['platform', 'topic', 'sentiment_name', 'emotion', 'predicted_sentiment', 'emotion_sentiment']
    for c in cat_cols:
        if c in df.columns:
            df[c] = df[c].fillna('Unknown').astype('category')

    import gc
    gc.collect()

    return df

def load_main_data():
    mtime = _sync_live_data_if_newer()
    if mtime == 0.0:
        target_path = PARQUET_PATH if os.path.exists(PARQUET_PATH) else CSV_PATH
        mtime = os.path.getmtime(target_path) if os.path.exists(target_path) else 0.0
    return _load_main_data_cached(mtime, CORPUS_CACHE_VERSION)

def filter_dataset(df, selected_topic='Semua', selected_platform='Semua', start_date=None, end_date=None):
    mask = None

    if selected_topic and selected_topic != 'Semua':
        m = (df['topic'] == selected_topic)
        mask = m if mask is None else (mask & m)

    if selected_platform and selected_platform != 'Semua':
        m = (df['platform'] == selected_platform)
        mask = m if mask is None else (mask & m)

    if start_date and end_date:
        start_ts = pd.to_datetime(start_date)
        end_ts = pd.to_datetime(end_date) + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
        m = (df['date'] >= start_ts) & (df['date'] <= end_ts)
        mask = m if mask is None else (mask & m)

    if mask is None:
        return df
    return df[mask]


# Cache reload trigger: 2026-11-07 Permanent Alignment 286k Corpus & Emotion-Valence Fix
