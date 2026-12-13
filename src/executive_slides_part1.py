# Intelligence Platform Slides Part 1 (Slides 11 - 15)
import os
import re
# pyrefly: ignore[missing-import]
import streamlit as st
import pandas as pd
import networkx as nx
# pyrefly: ignore[missing-import]
import plotly.graph_objects as go
# pyrefly: ignore[missing-import]
import streamlit.components.v1 as components_v1
from src.sna_engine import build_sna_network, generate_pyvis_html, get_network_metrics
from src.clean_header_footer import render_slide_header, render_slide_footer, _chart_layout, render_html, fmt_val
from src.icons import get_platform_icon

# SLIDE 11: VOLUME, USER, ENGAGEMENT, REACH
def render_slide_volume_user_engagement_reach(df, selected_topic='Kementerian_PU', topic_label=None, date_str='13 Aug 2026 - 14 Sept 2026', **kwargs):
    if topic_label is None: topic_label = selected_topic
    if selected_topic is None: selected_topic = topic_label
    render_slide_header("VOLUME, USER, ENGAGEMENT, REACH", f"{topic_label} • All Sources • {date_str}")
    
    v_total = len(df)
    u_total = df['author'].nunique() if v_total > 0 else 0
    e_total = int(df['total_engagement'].sum()) if 'total_engagement' in df.columns and v_total > 0 else 0
    r_total = int(df['reach'].sum()) if 'reach' in df.columns and v_total > 0 else 0

    v_str, u_str, e_str, r_str = fmt_val(v_total), fmt_val(u_total), fmt_val(e_total), fmt_val(r_total)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
<div style="font-size:11px; font-weight:700; color:#64748B; letter-spacing:0.5px;">TOTAL MENTIONS</div>
<div style="font-size:32px; font-weight:800; color:#0F172A; margin:4px 0;">{v_str}</div>
<div style="font-size:12px; color:#64748B;"><strong>{v_total:,}</strong> Sebutan Riil <span style="color:#10B981; font-weight:700;">(100%)</span></div>
</div>""")
    with c2:
        render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
<div style="font-size:11px; font-weight:700; color:#64748B; letter-spacing:0.5px;">TOTAL USERS</div>
<div style="font-size:32px; font-weight:800; color:#0F172A; margin:4px 0;">{u_str}</div>
<div style="font-size:12px; color:#64748B;"><strong>{u_total:,}</strong> Penulis Unik <span style="color:#10B981; font-weight:700;">({round(u_total/v_total*100) if v_total else 0}% Rasio)</span></div>
</div>""")
    with c3:
        render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
<div style="font-size:11px; font-weight:700; color:#64748B; letter-spacing:0.5px;">TOTAL ENGAGEMENTS</div>
<div style="font-size:32px; font-weight:800; color:#0F172A; margin:4px 0;">{e_str}</div>
<div style="font-size:12px; color:#64748B;">Total Interaksi Publik</div>
</div>""")
    with c4:
        render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
<div style="font-size:11px; font-weight:700; color:#64748B; letter-spacing:0.5px;">TOTAL REACH</div>
<div style="font-size:32px; font-weight:800; color:#0F172A; margin:4px 0;">{r_str}</div>
<div style="font-size:12px; color:#64748B;">Potensi Jangkauan Netizen</div>
</div>""")

    st.write("")
    col_left, col_right = st.columns(2)
    with col_left:
        with st.container(border=True):
            render_html(f"""<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:2px;">
<span style="font-size:13px; font-weight:700; color:#0F172A; text-transform:uppercase;">MENTION TREND</span>
<span style="font-size:11.5px; color:#94A3B8; font-weight:600;">Tren Lintas Waktu</span>
</div>
<div style="font-size:10.5px; color:#64748B; margin-bottom:10px;">{topic_label} &bull; All Sources &bull; {date_str}</div>""")
            daily = df.groupby('date_str').size().reset_index(name='count').sort_values('date_str').tail(30)
            fig_trend = go.Figure()
            fig_trend.add_trace(go.Scatter(
                x=daily['date_str'], y=daily['count'],
                mode='lines', line=dict(color='#F97316', width=2.5, shape='spline'),
                fill='tozeroy', fillcolor='rgba(249, 115, 22, 0.12)', name='Mentions'
            ))
            if not daily.empty:
                max_row = daily.loc[daily['count'].idxmax()]
                fig_trend.add_annotation(
                    x=max_row['date_str'], y=max_row['count'], text=f"{max_row['count']:,}",
                    showarrow=True, arrowhead=2, arrowcolor='#F97316', font=dict(size=11, color='#EA580C')
                )
            fig_trend.update_layout(**_chart_layout(height=265))
            st.plotly_chart(fig_trend, use_container_width=True)

    with col_right:
        with st.container(border=True):
            plat_eng = df.groupby('platform')['total_engagement'].sum()
            total_p_eng = plat_eng.sum() if plat_eng.sum() > 0 else 1
            max_p_eng = plat_eng.max() if not plat_eng.empty and plat_eng.max() > 0 else 1
            
            order_meta = [
                ('TikTok', '#111827'),
                ('Threads', '#4B5563'),
                ('YouTube', '#FF0000'),
                ('Twitter', '#1D9BF0'),
                ('Instagram', '#E1306C'),
                ('Facebook', '#1877F2'),
                ('News', '#0284C7')
            ]
            
            items = []
            for plat, col in order_meta:
                val = int(plat_eng.get(plat, 0))
                raw_pct = ((val / total_p_eng) * 100.0) if total_p_eng > 0 else 0.0
                pct_str = "&lt;1%" if (val > 0 and raw_pct < 1.0) else f"{round(raw_pct)}%"
                rel_w = max(4, round((val / max_p_eng) * 100)) if val > 0 else 0
                icon_svg = get_platform_icon(plat, size=15, custom_color=col)
                items.append(
                    f'<div style="display:flex; align-items:center; margin-bottom:10px;">'
                    f'<div style="width:110px; font-size:12px; font-weight:600; color:#334155; display:flex; align-items:center; gap:7px;">'
                    f'<span>{icon_svg}</span> <span>{plat}</span>'
                    f'</div>'
                    f'<div style="flex:1; background:#F1F5F9; height:12px; border-radius:6px; overflow:hidden; margin:0 12px;">'
                    f'<div style="background:{col}; width:{rel_w}%; height:100%; border-radius:6px; transition:width 0.3s ease;"></div>'
                    f'</div>'
                    f'<div style="width:105px; text-align:right; font-size:11.5px; font-weight:700; color:#0F172A;">'
                    f'{pct_str} <span style="font-size:10.5px; font-weight:500; color:#64748B;">({fmt_val(val)})</span>'
                    f'</div>'
                    f'</div>'
                )
            unified_card_html = f"""<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:2px;">
<span style="font-size:13px; font-weight:700; color:#0F172A; text-transform:uppercase;">ENGAGEMENT BY CHANNEL</span>
<span style="font-size:11.5px; color:#94A3B8; font-weight:600;">Pangsa Interaksi Riil</span>
</div>
<div style="font-size:10.5px; color:#64748B; margin-bottom:14px;">{topic_label} &bull; All Sources &bull; {date_str}</div>
{''.join(items)}"""
            render_html(unified_card_html)

    top_channel = plat_eng.idxmax() if not plat_eng.empty else "TikTok"
    top_channel_pct = round((plat_eng.max() / total_p_eng) * 100) if total_p_eng > 0 else 0
    render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:18px 24px; margin-top:16px;">
<ul style="margin:0; padding-left:20px; font-size:13px; line-height:1.7; color:#1E293B;">
<li style="margin-bottom:6px;">
<b>Platform Interaksi Tertinggi</b>: Platform <b>{top_channel}</b> memimpin total interaksi publik dengan pangsa <b>{top_channel_pct}%</b> dari seluruh interaksi di korpus {topic_label}.
</li>
<li>
<b>Aktivitas Komunitas Organik</b>: Total <b>{u_total:,}</b> penulis unik berpartisipasi dengan <b>{v_total:,}</b> mention, membuktikan partisipasi aktif publik terhadap pemantauan kebijakan ini.
</li>
</ul>
</div>""")
    render_slide_footer()


# SLIDE 12: MENTIONS TREND BY CHANNEL
def render_slide_mentions_trend_channel(df, selected_topic='Kementerian_PU', topic_label=None, date_str='13 Aug 2026 - 14 Sept 2026', **kwargs):
    if topic_label is None: topic_label = selected_topic
    if selected_topic is None: selected_topic = topic_label
    render_slide_header("MENTIONS TREND BY CHANNEL", f"{topic_label} • All Sources • {date_str}")
    
    daily_plat = df.groupby(['date_str', 'platform']).size().unstack(fill_value=0).reset_index().tail(30)
    fig = go.Figure()
    plat_colors = {
        'Twitter': '#1D9BF0', 'TikTok': '#111827', 'Instagram': '#E1306C',
        'YouTube': '#FF0000', 'Threads': '#4B5563', 'Facebook': '#1877F2', 'News': '#0284C7'
    }
    for p, c in plat_colors.items():
        if p in daily_plat.columns:
            fig.add_trace(go.Scatter(
                x=daily_plat['date_str'].astype(str), y=daily_plat[p],
                name=p, mode='lines+markers', line=dict(color=c, width=2, shape='spline'), marker=dict(size=5)
            ))
    fig.update_layout(**_chart_layout(height=360))
    fig.update_xaxes(type='category', title="Tanggal")
    with st.container(border=True):
        st.plotly_chart(fig, use_container_width=True)
    
    top_plat_name = df['platform'].value_counts().index[0] if not df.empty else "Twitter"
    render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px 22px; margin-top:14px;">
<div style="font-size:12.5px; color:#334155; line-height:1.6;">
Berdasarkan data riil, platform <strong>{top_plat_name}</strong> secara konsisten mencatatkan frekuensi publikasi terbanyak dalam kurun waktu pemantauan, disusul video di TikTok dan artikel legitimasi di Portal Berita Daring.
</div>
</div>""")
    render_slide_footer()


# SLIDE 13: MENTIONS TREND BY SENTIMENT
def render_slide_mentions_trend_sentiment(df, selected_topic='Kementerian_PU', topic_label=None, date_str='13 Aug 2026 - 14 Sept 2026', **kwargs):
    if topic_label is None: topic_label = selected_topic
    if selected_topic is None: selected_topic = topic_label
    render_slide_header("MENTIONS TREND BY SENTIMENT", f"{topic_label} • All Sources • {date_str}")
    
    daily_sent = df.groupby(['date_str', 'sentiment_name']).size().unstack(fill_value=0).reset_index().tail(30)
    fig = go.Figure()
    s_colors = {'Positif': '#10B981', 'Netral': '#94A3B8', 'Negatif': '#EF4444'}
    for s_name, c in s_colors.items():
        if s_name in daily_sent.columns:
            fig.add_trace(go.Scatter(
                x=daily_sent['date_str'].astype(str), y=daily_sent[s_name],
                name=s_name, mode='lines+markers', line=dict(color=c, width=2.2, shape='spline'),
                stackgroup='one', marker=dict(size=4)
            ))
    fig.update_layout(**_chart_layout(height=360))
    fig.update_xaxes(type='category', title="Tanggal")
    with st.container(border=True):
        st.plotly_chart(fig, use_container_width=True)
    
    # Drill-down Interaktif: Pilih Tanggal & Sentimen -> Tampilkan Postingan
    valid_dates = df['date_str'].dropna().unique().tolist() if 'date_str' in df.columns else []
    valid_dates = sorted([d for d in valid_dates if str(d).strip() != '' and str(d) != 'nan'])
    if valid_dates:
        st.markdown("<div style='margin-top:10px;'></div>", unsafe_allow_html=True)
        with st.expander("🔍 **Eksplorasi Postingan per Tanggal & Sentimen (Klik untuk Buka/Tutup)**", expanded=True):
            c_d1, c_d2 = st.columns([1.5, 2.5])
            with c_d1:
                sel_date = st.selectbox("📅 Pilih Tanggal:", valid_dates, index=len(valid_dates)-1, key="slide_trend_sel_date")
            with c_d2:
                sel_sent = st.radio("🏷️ Filter Sentimen:", ["🔴 Negatif", "⚪ Netral", "🟢 Positif", "Semua"], index=0, horizontal=True, key="slide_trend_sel_sent")
            
            s_map = {"🔴 Negatif": "Negatif", "⚪ Netral": "Netral", "🟢 Positif": "Positif"}
            target_sent = s_map.get(sel_sent, None)
            
            df_show = df[df['date_str'] == sel_date]
            if target_sent:
                df_show = df_show[df_show['sentiment_name'] == target_sent]
            
            s_theme = "#EF4444" if target_sent == "Negatif" else ("#10B981" if target_sent == "Positif" else "#0F2942")
            s_bg = "#FEF2F2" if target_sent == "Negatif" else ("#ECFDF5" if target_sent == "Positif" else "#F8FAFC")
            s_lbl = target_sent if target_sent else "Semua Sentimen"
            
            st.markdown(f"""
            <div style="background:{s_bg}; border-left:3px solid {s_theme}; padding:7px 12px; border-radius:4px; font-size:11.5px; margin:8px 0 14px 0;">
                <span style="font-weight:700; color:{s_theme};">Hasil Filter Tanggal {sel_date} &bull; {s_lbl}:</span>
                <span style="color:#475569; margin-left:6px;">Ditemukan {len(df_show):,} postingan.</span>
            </div>
            """, unsafe_allow_html=True)

            if df_show.empty:
                st.info(f"Tidak ada postingan dengan sentimen {s_lbl} pada tanggal {sel_date}.")
            else:
                sort_col = 'total_engagement' if 'total_engagement' in df_show.columns else 'likes'
                top_posts = df_show.sort_values(by=sort_col, ascending=False).head(9)

                cols_grid = st.columns(3)
                for idx, (_, r) in enumerate(top_posts.iterrows()):
                    col_target = cols_grid[idx % 3]
                    with col_target:
                        author = str(r.get('author', 'Anonim')).strip()[:20]
                        platform = str(r.get('platform', 'Web'))
                        txt = str(r.get('raw_content', r.get('cleaned_content', ''))).strip().replace('\n', ' ')
                        snip = (txt[:150] + "...") if len(txt) > 150 else txt
                        sent_name = str(r.get('sentiment_name', 'Netral'))
                        sc = "#10B981" if sent_name == "Positif" else ("#EF4444" if sent_name == "Negatif" else "#64748B")
                        sbg = "#ECFDF5" if sent_name == "Positif" else ("#FEF2F2" if sent_name == "Negatif" else "#F8FAFC")
                        likes = int(r.get('likes', 0) if pd.notna(r.get('likes')) else 0)
                        shares = int(r.get('shares', 0) if pd.notna(r.get('shares')) else 0)
                        url = str(r.get('url', '')).strip()
                        url_btn = f"<a href='{url}' target='_blank' style='color:#2563EB; font-weight:700; text-decoration:none; font-size:10px; background:#EFF6FF; padding:2px 6px; border-radius:4px;'>Buka ↗</a>" if url and url.startswith("http") else ""

                        st.markdown(f"""
                        <div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:12px; margin-bottom:12px; min-height:190px; display:flex; flex-direction:column; justify-content:space-between; box-shadow:0 1px 2px rgba(0,0,0,0.02);">
                            <div>
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                                    <div style="font-size:11px; font-weight:700; color:#0F2942;">{author} <span style="color:#94A3B8; font-weight:400; font-size:9.5px;">({platform})</span></div>
                                    <span style="font-size:9.5px; font-weight:800; color:{sc}; background:{sbg}; padding:1.5px 6px; border-radius:4px; border:1px solid {sc}30;">{sent_name}</span>
                                </div>
                                <div style="font-size:11px; color:#334155; line-height:1.45; margin-bottom:8px;">
                                    "{snip}"
                                </div>
                            </div>
                            <div style="border-top:1px solid #F1F5F9; padding-top:6px; display:flex; justify-content:space-between; align-items:center; font-size:9.5px; color:#64748B;">
                                <span>❤️ {likes:,} &bull; 🔁 {shares:,}</span>
                                {url_btn}
                            </div>
                        </div>
                        """, unsafe_allow_html=True)
    
    s_counts = df['sentiment_name'].value_counts()
    dominant_sent = s_counts.index[0] if not s_counts.empty else "Positif"
    render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px 22px; margin-top:14px;">
<div style="font-size:12.5px; color:#334155; line-height:1.6;">
Tren sentimen terklasifikasi oleh model <strong>IndoBERT Sentimen V2 (Akurasi 91.33%, Macro F1 91.37%)</strong> menunjukkan dominasi sentimen <strong>{dominant_sent}</strong> ({s_counts.get(dominant_sent, 0):,} mention), mengonfirmasi respon publik terhadap keberlanjutan program menuju 2029.
</div>
</div>""")
    render_slide_footer()


# SLIDE 14: MENTIONS TREND BY EMOTIONS
def render_slide_mentions_trend_emotions(df, selected_topic='Kementerian_PU', topic_label=None, date_str='13 Aug 2026 - 14 Sept 2026', **kwargs):
    if topic_label is None: topic_label = selected_topic
    if selected_topic is None: selected_topic = topic_label
    render_slide_header("MENTIONS TREND BY EMOTIONS", f"{topic_label} • All Sources • {date_str}")
    
    plutchik_map = {
        'Joy': '#F59E0B', 'Trust': '#10B981', 'Anticipation': '#8B5CF6', 'Surprise': '#EC4899',
        'Sadness': '#64748B', 'Fear': '#6366F1', 'Disgust': '#14B8A6', 'Anger': '#EF4444'
    }
    daily_emo = df.groupby(['date_str', 'emotion']).size().unstack(fill_value=0).reset_index().tail(30)
    fig = go.Figure()
    for emo_name, color in plutchik_map.items():
        if emo_name in daily_emo.columns:
            fig.add_trace(go.Scatter(
                x=daily_emo['date_str'].astype(str), y=daily_emo[emo_name],
                name=emo_name, mode='lines+markers', line=dict(color=color, width=2.2, shape='spline'), marker=dict(size=5)
            ))
    fig.update_layout(**_chart_layout(height=360))
    fig.update_xaxes(type='category', title="Tanggal")
    with st.container(border=True):
        st.plotly_chart(fig, use_container_width=True)
    
    df_emo_aff = df[~df['emotion'].str.lower().isin(['neutral', 'netral', 'informatif', 'informational'])] if 'emotion' in df.columns else df
    emo_counts = df_emo_aff['emotion'].value_counts() if not df_emo_aff.empty else (df['emotion'].value_counts() if 'emotion' in df.columns else pd.Series())
    top_emo = emo_counts.index[0] if not emo_counts.empty else "Joy"
    render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:16px 22px; margin-top:14px;">
<div style="font-size:12.5px; color:#334155; line-height:1.6;">
Dimensi emosi Plutchik mencatat emosi <strong>{top_emo}</strong> ({emo_counts.get(top_emo, 0):,} data) sebagai respon emosional tertinggi di kalangan netizen terhadap dinamika isu {topic_label}.
</div>
</div>""")
    render_slide_footer()


# SLIDE 15: SNA BY SENTIMENT
def render_slide_sna_by_sentiment(df, selected_topic='Kementerian_PU', topic_label=None, date_str='13 Aug 2026 - 14 Sept 2026', **kwargs):
    if topic_label is None: topic_label = selected_topic
    if selected_topic is None: selected_topic = topic_label
    render_slide_header("SNA BY SENTIMENT", f"Social Network Analysis • Polarisasi Sentimen • {topic_label} • {date_str}")
    
    col_graph, col_sidebar = st.columns([2.7, 1.3])
    
    G = build_sna_network(df, max_nodes=70, topic_filter=topic_label, mode='sentiment')
    
    with col_graph:
        import re as _re
        from collections import Counter as _Counter
        from src.data_loader import ALL_STOPWORDS as _ALL_SW, clean_pu_entities as _clean_pu

        def _top_kws_slice(sub_df, n=4):
            if sub_df is None or sub_df.empty:
                return []
            col_txt = 'cleaned_content' if 'cleaned_content' in sub_df.columns else ('raw_content' if 'raw_content' in sub_df.columns else None)
            if not col_txt:
                return []
            noise_w = {'yang', 'dan', 'di', 'ini', 'ke', 'dari', 'untuk', 'pada', 'adalah', 'itu', 'dengan', 'ada', 'akan', 'juga', 'sudah', 'oleh', 'dalam', 'karena', 'saat', 'para', 'agar', 'kita', 'kami', 'saya', 'tidak', 'tahun', 'hari', 'bulan', 'indonesia', 'lebih', 'tentang', 'seperti', 'secara', 'terhadap', 'hingga', 'sebagai', 'dilakukan', 'merupakan', 'terkait', 'kementerian', 'menteri', 'pekerjaan', 'umum', 'kemenpu', 'kementerianpu'}
            cnt = _Counter()
            for t in sub_df[col_txt].dropna().head(1500):
                t_no_url = _re.sub(r'https?://\S+|www\.\S+', ' ', str(t).lower())
                tc = _clean_pu(t_no_url)
                for m in _re.findall(r'@[a-z0-9_.]{2,30}|#[a-z0-9_]{3,28}|\b[a-z]{4,18}\b', tc):
                    w = m.rstrip('.')
                    if len(w.lstrip('#@')) >= 3 and w.lstrip('#@') not in _ALL_SW and w.lstrip('#@') not in noise_w:
                        cnt[w] += 1
            return [w for w, _ in cnt.most_common(n)]

        def _fmt_kws(kws):
            return ", ".join(f"<strong>{w}</strong>" for w in kws) if kws else "-"

        all_kws = _top_kws_slice(df, 4)
        top_all_plat = df['platform'].value_counts().index[0] if ('platform' in df.columns and not df.empty) else "-"
        c1_desc = (
            f"Menghimpun <strong>{len(df):,}</strong> percakapan lintas kanal (terbanyak di <strong>{top_all_plat}</strong>) dengan kata kunci paling sering dibahas: {_fmt_kws(all_kws)}."
            if not df.empty else "Belum ada percakapan pada rentang filter aktif."
        )

        df_pos_cl = df[df['sentiment_name'] == 'Positif'] if 'sentiment_name' in df.columns else df.head(0)
        pos_kws = _top_kws_slice(df_pos_cl, 4)
        pos_top_plat = df_pos_cl['platform'].value_counts().index[0] if ('platform' in df_pos_cl.columns and not df_pos_cl.empty) else "-"
        c2_desc = (
            f"Tercatat <strong>{len(df_pos_cl):,}</strong> unggahan positif (terbanyak di <strong>{pos_top_plat}</strong>) yang mengangkat topik: {_fmt_kws(pos_kws)}."
            if not df_pos_cl.empty else "Tidak ada unggahan bersentimen positif pada rentang filter aktif."
        )

        df_news_cl = df[df['platform'] == 'News'] if 'platform' in df.columns else df.head(0)
        news_kws = _top_kws_slice(df_news_cl, 3)
        top_media = ", ".join(df_news_cl['author'].dropna().astype(str).value_counts().head(3).index.tolist()) if ('author' in df_news_cl.columns and not df_news_cl.empty) else "-"
        c3_desc = (
            f"Terekam <strong>{len(df_news_cl):,}</strong> artikel media daring (teraktif: <strong>{top_media}</strong>) dengan fokus liputan: {_fmt_kws(news_kws)}."
            if not df_news_cl.empty else "Tidak ada artikel media daring (News) pada rentang filter aktif."
        )

        df_neg_cl = df[df['sentiment_name'] == 'Negatif'] if 'sentiment_name' in df.columns else df.head(0)
        neg_kws = _top_kws_slice(df_neg_cl, 4)
        neg_top_plat = df_neg_cl['platform'].value_counts().index[0] if ('platform' in df_neg_cl.columns and not df_neg_cl.empty) else "-"
        c4_desc = (
            f"Terdeteksi <strong>{len(df_neg_cl):,}</strong> sorotan kritis (terbanyak di <strong>{neg_top_plat}</strong>) yang berpusat pada istilah: {_fmt_kws(neg_kws)}."
            if not df_neg_cl.empty else "Tidak terdeteksi unggahan negatif pada rentang filter aktif."
        )

        render_html(f"""<div style="display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:12px;">
<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:12px 14px;">
<div style="font-size:12px; font-weight:800; color:#1E3A8A; margin-bottom:4px;">KLASTER PUBLIK UMUM</div>
<div style="font-size:11.5px; color:#334155; line-height:1.5;">{c1_desc}</div>
</div>
<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:12px 14px;">
<div style="font-size:12px; font-weight:800; color:#047857; margin-bottom:4px;">KLASTER PEMERINTAH & PENDUKUNG</div>
<div style="font-size:11.5px; color:#334155; line-height:1.5;">{c2_desc}</div>
</div>
<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:12px 14px;">
<div style="font-size:12px; font-weight:800; color:#475569; margin-bottom:4px;">KLASTER MEDIA MASSA</div>
<div style="font-size:11.5px; color:#334155; line-height:1.5;">{c3_desc}</div>
</div>
<div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:12px 14px;">
<div style="font-size:12px; font-weight:800; color:#B91C1C; margin-bottom:4px;">KLASTER MASYARAKAT KRITIS</div>
<div style="font-size:11.5px; color:#334155; line-height:1.5;">{c4_desc}</div>
</div>
</div>""")
        
        html_graph = generate_pyvis_html(G, height="500px", mode='sentiment')
        components_v1.html(html_graph, height=510, scrolling=False)

    with col_sidebar:
        # Dynamically calculated SNA metrics from real data
        all_mentions = len(df)
        all_users = df['author'].nunique()
        nodes_cnt = len(G.nodes())
        edges_cnt = len(G.edges())
        density = round(nx.density(G) * 100, 2) if nodes_cnt > 1 else 0.1
        degrees = [d for n, d in G.degree()]
        avg_deg = round(sum(degrees) / len(degrees), 1) if degrees else 0.0

        s_counts = df['sentiment_name'].value_counts()
        pos_p = round((s_counts.get('Positif', 0) / all_mentions) * 100) if all_mentions else 0
        neu_p = round((s_counts.get('Netral', 0) / all_mentions) * 100) if all_mentions else 0
        neg_p = round((s_counts.get('Negatif', 0) / all_mentions) * 100) if all_mentions else 0

        # Top actual nodes from df
        top_authors = df['author'].value_counts().head(10)
        node_rows = []
        for author, count in top_authors.items():
            clean_a = f"@{str(author).strip().lstrip('@')}"
            node_rows.append(f'<div style="display:flex; justify-content:space-between; margin-bottom:4px;"><span style="color:#1D9BF0; font-weight:600;">{clean_a[:18]}</span> <b style="color:#0F172A;">{count:,}</b></div>')
        nodes_list_html = "".join(node_rows)

        render_html(f"""<div style="background:#FFFFFF; border:1px solid #E2E8F0; border-radius:8px; padding:14px;">
<div style="font-size:13px; font-weight:800; color:#0F172A; border-bottom:1px solid #F1F5F9; padding-bottom:6px; margin-bottom:10px;">PROFIL JARINGAN SNA</div>
<div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:16px;">
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Total Mentions</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{all_mentions:,}</div>
</div>
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Total Users</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{all_users:,}</div>
</div>
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Nodes Graf</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{nodes_cnt}</div>
</div>
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Edges Relasi</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{edges_cnt}</div>
</div>
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Densitas Jaringan</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{density}%</div>
</div>
<div style="background:#F8FAFC; padding:8px; border-radius:6px; border:1px solid #E2E8F0;">
<div style="font-size:9.5px; color:#64748B;">Avg Degree</div>
<div style="font-size:15px; font-weight:800; color:#0F172A;">{avg_deg}</div>
</div>
</div>
<div style="font-size:11px; font-weight:700; color:#64748B; margin-bottom:6px;">DISTRIBUSI SENTIMEN DATA</div>
<div style="margin-bottom:16px;">
<div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:2px;">
<span style="color:#10B981; font-weight:600;">Positif</span><span style="font-weight:700;">{pos_p}%</span>
</div>
<div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden; margin-bottom:6px;">
<div style="background:#10B981; width:{pos_p}%; height:100%;"></div>
</div>
<div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:2px;">
<span style="color:#64748B; font-weight:600;">Netral</span><span style="font-weight:700;">{neu_p}%</span>
</div>
<div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden; margin-bottom:6px;">
<div style="background:#64748B; width:{neu_p}%; height:100%;"></div>
</div>
<div style="display:flex; justify-content:space-between; font-size:11px; margin-bottom:2px;">
<span style="color:#EF4444; font-weight:600;">Negatif</span><span style="font-weight:700;">{neg_p}%</span>
</div>
<div style="background:#E2E8F0; height:6px; border-radius:3px; overflow:hidden;">
<div style="background:#EF4444; width:{neg_p}%; height:100%;"></div>
</div>
</div>
<div style="font-size:11px; font-weight:700; color:#64748B; margin-bottom:6px;">TOP AKTOR CENTRALITY</div>
<div style="max-height:180px; overflow-y:auto; font-size:11px; line-height:1.6;">
{nodes_list_html}
</div>
</div>""")
        
    render_slide_footer()
