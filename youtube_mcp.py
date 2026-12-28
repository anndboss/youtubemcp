"""MCP bridge: YouTube Data API v3 -> Google Antigravity (stdio). Read-only."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("youtube")


def yt(resource: str, **params) -> dict:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY is not set")
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
    req = urllib.request.Request(
        f"https://www.googleapis.com/youtube/v3/{resource}?{query}",
        headers={"X-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:500]
        raise RuntimeError(f"YouTube API {e.code}: {detail}") from None


def videos_by_id(ids: list[str]) -> list[dict]:
    if not ids:
        return []
    data = yt("videos", part="snippet,statistics,contentDetails", id=",".join(ids[:50]))
    out = []
    for v in data.get("items", []):
        s, st = v["snippet"], v.get("statistics", {})
        out.append({
            "id": v["id"],
            "url": f"https://youtu.be/{v['id']}",
            "title": s["title"],
            "channel": s["channelTitle"],
            "channel_id": s["channelId"],
            "published": s["publishedAt"],
            "duration": v["contentDetails"].get("duration"),
            "views": int(st.get("viewCount", 0)),
            "likes": int(st.get("likeCount", 0)),
            "comments": int(st.get("commentCount", 0)),
            "tags": s.get("tags", [])[:15],
            "description": s.get("description", "")[:500],
        })
    return out


@mcp.tool()
def search_videos(query: str, max_results: int = 10, order: str = "relevance",
                  published_after: str = "", region: str = "US",
                  duration: str = "any") -> list[dict]:
    """Search YouTube. order: relevance|viewCount|date. duration: any|short (<4 min)|medium|long.
    published_after is RFC 3339, e.g. 2026-12-01T00:00:00Z. Limited daily quota."""
    data = yt("search", part="id", type="video", q=query, order=order,
              maxResults=max(1, min(max_results, 50)), regionCode=region,
              publishedAfter=published_after, videoDuration=duration)
    return videos_by_id([i["id"]["videoId"] for i in data.get("items", [])])


@mcp.tool()
def video_details(video_ids: list[str]) -> list[dict]:
    """Get stats and metadata for up to 50 video IDs."""
    return videos_by_id(video_ids)


@mcp.tool()
def channel_uploads(channel: str, max_results: int = 15) -> dict:
    """Channel stats and latest uploads. channel: @handle or channel ID (UC...)."""
    lookup = {"forHandle": channel} if channel.startswith("@") else {"id": channel}
    items = yt("channels", part="snippet,statistics,contentDetails", **lookup).get("items")
    if not items:
        raise ValueError(f"Channel not found: {channel}")
    c = items[0]
    uploads = c["contentDetails"]["relatedPlaylists"]["uploads"]
    data = yt("playlistItems", part="contentDetails", playlistId=uploads,
              maxResults=max(1, min(max_results, 50)))
    return {
        "title": c["snippet"]["title"],
        "stats": c["statistics"],
        "videos": videos_by_id([i["contentDetails"]["videoId"] for i in data.get("items", [])]),
    }


@mcp.tool()
def video_comments(video_id: str, max_results: int = 30) -> list[dict]:
    """Top comments on a video, useful for audience research."""
    data = yt("commentThreads", part="snippet", videoId=video_id, order="relevance",
              textFormat="plainText", maxResults=max(1, min(max_results, 100)))
    comments = [i["snippet"]["topLevelComment"]["snippet"] for i in data.get("items", [])]
    return [{"text": c["textDisplay"], "likes": c["likeCount"]} for c in comments]


if __name__ == "__main__":
    mcp.run()
