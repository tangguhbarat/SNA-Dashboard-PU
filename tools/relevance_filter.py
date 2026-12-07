"""
Strict Relevance Filter for Kementerian Pekerjaan Umum & Menteri PU
===================================================================
Tracked in Git (`main`) so both Ubuntu Server (`server_pipeline/db_store.py`,
`clean_irrelevant_data.py`) and Streamlit Cloud (`src/data_loader.py`) share
the exact same deterministic relevance rules without relying on gitignored files.

Rules:
1. Must explicitly reference Kementerian PU / Menteri PU / Wamen PU / official
   central KemenPU directorates or vertical Balai (BBWS, BWS, BBPJN, BPJN,
   BPPW, BPBPK, BP2JK, BJKW, Ditjen Bina Marga/SDA/Cipta Karya/Bina Konstruksi/DJPI).
2. Rejects other ministries/agencies (Kementerian Hukum, Kemnaker/BSU, Kementan,
   Kemenkeu, Kemenhub, KPK non-PU cases like Bebizie/cukai/minyak/Pemkot, CPNS umum)
   unless Kementerian PU / Menteri PU is also explicitly mentioned.
3. Rejects pure regional Pemda Dinas PU/PUPR/PUTR/DPUPRPKP (Kabupaten/Kota/Provinsi)
   unless central Kementerian PU / Menteri PU / vertical Balai / APBN / IJD is involved.
"""

import re
import pandas as pd

_RE_FOREIGN_SCRIPT = re.compile(
    r"[\u0E00-\u0E7F\u0400-\u04FF\uAC00-\uD7AF\u3040-\u30FF\u4E00-\u9FFF]"
)

_RE_NEWS_INDEX = re.compile(
    r"^(?:nan|none|null)\s*\|\s*(?:kumpulan\s+topik|berita\s+terbaru|berita\s+terkini)|"
    r"^berita\s+(?:terkini\s+harian|terbaru\s+hari\s+ini)\b.*(?:\(\d+\)|\bterbaru\s+hari\s+ini\b)",
    re.I,
)

# 1. Entitas Menteri PU / Wamen PU / Tokoh Pimpinan KemenPU
_RE_MENPU = re.compile(
    r"\b(?:ment(?:eri|ri)[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)\b|"
    r"menpu\b|wamen[\s-]+pu(?:pr)?\b|"
    r"wakil[\s-]+menteri[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)\b|"
    r"pak[\s-]+ment(?:eri|ri)[\s-]+pu(?:pr)?\b)\b|"
    r"#\w*(?:menteripu|menteripekerjaanumum|dodyhanggodo|menpu)\w*|"
    r"\bdod+y[\s-]+hanggodo\b|"
    r"\b(?:ment(?:eri|ri)|pak)[\s-]+dod+y\b|"
    r"\bdiana[\s-]+kusumastuti\b|"
    r"\bbasuki[\s-]+hadimuljono\b|"
    r"\bpak[\s-]+basuki\b.{0,40}\b(?:pu(?:pr)?|pekerjaan[\s-]+umum|menteri|infrastruktur|ikn|bendungan|tol)\b",
    re.I,
)

# 2. Entitas Inti Kementerian PU Pusat & Unit Vertikal Resmi
_RE_KEMENPU = re.compile(
    r"\b(?:kemen[\s-]*pu(?:pr)?\b|"
    r"kement(?:eri|ri)an[\s-]+pekerjaan[\s-]+umum(?:\s+dan\s+perumahan\s+rakyat|\s+republik\s+indonesia|\s+ri)?\b|"
    r"kement(?:eri|ri)an[\s-]+pu(?:pr)?(?:\s+ri)?\b|"
    r"pu[\s-]+ri\b|"
    r"(?:departemen|instansi|lingkungan|pegawai|asn|inspektorat|sekjen|irjen|staf[\s-]+ahli)[\s-]+(?:kement(?:eri|ri)an[\s-]+)?pekerjaan[\s-]+umum\b|"
    r"(?:pegawai|asn|pejabat|inspektorat|kantor)[\s-]+kemen[\s-]*pu(?:pr)?\b|"
    r"politeknik[\s-]+(?:pekerjaan[\s-]+umum|pu)\b|"
    r"bpsdm[\s-]+pu(?:pr)?\b|bapekom[\s-]+pu\b|"
    r"(?:ditjen|direktorat[\s-]+jenderal|dirjen)[\s-]+(?:bina[\s-]+marga|sumber[\s-]+daya[\s-]+air|sda|cipta[\s-]+karya|bina[\s-]+konstruksi|pembiayaan[\s-]+infrastruktur)\b|"
    r"balai[\s-]+(?:besar[\s-]+)?(?:wilayah[\s-]+sungai|pelaksanaan[\s-]+jalan[\s-]+nasional|pelaksanaan[\s-]+jalan|prasarana[\s-]+permukiman[\s-]+wilayah|penataan[\s-]+bangunan|pelaksana[\s-]+pemilihan[\s-]+jasa[\s-]+konstruksi|jasa[\s-]+konstruksi[\s-]+wilayah|teknik[\s-]+(?:bendungan|irigasi|sungai|pantai|sabo|air[\s-]+minum|sanitasi|jalan|jembatan|geoteknik))\b|"
    r"bbws\b|bws[\s-]+(?:sumatera|jawa|kalimantan|sulawesi|papua|bali|nusa|ntb|ntt|maluku|bangka|belitung|kepulauan|ciliwung|citarum|citanduy|cimandiri|cimanuk|cisanggarung|pemali|serayu|bengawan|brantas|mesuji|sekampung|musi|batanghari|indragiri|kampar|rokan|belawan|toba|asahan|pompengan|jeneberang|wallanae|konoweha|muna|palu|poso|limboto|bone|sangihe|talaud|halmahera|ambon|seram|memberamo|sentani|merauke)\b|"
    r"bbpjn\b|bpjn\b|bppw\b|bpbpk\b|bp2jk\b|bjkw\b|"
    r"inpres[\s-]+jalan[\s-]+daerah\b|"
    r"sapta[\s-]+taruna\b)\b|"
    r"pu\.go\.id|"
    r"#(?:sahabatpu|kemenpu|kemenpuri|kementerianpu|kementrianpu|kementerianpekerjaanumum|kementrianpekerjaanumum|kemenpupr|kementrianpupr|bpsdmpu|sigapmembangunnegeri|setiapkitapunyaandil)\b|"
    r"@(?:kementerianpu|kemenpu\w*|pupr_\w+|pu_bm\w*|pu_sda\w*|pu_ciptakarya\w*|pu_djpi\w*|pu_konstruksi\w*|bakom\.ri)\b",
    re.I,
)

# Konteks Hari Bakti PU / Insan PU yang sah (bukan acara internal Dinas Pemda Kabupaten/Kota)
_RE_HARBAK_OR_INSAN_PU = re.compile(
    r"\b(?:insan[\s-]+(?:pekerjaan[\s-]+umum|pu)\b|hari[\s-]+(?:bakti|bhakti)[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)\b|#haribaktipu\w*|#harbhaktipu\w*)",
    re.I,
)

# 3. Indikator Dinas PU Pemda (Kabupaten/Kota/Provinsi)
_RE_DINAS_PEMDA = re.compile(
    r"\b(?:dinas[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?\w*|putr\w*|bina[\s-]+marga|sumber[\s-]+daya[\s-]+air|cipta[\s-]+karya|perumahan)|"
    r"dpupr\w*|dputr\w*|dispupr\w*|dpuprpkp\w*|dpuprkp\w*|dbmpr\w*|dsdabk\w*|"
    r"(?:kadis|kabid|sekretaris|kepala[\s-]+dinas|kepala[\s-]+bidang|pejabat)[\s-]+(?:dinas[\s-]+)?(?:pu(?:pr)?\w*|putr\w*|dpupr\w*|dputr\w*))\b|"
    r"#\w*(?:dpupr|dputr|dispupr)\w*",
    re.I,
)

# Penanda kuat keterlibatan Pemerintah Pusat / Kementerian PU / Balai Vertikal
# (digunakan untuk membedakan kolaborasi Pusat-Daerah vs murni urusan Pemda lokal)
_RE_CENTRAL_ANCHOR = re.compile(
    r"\b(?:kemen[\s-]*pu(?:pr)?\b|"
    r"kement(?:eri|ri)an[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)\b|"
    r"ment(?:eri|ri)[\s-]+(?:pekerjaan[\s-]+umum|pu(?:pr)?)\b|"
    r"menpu\b|wamen[\s-]+pu\b|dod+y[\s-]+hanggodo|diana[\s-]+kusumastuti|basuki[\s-]+hadimuljono|"
    r"(?:ditjen|direktorat[\s-]+jenderal|dirjen)[\s-]+(?:bina[\s-]+marga|sumber[\s-]+daya[\s-]+air|cipta[\s-]+karya|bina[\s-]+konstruksi|pembiayaan[\s-]+infrastruktur)|"
    r"balai[\s-]+(?:besar[\s-]+)?(?:wilayah[\s-]+sungai|pelaksanaan[\s-]+jalan|prasarana[\s-]+permukiman|penataan[\s-]+bangunan|jasa[\s-]+konstruksi)|"
    r"upt[\s-]+kement(?:eri|ri)an[\s-]+pekerjaan[\s-]+umum|"
    r"bbws\b|bbpjn\b|bpjn\b|bppw\b|bpbpk\b|bp2jk\b|bjkw\b|"
    r"apbn\b|inpres[\s-]+jalan[\s-]+daerah|\bijd\b)\b|"
    r"pu\.go\.id",
    re.I,
)

# Akun resmi KemenPU / Balai Vertikal (jika author/handle cocok, relevan)
_RE_OFFICIAL_PU_HANDLE = re.compile(
    r"(?:^|@)(?:kementerianpu|kemenpu\w*|pu_bm\w*|pu_sda\w*|pu_ciptakarya\w*|pu_djpi\w*|pu_konstruksi\w*|pupr_\w*|bbws\w*|bbpjn\w*|bpjn\w*|bppw\w*|bp2jk\w*|bpsdmpu\w*|politeknikpu\w*)\b",
    re.I,
)


def classify_pu_relevance(text: str, author: str = "", handle: str = "", precleaned: bool = False) -> tuple[bool, str | None, str]:
    """
    Menilai apakah sebuah teks benar-benar relevan dengan Kementerian PU / Menteri PU.
    Returns: (is_relevant, resolved_topic_or_None, reason_code)
    """
    raw = str(text or "")
    c = raw.strip() if (precleaned and "\n" not in raw and "  " not in raw) else re.sub(r"\s+", " ", raw).strip()
    if len(c) < 8:
        return False, None, "TEKS_TERLALU_PENDEK"

    if _RE_NEWS_INDEX.search(c):
        return False, None, "HALAMAN_INDEKS_BERITA"

    if len(_RE_FOREIGN_SCRIPT.findall(c)) >= 4 and not _RE_CENTRAL_ANCHOR.search(c):
        return False, None, "AKSARA_ASING_NON_PU"

    auth_comb = f"{author or ''} {handle or ''}".strip()
    is_dinas_author = bool(_RE_DINAS_PEMDA.search(auth_comb))
    is_dinas_text = bool(_RE_DINAS_PEMDA.search(c))

    # Tolak konten murni Dinas PU Pemda (Kabupaten/Kota/Provinsi) kecuali melibatkan KemenPU Pusat / Balai Vertikal / APBN / IJD
    if (is_dinas_author or is_dinas_text) and not _RE_CENTRAL_ANCHOR.search(c):
        return False, None, "DINAS_PEMDA_NON_KEMENPU"

    is_menpu = bool(_RE_MENPU.search(c))
    is_kemenpu = bool(
        _RE_KEMENPU.search(c)
        or _RE_HARBAK_OR_INSAN_PU.search(c)
        or (auth_comb and _RE_OFFICIAL_PU_HANDLE.search(auth_comb))
    )

    if is_menpu:
        return True, "Menteri_PU", "RELEVAN"
    if is_kemenpu:
        return True, "Kementerian_PU", "RELEVAN"

    return False, None, "DI_LUAR_KONTEKS_PU"


def detect_pu_topic(text: str, author: str = "", handle: str = "") -> str | None:
    """Helper drop-in pengganti detect_topic() yang mengembalikan 'Menteri_PU', 'Kementerian_PU', atau None."""
    ok, topic, _ = classify_pu_relevance(text, author=author, handle=handle)
    return topic if ok else None


def filter_pu_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Menyaring DataFrame korpus PU secara cepat & deterministik (dipakai juga saat load dashboard Streamlit)
    agar tidak ada satupun berita kementerian lain / selebriti / pemda murni yang bocor ke visualisasi.
    """
    if df is None or df.empty:
        return df

    txt_col = "cleaned_content" if "cleaned_content" in df.columns else ("raw_content" if "raw_content" in df.columns else None)
    if txt_col is None:
        return df

    texts = df[txt_col].fillna("").astype(str).tolist()
    authors = df["author"].fillna("").astype(str).tolist() if "author" in df.columns else [""] * len(df)
    handles = df["handle"].fillna("").astype(str).tolist() if "handle" in df.columns else [""] * len(df)

    keep_mask = []
    resolved_topics = []
    for t, a, h in zip(texts, authors, handles):
        ok, tp, _ = classify_pu_relevance(t, author=a, handle=h, precleaned=True)
        keep_mask.append(ok)
        resolved_topics.append(tp or "Kementerian_PU")

    if all(keep_mask):
        return df

    keep_s = pd.Series(keep_mask, index=df.index)
    out = df.loc[keep_s].copy()
    if "topic" in out.columns:
        valid_topics = [tp for ok, tp in zip(keep_mask, resolved_topics) if ok]
        out["topic"] = valid_topics
    return out
