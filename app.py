import streamlit as st
import googleapiclient.discovery
import pandas as pd
from datetime import datetime, timedelta
import re

# ページの設定（タイトルやアイコン）
st.set_page_config(
    page_title="YouTubeお宝発掘ツール",
    page_icon="⚾",
    layout="wide"
)

# タイトル表示
st.title("⚾ YouTubeお宝発掘ツール")
st.caption("再生数が伸びているのに、ライバルが弱い「お宝動画」をリサーチします。")

# --- サイドバー（設定画面） ---
with st.sidebar:
    st.header("設定")
    # APIキー入力欄（パスワード形式で隠す）
    api_key = st.text_input("APIキーを入力", type="password")
    
    st.divider()
    
    # 検索条件
    query = st.text_input("検索キーワード", value="大谷翔平 海外の反応")
    days = st.slider("検索期間（過去何日？）", 1, 365, 90)
    min_duration = st.slider("動画の長さ（秒以上）", 0, 300, 61, help="61秒以上にするとショート動画を除外できます")
    max_results = st.number_input("取得件数", 10, 100, 50)
    
    search_btn = st.button("リサーチ開始", type="primary")

# --- 関数定義エリア ---
def parse_duration(duration_str):
    match = re.match(r'PT(\d+H)?(\d+M)?(\d+S)?', duration_str)
    if not match: return 0
    hours = int(match.group(1)[:-1]) if match.group(1) else 0
    minutes = int(match.group(2)[:-1]) if match.group(2) else 0
    seconds = int(match.group(3)[:-1]) if match.group(3) else 0
    return hours * 3600 + minutes * 60 + seconds

def get_data():
    youtube = googleapiclient.discovery.build("youtube", "v3", developerKey=api_key)
    
    # 検索設定
    published_after = (datetime.utcnow() - timedelta(days=days)).isoformat("T") + "Z"
    
    # 1. 検索実行
    search_response = youtube.search().list(
        q=query, part="id,snippet", maxResults=max_results * 2,
        order="viewCount", type="video", publishedAfter=published_after, regionCode="JP"
    ).execute()

    video_ids = [item['id']['videoId'] for item in search_response['items']]
    if not video_ids: return None

    # 2. 詳細データ取得
    stats_response = youtube.videos().list(
        id=','.join(video_ids), part="statistics,snippet,contentDetails"
    ).execute()

    # 3. チャンネル情報取得
    channel_ids = list(set([item['snippet']['channelId'] for item in stats_response['items']]))
    channel_stats_map = {}
    
    for i in range(0, len(channel_ids), 50):
        res = youtube.channels().list(
            id=','.join(channel_ids[i:i+50]), part="statistics"
        ).execute()
        for item in res['items']:
            subs = item['statistics'].get('subscriberCount', 0)
            channel_stats_map[item['id']] = 0 if item['statistics']['hiddenSubscriberCount'] else int(subs)

    # 4. データ整形
    data = []
    for item in stats_response['items']:
        # 長さチェック
        sec = parse_duration(item['contentDetails']['duration'])
        if sec < min_duration: continue

        # データ抽出
        stats = item['statistics']
        view_count = int(stats.get('viewCount', 0))
        ch_id = item['snippet']['channelId']
        sub_count = channel_stats_map.get(ch_id, 0)
        
        # お宝スコア
        score = round(view_count / sub_count, 2) if sub_count > 0 else 0
        
        # URL
        vid_url = f"https://www.youtube.com/watch?v={item['id']}"
        img_url = item["snippet"]["thumbnails"]["medium"]["url"]

        data.append({
            "サムネ": img_url,
            "タイトル": item['snippet']['title'],
            "URL": vid_url,
            "再生数": view_count,
            "登録者": sub_count,
            "お宝スコア": score,
            "投稿日": item['snippet']['publishedAt'][:10],
            "Ch名": item['snippet']['channelTitle']
        })
        
        if len(data) >= max_results: break
    
    return pd.DataFrame(data)

# --- メイン処理 ---
if search_btn:
    if not api_key:
        st.error("APIキーを入力してください！")
    else:
        with st.spinner('YouTubeからデータを収集中...'):
            try:
                df = get_data()
                if df is not None and not df.empty:
                    df = df.sort_values("お宝スコア", ascending=False)
                    
                    st.success(f"{len(df)}件の動画が見つかりました！")
                    
                    # データフレーム表示（画像やリンクを有効化）
                    st.dataframe(
                        df,
                        column_config={
                            "サムネ": st.column_config.ImageColumn("サムネ", width=120),
                            "URL": st.column_config.LinkColumn("動画リンク"),
                            "お宝スコア": st.column_config.NumberColumn("お宝スコア", format="%.2f ⭐"),
                            "再生数": st.column_config.NumberColumn("再生数", format="%d回"),
                        },
                        hide_index=True,
                        use_container_width=True
                    )
                else:
                    st.warning("条件に合う動画が見つかりませんでした。")
            except Exception as e:
                st.error(f"エラーが発生しました: {e}")
