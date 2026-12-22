"""유튜브 수집 — robots 가 막은 검색 결과(/results)는 읽지 않는다.

- 키가 있으면(`YOUTUBE_API_KEY`) 공식 Data API v3 search → videos 로 찾는다(날짜·길이가 정확).
- 키가 없으면 따라가는 채널(시드에서 만든 channels.json)의 영상 탭 `/channel/<id>/videos` 를 읽는다.
  제목이 서류·개발 낱말을 통과한 것만 영상 페이지(/watch)를 열어 업로드 날짜·길이를 확인한다.
요청 사이에는 3~6초 쉰다. 화면 모양이 바뀌어 0건이 나오면 조용히 넘어가지 않고 오류로 남긴다.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.parse
import urllib.request

from . import rules, store

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
API = "https://www.googleapis.com/youtube/v3"
QUERIES = [  # 공식 API 일 때만 쓰는 검색어 — 직군 × 서류
    "개발자 자기소개서 첨삭 전후", "신입 개발자 합격 자소서 분석", "경력 개발자 이직 지원동기",
    "개발자 채용 담당자 서류 평가 기준", "개발자 자소서 협업 갈등 해결 경험",
    "개발자 이력서 첨삭", "개발자 이력서 리뷰", "개발자 포트폴리오 피드백", "개발자 경력기술서", "신입 개발자 서류 합격",
    "백엔드 개발자 이력서", "프론트엔드 개발자 이력서", "AI 엔지니어 이력서", "데이터 엔지니어 이력서", "데이터 분석가 포트폴리오",
    "DevOps 엔지니어 이력서", "모바일 앱 개발자 이력서", "iOS 개발자 포트폴리오", "안드로이드 개발자 이력서", "임베디드 개발자 포트폴리오",
    "정보보안 취업 이력서", "QA 엔지니어 이력서", "게임 클라이언트 프로그래머 포트폴리오", "풀스택 개발자 이력서", "개발자 채용공고 분석",
]


class LayoutChanged(RuntimeError):
    """페이지 모양이 바뀌어 읽을 수 없다 — 0건으로 넘어가지 않는다."""


def _get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _pause(a: float = 3.0, b: float = 6.0) -> None:
    time.sleep(random.uniform(a, b))


def watch_info(video_id: str) -> dict:
    """영상 페이지에서 날짜·길이·채널·제목·설명 앞부분. 날짜는 uploadDate(실제 날짜) — '3개월 전' 같은 말은 쓰지 않는다."""
    h = _get(f"https://www.youtube.com/watch?v={video_id}")
    def g(pat: str) -> str | None:
        m = re.search(pat, h)
        return m.group(1) if m else None
    up = g(r'"uploadDate":"([^"]+)"') or g(r'"publishDate":"([^"]+)"')
    title = g(r'<meta name="title" content="([^"]*)"')
    if not up or title is None:
        raise LayoutChanged(f"watch page fields missing for {video_id}")
    import html as _html
    desc = g(r'"shortDescription":"((?:[^"\\]|\\.)*)"') or ""
    try:
        desc = json.loads(f'"{desc}"')
    except json.JSONDecodeError:
        desc = ""
    return {
        "published_on": up[:10], "date_source": "watch_page",
        "duration_s": int(g(r'"lengthSeconds":"(\d+)"') or 0),
        "views": int(g(r'"viewCount":"(\d+)"') or 0),
        "channel": _html.unescape(g(r'"ownerChannelName":"([^"]*)"') or ""),
        "channel_id": g(r'"channelId":"([^"]+)"'),
        "title": _html.unescape(title), "description": desc[:400],
    }


def channel_videos(channel_id: str) -> list[tuple[str, str]]:
    """채널 영상 탭 첫 화면의 (영상 id, 제목)."""
    h = _get(f"https://www.youtube.com/channel/{channel_id}/videos")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", h)
    if not m:
        raise LayoutChanged(f"ytInitialData missing on channel {channel_id}")
    out: list[tuple[str, str]] = []

    def walk(o):
        if isinstance(o, dict):
            if "lockupViewModel" in o:
                v = o["lockupViewModel"]
                vid = v.get("contentId")
                t = (((v.get("metadata") or {}).get("lockupMetadataViewModel") or {}).get("title") or {}).get("content")
                if vid and t:
                    out.append((vid, t))
                return
            if "videoRenderer" in o:
                v = o["videoRenderer"]
                t = "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs", []))
                if v.get("videoId") and t:
                    out.append((v["videoId"], t))
                return
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(json.loads(m.group(1)))
    return out


def _title_may_pass(title: str) -> bool:
    topic, _ = rules.topic_of(title)
    return bool(topic)


def _api(path: str, **params) -> dict:
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    return json.loads(_get(f"{API}/{path}?{urllib.parse.urlencode(params)}"))


def _iso_dur(s: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    return (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 0


def collect_api(known: set[str], per_query: int = 25) -> list[dict]:
    after = store.window_from().isoformat() + "T00:00:00Z"
    ids: list[str] = []
    for q in QUERIES:
        r = _api("search", part="id", q=q, type="video", regionCode="KR", relevanceLanguage="ko",
                 publishedAfter=after, maxResults=per_query, order="relevance")
        ids += [it["id"]["videoId"] for it in r.get("items", []) if it["id"].get("videoId")]
    ids = [i for i in dict.fromkeys(ids) if f"yt:{i}" not in known]
    out: list[dict] = []
    for i in range(0, len(ids), 50):
        r = _api("videos", part="snippet,contentDetails,statistics", id=",".join(ids[i:i + 50]))
        for v in r.get("items", []):
            sn = v["snippet"]
            out.append({"id": f"yt:{v['id']}", "source": "youtube", "url": f"https://www.youtube.com/watch?v={v['id']}",
                        "title": sn["title"], "channel": sn["channelTitle"], "channel_id": sn["channelId"],
                        "published_on": sn["publishedAt"][:10], "date_source": "api",
                        "duration_s": _iso_dur(v["contentDetails"].get("duration")),
                        "views": int(v.get("statistics", {}).get("viewCount", 0)), "description": sn.get("description", "")[:400]})
    return out


def collect_channels(known: set[str], limit: int = 40) -> tuple[list[dict], list[str]]:
    """따라가는 채널에서 새 영상. (새 항목, 오류)"""
    chans = store.load_json(store.CHANNELS, {})
    errors: list[str] = []
    out: list[dict] = []
    order = sorted(chans.items(), key=lambda kv: kv[1].get("checked", ""))   # 오래 안 본 채널부터
    for cid, meta in order[:limit]:
        try:
            vids = channel_videos(cid)
        except Exception as e:  # noqa: BLE001
            errors.append(f"channel {cid}: {e}"[:160])
            continue
        meta["checked"] = store.now()
        _pause()
        for vid, title in vids:
            key = f"yt:{vid}"
            if key in known or not _title_may_pass(title):
                continue
            try:
                info = watch_info(vid)
            except Exception as e:  # noqa: BLE001
                errors.append(f"watch {vid}: {e}"[:160])
                continue
            _pause()
            out.append({"id": key, "source": "youtube", "url": f"https://www.youtube.com/watch?v={vid}", **info})
            known.add(key)
    store.save_json(store.CHANNELS, chans)
    return out, errors


def collect(known: set[str]) -> tuple[list[dict], list[str]]:
    if os.environ.get("YOUTUBE_API_KEY"):
        try:
            return collect_api(known), []
        except Exception as e:  # noqa: BLE001 — 키·한도 문제면 채널 따라가기로 물러선다
            items, errs = collect_channels(known)
            return items, [f"api: {e}"[:160], *errs]
    return collect_channels(known)
