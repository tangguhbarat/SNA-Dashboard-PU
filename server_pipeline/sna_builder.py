"""
Multi-Layer SNA Graph Rebuilder (`all_topics`, `kementerian_pu`, `menteri_pu`)
==============================================================================
Rebuilds `.gexf` and `_sna_summary.json` files in `data/` and `sna/output/`
using Layer 1 (@mention edges) + Layer 2 (co-keyword participation edges).
"""

import os
import re
import json
from collections import Counter, defaultdict
import networkx as nx
import pandas as pd

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(ROOT_DIR, "data")
SNA_OUT_DIR = os.path.join(ROOT_DIR, "sna", "output")

MENTION_RE = re.compile(r"@([A-Za-z0-9_.]{2,30})")


def _clean_actor(val: str) -> str:
    s = str(val or "").strip().lstrip("@").lower()
    if not s or s in ("nan", "none", "null", "anonim", "unknown"):
        return ""
    return s[:40]


def _build_single_topic_sna(df_sub: pd.DataFrame, topic_name: str, slug: str) -> dict:
    G = nx.DiGraph()
    node_sents = defaultdict(Counter)
    node_emos = defaultdict(Counter)
    node_plats = defaultdict(Counter)
    node_eng = Counter()
    node_posts = Counter()
    kw_buckets = defaultdict(list)

    for row in df_sub.itertuples(index=False):
        auth = _clean_actor(getattr(row, "handle", "") or getattr(row, "author", ""))
        if not auth:
            continue
        sent = str(getattr(row, "sentiment_name", "Netral") or "Netral")
        emo = str(getattr(row, "emotion", "Neutral") or "Neutral")
        plat = str(getattr(row, "platform", "Other") or "Other")
        eng = int(getattr(row, "total_engagement", 0) or 0)
        txt = str(getattr(row, "cleaned_content", "") or "")
        kw = str(getattr(row, "keyword", "") or "").strip().lower()

        node_sents[auth][sent] += 1
        node_emos[auth][emo] += 1
        node_plats[auth][plat] += 1
        node_eng[auth] += eng
        node_posts[auth] += 1
        G.add_node(auth)

        # Layer 1: Direct @mentions
        for m in MENTION_RE.findall(txt):
            target = _clean_actor(m)
            if target and target != auth:
                node_sents[target][sent] += 1
                node_emos[target][emo] += 1
                if G.has_edge(auth, target):
                    G[auth][target]["weight"] += 2
                else:
                    G.add_edge(auth, target, weight=2, layer="mention", sentiment=sent)

        if kw:
            kw_buckets[(kw, getattr(row, "date_str", ""))].append((auth, eng, sent))

    # Layer 2: Co-keyword daily hub participation (connect top engaged post author as hub)
    for (_, _), participants in kw_buckets.items():
        if len(participants) < 2:
            continue
        participants.sort(key=lambda x: x[1], reverse=True)
        hub_actor = participants[0][0]
        for other_actor, _, s_val in participants[1:8]:
            if other_actor != hub_actor:
                if G.has_edge(other_actor, hub_actor):
                    G[other_actor][hub_actor]["weight"] += 1
                else:
                    G.add_edge(other_actor, hub_actor, weight=1, layer="co_keyword", sentiment=s_val)

    influencers = []
    for n in G.nodes():
        sc = node_sents[n]
        tot_s = sum(sc.values()) or 1
        dom_sent = sc.most_common(1)[0][0] if sc else "Netral"
        dom_emo = node_emos[n].most_common(1)[0][0] if node_emos[n] else "Neutral"
        dom_plat = node_plats[n].most_common(1)[0][0] if node_plats[n] else "Other"
        nss = round(((sc.get("Positif", 0) - sc.get("Negatif", 0)) / tot_s) * 100.0, 2)
        in_deg = int(G.in_degree(n))
        out_deg = int(G.out_degree(n))
        eng_total = int(node_eng[n])
        p_cnt = int(node_posts[n])
        comp_score = round(in_deg * 10.0 + out_deg * 1.5 + (eng_total / 1000.0), 2)

        G.nodes[n]["sentiment"] = dom_sent
        G.nodes[n]["emotion"] = dom_emo
        G.nodes[n]["platform"] = dom_plat
        G.nodes[n]["nss"] = nss
        G.nodes[n]["engagement"] = eng_total

        influencers.append({
            "user": n,
            "in_degree": in_deg,
            "out_degree": out_deg,
            "sentiment": dom_sent,
            "emotion": dom_emo,
            "nss": nss,
            "platform": dom_plat,
            "engagement": eng_total,
            "post_count": p_cnt,
            "composite_score": comp_score,
        })

    influencers.sort(key=lambda x: x["composite_score"], reverse=True)
    top_inf = [{"rank": idx + 1, **item} for idx, item in enumerate(influencers[:25])]

    summary = {
        "topic": topic_name,
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "top_influencers": top_inf,
    }

    for out_d in (DATA_DIR, SNA_OUT_DIR):
        os.makedirs(out_d, exist_ok=True)
        gexf_path = os.path.join(out_d, f"{slug}_sna_by_sentiment.gexf")
        json_path = os.path.join(out_d, f"{slug}_sna_summary.json")
        nx.write_gexf(G, gexf_path)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)

    return summary


def rebuild_all_sna_graphs(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {}
    results = {}
    results["All_Topics"] = _build_single_topic_sna(df, "All_Topics", "all_topics")
    for t_name, slug in [("Kementerian_PU", "kementerian_pu"), ("Menteri_PU", "menteri_pu")]:
        sub = df[df["topic"] == t_name]
        if not sub.empty:
            results[t_name] = _build_single_topic_sna(sub, t_name, slug)
    return results
