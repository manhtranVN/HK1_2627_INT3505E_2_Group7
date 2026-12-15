"""AI movie story breakdown and alternate ending generation service."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from flask import current_app

from app.errors.exceptions import not_found, validation_error
from app.models.movie import Movie
from app.repositories.movie_repository import MovieRepository
from app.schemas.validators import to_iso_utc

ALLOWED_TONES = {
    "happy": "Cái kết có hậu",
    "twist": "Cú lật bất ngờ",
    "tragic": "Bi kịch sâu lắng",
    "open": "Cái kết mở",
}

_SEEDED_STORY_PROFILES: dict[str, dict] = {
    "sintel-2010": {
        "summary": "Sintel tái hiện hành trình cô độc của một thiếu nữ băng qua sa mạc, núi tuyết và thành cổ để tìm lại chú rồng nhỏ Scales mà cô từng cưu mang, trước khi đối mặt với sự thật nghiệt ngã về thời gian.",
        "plot": [
            {"act": "Hồi I — Khởi hành", "detail": "Sintel tìm thấy và chữa lành cho rồng con Scales giữa khu chợ đổ nát, nhưng cậu bé bị một con rồng trưởng thành bắt đi."},
            {"act": "Hồi II — Cuộc truy tìm", "detail": "Cô vượt qua nhiều vùng đất khắc nghiệt, nhờ một pháp sư chỉ đường tới hang ổ rồng giữa vùng núi tuyết."},
            {"act": "Hồi III — Sự thật", "detail": "Sau trận chiến sinh tử với con rồng lớn, Sintel nhận ra vết sẹo trên cánh và hiểu chính Scales đã lớn lên suốt hành trình nhiều năm của cô."},
        ],
        "characters": [
            {"name": "Sintel", "role": "Nhân vật chính", "arc": "Từ người cô độc khao khát gắn kết trở thành kẻ lữ hành chấp nhận mất mát."},
            {"name": "Scales", "role": "Chú rồng đồng hành", "arc": "Tình bạn non nớt thuở ban đầu biến thành bi kịch chia cắt bởi dòng chảy thời gian."},
            {"name": "Pháp sư già", "role": "Người dẫn lối", "arc": "Nhân vật đưa Sintel tiến gần sự thật nhưng cũng nhắc cô cái giá của sự cố chấp."},
        ],
    },
    "big-buck-bunny-2008": {
        "summary": "Giữa khu rừng yên bình, chú thỏ khổng lồ hiền lành quyết định đứng lên phản công khi ba kẻ phá phách Frank, Rinky và Gamera liên tục ức hiếp sinh vật nhỏ bé.",
        "plot": [
            {"act": "Hồi I — Khu rừng bình yên", "detail": "Buck tận hưởng buổi sáng yên ả cùng thiên nhiên nhưng liên tục bị bộ ba sóc bay trêu chọc và phá hoại."},
            {"act": "Hồi II — Giọt nước tràn ly", "detail": "Khi chứng kiến những chú bướm bị tổn thương, Buck từ bỏ sự nhẫn nhịn để chuẩn bị loạt bẫy rừng tinh vi."},
            {"act": "Hồi III — Bài học nhớ đời", "detail": "Buck lần lượt khiến ba kẻ bắt nạt nếm trải chính trò đùa của chúng mà vẫn giữ trọn tinh thần hài hước."},
        ],
        "characters": [
            {"name": "Buck (Big Buck Bunny)", "role": "Nhân vật chính", "arc": "Chú thỏ ôn hòa biết đứng lên bảo vệ kẻ yếu bằng trí tuệ."},
            {"name": "Frank", "role": "Thủ lĩnh nhóm bắt nạt", "arc": "Sóc bay xảo quyệt coi thường mọi quy tắc cho tới khi sập bẫy."},
            {"name": "Rinky & Gamera", "role": "Đồng bọn", "arc": "Cặp bài trùng phụ họa khuấy động nhịp hài hước của phim."},
        ],
    },
    "tears-of-steel-2012": {
        "summary": "Ở Amsterdam tương lai bị robot xâm chiếm, một nhóm chiến binh và nhà khoa học quay lại ký ức đổ vỡ giữa Thom và Celia để sửa chữa sai lầm khởi nguồn thảm họa AI.",
        "plot": [
            {"act": "Hồi I — Vòng vây thép", "detail": "Lực lượng kháng chiến cố thủ tại cầu cũ Amsterdam, tìm cách kết nối lại ký ức của Thom với cánh tay cơ khí của Celia."},
            {"act": "Hồi II — Xung đột quá khứ", "detail": "Sự ích kỷ và nỗi sợ khác biệt trong quá khứ khiến Thom đẩy Celia rời xa, châm ngòi cho cuộc nổi dậy của máy móc."},
            {"act": "Hồi III — Lựa chọn cuối", "detail": "Nhóm buộc phải chấp nhận sự thật đau lòng rằng quá khứ không thể xóa sạch, chỉ có thể đối diện để cứu tương lai."},
        ],
        "characters": [
            {"name": "Thom", "role": "Cựu phi hành gia", "arc": "Từ kẻ né tránh trách nhiệm tình cảm học cách đối diện lỗi lầm."},
            {"name": "Celia", "role": "Nhà sáng chế cơ khí", "arc": "Biểu tượng cho ranh giới mong manh giữa con người và công nghệ."},
            {"name": "Chỉ huy Barley", "role": "Thủ lĩnh kháng chiến", "arc": "Người giữ nhịp kỷ luật và niềm tin cho cả đội trước hiểm họa."},
        ],
    },
}


def _get_visible_movie(movie_id: uuid.UUID, caller_role: str | None) -> Movie:
    movie = MovieRepository.get_by_id(movie_id)
    if movie is None or (not movie.is_published and caller_role != "admin"):
        raise not_found(f"Không tìm thấy phim với ID '{movie_id}'.")
    return movie


def _resolve_poster_fallback(poster_url: str | None) -> str | None:
    if not poster_url:
        return None
    try:
        parsed = urlparse(poster_url)
        if parsed.hostname == "cdn.mnp.local" and parsed.path.startswith("/posters/"):
            stem = Path(parsed.path).stem
            return f"/posters/{stem}.webp" if stem else None
        if parsed.hostname and parsed.hostname.endswith(".local"):
            return None
        return poster_url
    except ValueError:
        return None


def _resolve_ending_media(movie: Movie, tone: str) -> dict:
    if movie.slug == "sintel-2010":
        storyboard_url: str | None = f"/storyboards/sintel-2010-{tone}.webp"
        scene_images: list[str | None] = [
            "/storyboards/sintel-2010-s1.webp",
            "/storyboards/sintel-2010-s2.webp",
            storyboard_url,
        ]
    elif movie.slug in ("big-buck-bunny-2008", "tears-of-steel-2012"):
        scene_images = [
            f"/storyboards/{movie.slug}-s1.webp",
            f"/storyboards/{movie.slug}-s2.webp",
            f"/storyboards/{movie.slug}-s3.webp",
        ]
        storyboard_url = scene_images[2]
    else:
        fallback_poster = _resolve_poster_fallback(movie.poster_url)
        storyboard_url = fallback_poster
        scene_images = [fallback_poster, fallback_poster, fallback_poster]

    media_dir = Path(current_app.config["MEDIA_DIR"]).resolve()
    endings_dir = media_dir / "endings"
    base = current_app.config.get("MEDIA_BASE_URL", "http://localhost:5000/media").rstrip("/")

    tone_clip = endings_dir / f"{movie.slug}-{tone}.mp4"
    default_clip = endings_dir / f"{movie.slug}-ending.mp4"
    if tone_clip.is_file():
        video_url: str | None = f"{base}/endings/{movie.slug}-{tone}.mp4"
        video_source: str | None = "flow-demo-clip"
    elif default_clip.is_file():
        video_url = f"{base}/endings/{movie.slug}-ending.mp4"
        video_source = "film-ending-preview"
    else:
        video_url = None
        video_source = None

    return {
        "storyboardUrl": storyboard_url,
        "sceneImages": scene_images,
        "videoUrl": video_url,
        "videoSource": video_source,
    }


def _call_gemini_json(prompt: str) -> dict | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.7,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError):
        return None


def _build_local_story(movie: Movie) -> dict:
    if movie.slug in _SEEDED_STORY_PROFILES:
        return _SEEDED_STORY_PROFILES[movie.slug]

    genres = ", ".join(g.name for g in movie.genres) or "Điện ảnh độc lập"
    director = movie.director or "Đạo diễn độc lập"
    cast_names = [c.strip() for c in (movie.cast or []) if isinstance(c, str) and c.strip()]
    lead = cast_names[0] if cast_names else f"Nhân vật trung tâm của {movie.title}"
    support = cast_names[1] if len(cast_names) > 1 else "Người đồng hành"
    desc = (movie.description or "").strip() or f"{movie.title} mở ra hành trình giàu kịch tính thuộc thể loại {genres}."

    return {
        "summary": f"{desc} Tác phẩm của {director} khai thác xung đột nội tâm và lựa chọn mang tính bước ngoặt của {lead}.",
        "plot": [
            {"act": "Hồi I — Thiết lập thế giới", "detail": f"Giới thiệu bối cảnh {genres.lower()} cùng biến cố đẩy {lead} vào hành trình không thể quay đầu."},
            {"act": "Hồi II — Cao trào đối đầu", "detail": f"Những bí mật xoay quanh {support} dần hé lộ, buộc nhân vật chính đánh đổi niềm tin cũ."},
            {"act": "Hồi III — Điểm rơi cảm xúc", "detail": f"Cao trào khép lại câu chuyện của {movie.title}, để lại dư âm về quyết định cuối cùng của nhân vật."},
        ],
        "characters": [
            {"name": lead, "role": "Nhân vật chính", "arc": "Đối mặt thử thách cốt lõi và thay đổi góc nhìn ở hồi kết."},
            {"name": support, "role": "Nhân vật đối trọng", "arc": "Tạo lực đẩy kịch tính và phản chiếu lựa chọn của nhân vật chính."},
        ],
    }


def _build_local_ending(
    movie: Movie,
    story: dict,
    tone: str,
    custom_prompt: str,
    variation: int,
) -> dict:
    chars = story.get("characters") or []
    lead = chars[0]["name"] if chars else movie.title
    partner = chars[1]["name"] if len(chars) > 1 else "người đồng hành"
    variant_angles = [
        ("Cận cảnh đối mặt ở ngưỡng cửa cao trào", "Ánh sáng bình minh xiên qua khung cửa đá", "wide crane shot pulled back at dawn"),
        ("Khoảng lặng nội tâm giữa tàn tích cũ", "Góc máy qua vai giữ nhịp thở căng thẳng", "intimate close-up tracking shot in golden dusk"),
        ("Màn lật góc nhìn từ vật kỷ niệm còn sót lại", "Chuyển cảnh từ toàn cảnh sang đặc tả bàn tay", "dramatic slow-motion dolly zoom in atmospheric haze"),
    ]
    beat_label, camera_note, flow_shot = variant_angles[(variation - 1) % len(variant_angles)]
    custom_note = (
        f" Theo yêu cầu của bạn (\"{custom_prompt}\"), chi tiết này trở thành bước ngoặt quyết định ở cảnh cuối."
        if custom_prompt
        else ""
    )
    suffix = f" (Biến thể #{variation})" if variation > 1 else ""
    templates = {
        "happy": (
            f"{movie.title}: Bình minh sau biến cố{suffix}",
            f"Ở khoảnh khắc quyết định ({beat_label.lower()}), {lead} chọn buông bỏ hận thù và chìa tay cứu lấy {partner} thay vì đối đầu đến cùng. "
            f"Những hiểu lầm suốt ba hồi phim được hóa giải, mở ra một chương bình yên mới cho cả hai phía.{custom_note}",
            f"Cảnh quay khép lại ({camera_note.lower()}) khi ánh sáng sớm tràn qua khung hình, giữ lại nụ cười nhẹ nhõm hiếm hoi.",
            "warm uplifting resolution, hopeful amber and cyan morning light",
            f"\"{lead}: Cuối cùng chúng ta cũng không còn phải chạy trốn nữa.\"",
        ),
        "twist": (
            f"{movie.title}: Mảnh ghép bị che giấu{suffix}",
            f"Ngay khi tưởng chừng mọi chuyện đã an bài ({beat_label.lower()}), {lead} phát hiện toàn bộ hành trình vừa qua thực chất nằm trong một vòng lặp thử nghiệm do {partner} âm thầm sắp đặt. "
            f"Một tín hiệu nhỏ xuất hiện ở giây cuối đảo ngược toàn bộ động cơ của các nhân vật từ đầu phim.{custom_note}",
            f"Màn hình cắt đột ngột sang đặc tả dấu vết ẩn ({camera_note.lower()}) đúng thời khắc mọi ký ức ghép lại thành sự thật.",
            "shocking psychological twist, high-contrast moonlight, suspenseful atmosphere",
            f"\"{lead}: Hóa ra ngay từ đầu, mọi manh mối đều dẫn về đây.\"",
        ),
        "tragic": (
            f"{movie.title}: Giá của sự thật{suffix}",
            f"{lead} hoàn thành sứ mệnh cuối cùng giữa {beat_label.lower()}, nhưng phải chấp nhận sự chia ly vĩnh viễn với {partner} để bảo vệ phần còn lại của thế giới trong phim. "
            f"Chiến thắng không mang lại đoàn tụ mà để lại khoảng lặng sâu sắc về cái giá của lòng trung thành.{custom_note}",
            f"Ống kính lùi chậm vào bóng tối tĩnh mịch ({camera_note.lower()}), chỉ còn tiếng gió và vật kỷ niệm nằm lại.",
            "melancholic poetic tragedy, soft rain and cold mist, emotional stillness",
            f"\"{lead}: Hãy bước tiếp phần đường mà ta không thể đi hết.\"",
        ),
        "open": (
            f"{movie.title}: Ngã rẽ chưa gọi tên{suffix}",
            f"Trước hai lựa chọn hoàn toàn trái ngược ({beat_label.lower()}), {lead} dừng lại ngay ngưỡng cửa quyết định và trao cho {partner} manh mối cuối cùng. "
            f"Khán giả không thấy câu trả lời trực tiếp, nhưng ánh mắt nhân vật cho thấy cuộc hành trình thật sự chỉ mới bắt đầu.{custom_note}",
            f"Khung hình giữ nguyên một nhịp thở dài ({camera_note.lower()}) trước khi dòng credit từ từ hiện lên.",
            "enigmatic open ending, lingering horizon silhouette, quiet tension",
            f"\"{lead}: Nếu ta quay lại sau đêm nay, mọi thứ sẽ khác.\"",
        ),
    }
    alt_title, text, beat, flow_mood, dialogue_line = templates[tone]
    prompt_cue = f"Chi tiết đặc biệt: {custom_prompt}. " if custom_prompt else ""
    scenes = [
        {
            "sceneNumber": 1,
            "heading": f"Cảnh 1 — NGOẠI / NỘI. ĐIỂM CHỐT HỒI III — CHIỀU MUỘN",
            "camera": f"Wide establishing shot, {camera_note}",
            "action": f"{lead} tiến vào không gian đối đầu cuối cùng với {partner}. {prompt_cue}{beat_label}.",
            "dialogue": f"{partner} im lặng giơ vật chứng ra trước mắt {lead}.",
        },
        {
            "sceneNumber": 2,
            "heading": f"Cảnh 2 — BƯỚC NGOẶT QUYẾT ĐỊNH ({ALLOWED_TONES[tone].upper()})",
            "camera": "Medium two-shot chuyển dần sang close-up ánh mắt nhân vật",
            "action": text,
            "dialogue": dialogue_line,
        },
        {
            "sceneNumber": 3,
            "heading": "Cảnh 3 — VĨ THANH (EPILOGUE)",
            "camera": "Slow pull-back 24fps, giữ khung hình 4 giây trước fade out",
            "action": beat,
            "dialogue": "(Không thoại — chỉ còn âm thanh hiện trường và nhạc nền ngân chậm.)",
        },
    ]
    flow_prompt = (
        f"Cinematic 16:9 film scene inspired by '{movie.title}', {lead} and {partner}, "
        f"{flow_shot}, {flow_mood}, ultra-detailed film grain, anamorphic lens, 24fps, no text overlay."
    )
    return {
        "alternateTitle": alt_title,
        "endingText": text,
        "epilogueBeat": beat,
        "scenes": scenes,
        "flowPrompt": flow_prompt,
    }


class AiStoryService:
    """Provide AI-powered Vietnamese story analysis and interactive alternate endings."""

    @staticmethod
    def get_story_analysis(movie_id: uuid.UUID, caller_role: str | None) -> dict:
        movie = _get_visible_movie(movie_id, caller_role)
        fallback = _build_local_story(movie)
        provider = "local-narrative-engine"

        genres = ", ".join(g.name for g in movie.genres) or "Chưa phân loại"
        cast_text = ", ".join(movie.cast or []) or "Chưa rõ"
        prompt = (
            "Bạn là chuyên gia phân tích kịch bản điện ảnh. Hãy trả về JSON thuần (tiếng Việt) gồm 3 khóa: "
            '`summary` (string, 2 câu), `plot` (mảng đúng 3 object `{act, detail}`), '
            '`characters` (mảng 2-4 object `{name, role, arc}`). '
            f"Phim: {movie.title}. Thể loại: {genres}. Đạo diễn: {movie.director or 'Chưa rõ'}. "
            f"Diễn viên/Nhân vật: {cast_text}. Mô tả: {movie.description or 'Không có'}."
        )
        remote = _call_gemini_json(prompt)
        story = fallback
        if (
            remote
            and isinstance(remote.get("summary"), str)
            and isinstance(remote.get("plot"), list)
            and isinstance(remote.get("characters"), list)
            and len(remote["plot"]) >= 1
            and len(remote["characters"]) >= 1
        ):
            story = {
                "summary": remote["summary"].strip(),
                "plot": [
                    {"act": str(p.get("act", "")), "detail": str(p.get("detail", ""))}
                    for p in remote["plot"][:4]
                    if isinstance(p, dict)
                ]
                or fallback["plot"],
                "characters": [
                    {
                        "name": str(c.get("name", "")),
                        "role": str(c.get("role", "")),
                        "arc": str(c.get("arc", "")),
                    }
                    for c in remote["characters"][:5]
                    if isinstance(c, dict)
                ]
                or fallback["characters"],
            }
            provider = "gemini-2.5-flash"

        return {
            "movieId": str(movie.id),
            "movieTitle": movie.title,
            "summary": story["summary"],
            "plot": story["plot"],
            "characters": story["characters"],
            "provider": provider,
            "generatedAt": to_iso_utc(datetime.now(timezone.utc)),
        }

    @staticmethod
    def generate_alternate_ending(
        movie_id: uuid.UUID,
        tone: str | None,
        custom_prompt: str | None,
        caller_role: str | None,
        variation: int = 1,
    ) -> dict:
        movie = _get_visible_movie(movie_id, caller_role)

        normalized_tone = (tone or "twist").strip().lower()
        if normalized_tone not in ALLOWED_TONES:
            raise validation_error(
                [
                    {
                        "field": "tone",
                        "message": f"tone phải thuộc: {', '.join(sorted(ALLOWED_TONES))}.",
                    }
                ]
            )

        cleaned_prompt = (custom_prompt or "").strip()
        if len(cleaned_prompt) > 300:
            raise validation_error(
                [{"field": "customPrompt", "message": "customPrompt tối đa 300 ký tự."}]
            )

        if isinstance(variation, bool) or not isinstance(variation, int) or variation < 1 or variation > 10:
            raise validation_error(
                [{"field": "variation", "message": "variation phải là số nguyên từ 1 đến 10."}]
            )

        story = _build_local_story(movie)
        result = _build_local_ending(movie, story, normalized_tone, cleaned_prompt, variation)
        provider = "local-narrative-engine"

        prompt = (
            "Hãy viết 1 cái kết thay thế (alternate ending) dạng JSON thuần có 5 khóa: "
            "`alternateTitle` (tiếng Việt, ngắn gọn), `endingText` (tiếng Việt, 2 đoạn giàu hình ảnh), "
            "`epilogueBeat` (tiếng Việt, 1 câu cảnh kết), "
            "`scenes` (mảng đúng 3 object tiếng Việt `{sceneNumber, heading, camera, action, dialogue}`), "
            "`flowPrompt` (tiếng Anh, 1 câu prompt cinematic 16:9 dùng cho Google Flow / Veo). "
            f"Phim: {movie.title}. Biến thể số #{variation} (hãy tạo góc tiếp cận khác các lần trước). "
            f"Tóm tắt gốc: {story['summary']}. "
            f"Phong cách cái kết: {ALLOWED_TONES[normalized_tone]}. "
            f"Yêu cầu thêm từ người xem: {cleaned_prompt or 'Không có'}."
        )
        remote = _call_gemini_json(prompt)
        if (
            remote
            and isinstance(remote.get("alternateTitle"), str)
            and isinstance(remote.get("endingText"), str)
            and isinstance(remote.get("epilogueBeat"), str)
            and remote["endingText"].strip()
        ):
            raw_scenes = remote.get("scenes")
            parsed_scenes = [
                {
                    "sceneNumber": int(s.get("sceneNumber") or idx),
                    "heading": str(s.get("heading", "")).strip(),
                    "camera": str(s.get("camera", "")).strip(),
                    "action": str(s.get("action", "")).strip(),
                    "dialogue": str(s.get("dialogue", "")).strip(),
                }
                for idx, s in enumerate(raw_scenes[:3], 1)
                if isinstance(s, dict) and s.get("heading") and s.get("action")
            ] if isinstance(raw_scenes, list) else []

            flow_val = remote.get("flowPrompt")
            result = {
                "alternateTitle": remote["alternateTitle"].strip(),
                "endingText": remote["endingText"].strip(),
                "epilogueBeat": remote["epilogueBeat"].strip(),
                "scenes": parsed_scenes or result["scenes"],
                "flowPrompt": flow_val.strip() if isinstance(flow_val, str) and flow_val.strip() else result["flowPrompt"],
            }
            provider = "gemini-2.5-flash"

        media = _resolve_ending_media(movie, normalized_tone)
        scene_images = media["sceneImages"]
        scenes_with_media = []
        for idx, scene in enumerate(result["scenes"]):
            img = scene_images[idx] if idx < len(scene_images) else media["storyboardUrl"]
            scenes_with_media.append({**scene, "imageUrl": img})

        return {
            "movieId": str(movie.id),
            "movieTitle": movie.title,
            "tone": normalized_tone,
            "toneLabel": ALLOWED_TONES[normalized_tone],
            "variation": variation,
            "customPrompt": cleaned_prompt or None,
            "alternateTitle": result["alternateTitle"],
            "endingText": result["endingText"],
            "epilogueBeat": result["epilogueBeat"],
            "storyboardUrl": media["storyboardUrl"],
            "videoUrl": media["videoUrl"],
            "videoSource": media["videoSource"],
            "scenes": scenes_with_media,
            "flowPrompt": result["flowPrompt"],
            "provider": provider,
            "generatedAt": to_iso_utc(datetime.now(timezone.utc)),
        }
