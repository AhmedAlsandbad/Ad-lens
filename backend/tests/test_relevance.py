from app.services.relevance import normalise, score_ad, sort_ads


def test_arabic_orthography_is_unified():
    assert normalise("أحمد") == normalise("احمد")
    assert normalise("عطــور") == "عطور"


def test_advertiser_name_outranks_body():
    named = {"page_name": "Perfume Lab", "body": "shop now"}
    in_body = {"page_name": "Random Store", "body": "we sell perfume here"}
    assert score_ad(named, "perfume") > score_ad(in_body, "perfume")


def test_landing_url_outranks_body():
    url = {"page_name": "Store", "link_url": "https://perfume.eg/x", "body": "hello"}
    body = {"page_name": "Store", "link_url": "https://x.eg", "body": "perfume"}
    assert score_ad(url, "perfume") > score_ad(body, "perfume")


def test_long_body_scores_lower_than_short_body():
    short = {"body": "perfume sale"}
    long = {"body": "perfume " + ("filler words here " * 200)}
    assert score_ad(short, "perfume") > score_ad(long, "perfume")


def test_arabic_ad_that_lacks_the_latin_query_is_kept_not_dropped():
    """The single most destructive filter available: dropping on no-match.

    An Egyptian perfume ad written as عطور contains no Latin characters. It
    scores zero against "perfume" and must still be in the results.
    """
    arabic = {"page_name": "بيوتي بلانيت", "body": "عطر فرنسي أصلي", "days_running": 200}
    latin = {"page_name": "Perfume Lab", "body": "perfume", "days_running": 10}
    ads = [dict(a, relevance_score=score_ad(a, "perfume")) for a in (arabic, latin)]

    ordered = sort_ads(ads, "relevance")

    assert len(ordered) == 2
    assert arabic["page_name"] in [a["page_name"] for a in ordered]


def test_sort_modes_order_by_the_right_field():
    ads = [
        {"page_name": "a", "days_running": 5, "relevance_score": 9.0},
        {"page_name": "b", "days_running": 300, "relevance_score": 1.0},
    ]
    assert sort_ads(ads, "longevity")[0]["page_name"] == "b"
    assert sort_ads(ads, "recent")[0]["page_name"] == "a"
    assert sort_ads(ads, "relevance")[0]["page_name"] == "a"


def test_missing_days_running_sorts_last_under_longevity():
    ads = [
        {"page_name": "unknown", "days_running": None, "relevance_score": 5.0},
        {"page_name": "known", "days_running": 3, "relevance_score": 0.0},
    ]
    assert sort_ads(ads, "longevity")[0]["page_name"] == "known"
