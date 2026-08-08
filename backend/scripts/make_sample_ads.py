"""Generate backend/app/data/sample_ads.json — the offline snapshot.

Fixtures are generated, never hand-copied. Real Facebook CDN URLs are signed
(_nc_gid, _nc_oc, _nc_ss …) and a URL that loses or reorders one of those
parameters answers 403; copying them by hand into a JSON file is a reliable
way to build a fixture whose images are all broken. The creatives here are
self-contained SVG data URIs instead, so the offline app renders with no
network at all — and no expiry.

Run:  python backend/scripts/make_sample_ads.py
"""

from __future__ import annotations

import base64
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "app" / "data" / "sample_ads.json"

PALETTE = [
    ("#00FF87", "#052E1B"),
    ("#FF4D6D", "#2E0512"),
    ("#4D9DFF", "#05192E"),
    ("#FFD166", "#2E2405"),
    ("#B57BFF", "#1B052E"),
    ("#00E5D0", "#052E2B"),
]

# Each entry: page name, landing domain, body copy, headline, cta, country,
# platforms, days already running, whether it is still live, is it a video.
ADS = [
    (
        "بيوتي بلانيت",
        "beautyplanet.eg",
        "عطر فرنسي أصلي بسعر المصنع 🌸\nثبات ١٢ ساعة ورائحة تفضل معاكي طول اليوم.\n"
        "شحن مجاني لكل محافظات مصر والدفع عند الاستلام.",
        "عطور فرنسية أصلية",
        "SHOP_NOW",
        "EG",
        ["FACEBOOK", "INSTAGRAM"],
        184,
        True,
        False,
    ),
    (
        "Nour Parfums",
        "nourparfums.com",
        "Your signature scent, bottled in Cairo. ✨\nLong-lasting oud and amber blends, "
        "shipped nationwide within 48 hours.\nFree delivery on orders over 900 EGP.",
        "Oud & Amber Collection",
        "SHOP_NOW",
        "EG",
        ["FACEBOOK", "INSTAGRAM", "AUDIENCE_NETWORK"],
        241,
        True,
        False,
    ),
    (
        "متجر العناية",
        "care-store.sa",
        "سيروم فيتامين سي 🍊\nنتيجة واضحة من أول أسبوعين — بشرة أنضر وتوحيد للون.\n"
        "متوفر الآن مع خصم ٣٠٪ لفترة محدودة.",
        "سيروم فيتامين سي",
        "SHOP_NOW",
        "SA",
        ["INSTAGRAM"],
        97,
        True,
        True,
    ),
    (
        "Glow Ritual",
        "glowritual.ae",
        "Dermatologist-tested. Fragrance-free. Actually works.\n"
        "10% niacinamide serum for oily and combination skin.\nDelivered across the UAE in 24h.",
        "Niacinamide 10%",
        "LEARN_MORE",
        "AE",
        ["FACEBOOK", "INSTAGRAM"],
        312,
        True,
        False,
    ),
    (
        "جيم الرياض",
        "riyadhgym.sa",
        "اشتراك ٣ شهور بسعر شهرين 💪\nمدربين معتمدين، قسم نسائي مستقل، ومواعيد مفتوحة ٢٤ ساعة.\n"
        "احجز جلستك التجريبية مجاناً.",
        "اشتراك ٣ شهور",
        "SIGN_UP",
        "SA",
        ["FACEBOOK"],
        56,
        True,
        True,
    ),
    (
        "Desert Fit Dubai",
        "desertfit.ae",
        "Train where the city can see you. 🏙️\nSmall-group strength coaching in Business Bay. "
        "First week is on us — no card, no lock-in.",
        "First week free",
        "SIGN_UP",
        "AE",
        ["FACEBOOK", "INSTAGRAM"],
        23,
        True,
        False,
    ),
    (
        "مطبخ ماما",
        "mamakitchen.eg",
        "وجبات بيتي جاهزة توصلك لحد باب البيت 🍲\nاطلب دلوقتي واستلم في ٤٥ دقيقة.\n"
        "أول أوردر عليه خصم ٢٥٪.",
        "وجبات بيتي",
        "ORDER_NOW",
        "EG",
        ["FACEBOOK"],
        9,
        True,
        False,
    ),
    (
        "Cairo Coding School",
        "cairocode.io",
        "من الصفر لأول وظيفة كمطور — Bootcamp باللغة العربية.\n"
        "Evening cohorts, live mentors, and a job guarantee.\nApplications close Thursday.",
        "Full-stack bootcamp",
        "APPLY_NOW",
        "EG",
        ["FACEBOOK", "INSTAGRAM"],
        420,
        True,
        True,
    ),
    (
        "Souq Al Dahab",
        "souqaldahab.ae",
        "ذهب عيار ٢١ بسعر الجرام اليوم 🪙\nشهادة ضمان مع كل قطعة، وإمكانية الاسترجاع خلال ١٤ يوم.",
        "ذهب عيار ٢١",
        "WHATSAPP_MESSAGE",
        "AE",
        ["FACEBOOK", "INSTAGRAM"],
        138,
        True,
        False,
    ),
    (
        "Lumière Skincare",
        "lumiere.sa",
        "The 3-step routine our customers keep re-ordering.\n"
        "روتين من ٣ خطوات — نظّفي، رطّبي، احمي.\nBundle price ends Sunday.",
        "3-step routine",
        "SHOP_NOW",
        "SA",
        ["INSTAGRAM", "FACEBOOK"],
        76,
        True,
        False,
    ),
    (
        "أثاث بيتنا",
        "baytna-furniture.eg",
        "غرفة نوم كاملة بالتقسيط بدون فوائد 🛏️\nتسليم فوري من المخزن، وضمان ٥ سنين على الخشب.",
        "غرف نوم بالتقسيط",
        "GET_QUOTE",
        "EG",
        ["FACEBOOK"],
        265,
        True,
        True,
    ),
    (
        "Nadia Abaya",
        "nadiaabaya.ae",
        "عبايات سفر خفيفة لا تتجعد ✈️\nLightweight travel abayas that survive a suitcase.\n"
        "New drop every Thursday.",
        "Travel abaya drop",
        "SHOP_NOW",
        "AE",
        ["INSTAGRAM"],
        31,
        True,
        False,
    ),
    (
        "Clinic Smile SA",
        "clinicsmile.sa",
        "ابتسامة هوليوود في جلستين ✨\nاستشارة مجانية وأشعة بدون رسوم هذا الشهر.",
        "ابتسامة هوليوود",
        "BOOK_TRAVEL",
        "SA",
        ["FACEBOOK", "INSTAGRAM"],
        401,
        True,
        False,
    ),
    (
        "Zayn Watches",
        "zaynwatches.ae",
        "A watch that outlives the trend cycle.\nSwiss movement, 5-year warranty, "
        "delivered free across the GCC.",
        "Swiss movement",
        "SHOP_NOW",
        "AE",
        ["FACEBOOK"],
        12,
        True,
        False,
    ),
    (
        "دكان العطارة",
        "attara.eg",
        "خلطة الشعر الأصلية بزيت الخروع والسدر 🌿\nنتيجة من أول شهر أو نرجعلك فلوسك.",
        "خلطة الشعر",
        "MESSAGE_PAGE",
        "EG",
        ["FACEBOOK"],
        156,
        True,
        True,
    ),
    (
        "Bloom Flowers KSA",
        "bloom.sa",
        "باقات ورد توصل خلال ساعتين داخل الرياض 💐\nSame-day delivery, no substitutions.",
        "توصيل خلال ساعتين",
        "ORDER_NOW",
        "SA",
        ["INSTAGRAM", "FACEBOOK"],
        88,
        True,
        False,
    ),
    (
        "Fit Meals Cairo",
        "fitmeals.eg",
        "Meal prep for people who hate meal prep.\n"
        "وجبات مظبوطة بالسعرات توصلك كل يوم الصبح.\nPlans from 1,400 EGP/week.",
        "Calorie-counted plans",
        "SUBSCRIBE",
        "EG",
        ["FACEBOOK", "INSTAGRAM"],
        203,
        True,
        False,
    ),
    (
        "Hijab Studio",
        "hijabstudio.ae",
        "Jersey hijabs that stay put all day.\nطرح جيرسيه ما تتزحلق.\n"
        "50 colours, restocked weekly.",
        "Jersey hijabs",
        "SHOP_NOW",
        "AE",
        ["INSTAGRAM"],
        44,
        True,
        False,
    ),
    (
        "عقارات المستقبل",
        "future-estates.eg",
        "شقة ١٣٠ متر بمقدم ٥٪ وتقسيط ٨ سنين 🏢\nاستلام فوري في التجمع الخامس.",
        "مقدم ٥٪",
        "GET_QUOTE",
        "EG",
        ["FACEBOOK"],
        329,
        True,
        False,
    ),
    (
        "Perfume Lab KSA",
        "perfumelab.sa",
        "صمّمي عطرك بنفسك في المتجر 🧪\nBuild your own fragrance — 40 notes to choose from.",
        "Build your scent",
        "LEARN_MORE",
        "SA",
        ["INSTAGRAM", "FACEBOOK"],
        119,
        True,
        True,
    ),
    (
        "Quick Loan Egypt",
        "quickloan.eg",
        "تمويل شخصي بموافقة خلال ٢٤ ساعة.\nبدون كفيل وبدون تحويل راتب.",
        "تمويل شخصي",
        "APPLY_NOW",
        "EG",
        ["FACEBOOK"],
        7,
        False,
        False,
    ),
    (
        "Old Cairo Tours",
        "oldcairotours.com",
        "Walk the streets Naguib Mahfouz wrote about.\nSmall groups, licensed guides, "
        "Arabic and English.",
        "Heritage walking tour",
        "BOOK_TRAVEL",
        "EG",
        ["FACEBOOK", "INSTAGRAM"],
        61,
        False,
        False,
    ),
    (
        "Gadget Souq",
        "gadgetsouq.ae",
        "Refurbished iPhones with a 12-month warranty.\nآيفون مجدد بضمان سنة كاملة.",
        "Refurbished iPhones",
        "SHOP_NOW",
        "AE",
        ["FACEBOOK", "INSTAGRAM"],
        27,
        False,
        False,
    ),
    (
        "مدرسة اللغات",
        "languages.sa",
        "كورس إنجليزي مكثف للمبتدئين 📚\nمستوى كامل في ٦ أسابيع مع شهادة معتمدة.",
        "كورس مكثف",
        "SIGN_UP",
        "SA",
        ["FACEBOOK"],
        173,
        True,
        False,
    ),
]

TOTAL_MATCHES = 2539


def svg_creative(title: str, page: str, fg: str, bg: str, is_video: bool) -> str:
    """A self-contained creative. No network, no signature, no expiry."""
    badge = (
        '<circle cx="300" cy="300" r="54" fill="rgba(0,0,0,0.55)"/>'
        '<path d="M285 272 L285 328 L332 300 Z" fill="#FFFFFF"/>'
        if is_video
        else ""
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600"
 viewBox="0 0 600 600">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0%" stop-color="{bg}"/><stop offset="100%" stop-color="#0A0A0A"/>
</linearGradient></defs>
<rect width="600" height="600" fill="url(#g)"/>
<rect x="40" y="40" width="520" height="520" fill="none" stroke="{fg}" stroke-opacity="0.35"/>
<text x="300" y="470" font-family="Georgia, serif" font-size="34" fill="{fg}"
 text-anchor="middle" direction="auto">{_escape(title[:28])}</text>
<text x="300" y="512" font-family="monospace" font-size="18" fill="#8A8A8A"
 text-anchor="middle">{_escape(page[:34])}</text>
<text x="300" y="546" font-family="monospace" font-size="13" fill="#5A5A5A"
 text-anchor="middle">SAMPLE CREATIVE — NOT A REAL AD</text>
{badge}
</svg>"""
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def build() -> list[dict]:
    random.seed(87)
    now = datetime.utcnow()
    items: list[dict] = []

    for index, (
        page,
        domain,
        body,
        title,
        cta,
        country,
        platforms,
        days,
        active,
        video,
    ) in enumerate(ADS):
        fg, bg = PALETTE[index % len(PALETTE)]
        start = now - timedelta(days=days)
        end = None if active else start + timedelta(days=days - random.randint(1, 5))
        poster = svg_creative(title, page, fg, bg, video)

        snapshot = {
            "page_name": page,
            "page_id": f"1000000{index:04d}",
            "page_like_count": random.randint(1_800, 940_000),
            "page_profile_picture_url": svg_creative(page[:2], "", fg, bg, False),
            # The body arrives wrapped, not as a bare string.
            "body": {"text": body},
            "title": title,
            "caption": domain,
            "link_url": f"https://{domain}/collections/featured?utm_source=fb",
            "cta_text": cta.replace("_", " ").title(),
            "cta_type": cta,
            "display_format": "VIDEO" if video else "IMAGE",
            "images": []
            if video
            else [{"original_image_url": poster, "resized_image_url": poster}],
            "videos": (
                [
                    {
                        "video_hd_url": None,
                        "video_sd_url": None,
                        "video_preview_image_url": poster,
                    }
                ]
                if video
                else []
            ),
            "cards": [],
        }

        items.append(
            {
                "ad_archive_id": f"90{index:08d}1",
                "page_id": snapshot["page_id"],
                "page_name": page,
                # Both date shapes, exactly as the actor sends them.
                "start_date": int(start.timestamp()),
                "start_date_formatted": start.strftime("%Y-%m-%d"),
                "end_date": int(end.timestamp()) if end else None,
                "end_date_formatted": end.strftime("%Y-%m-%d") if end else None,
                "is_active": active,
                "publisher_platform": platforms,
                "reached_countries": [country],
                "currency": {"EG": "EGP", "SA": "SAR", "AE": "AED"}[country],
                "snapshot": snapshot,
                "total": TOTAL_MATCHES,
            }
        )

    return items


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        json.dump(build(), fh, ensure_ascii=False, indent=1)
    print(f"wrote {OUT} ({len(build())} ads)")
