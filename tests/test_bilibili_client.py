# import pytest
from videosmash.clients.bilibili_client import (
    WebURL,
    _extract_url_parameter,
    # _web_url_to_video_page,
    # download_video_page
)


def test_extract_url_parameter() -> None:
    page = _extract_url_parameter(
        WebURL("https://www.bilibili.com/video/BV1aw411V7dq/?spm_id_from=333.1007.tianma.4-1-11.click&vd_source=aef23e333bd249d33d4aa38aaa18a50a"),  # noqa: E501
        "p",
        int)
    assert page == []

    page = _extract_url_parameter(
        WebURL("https://www.bilibili.com/video/BV1f7411Z7nB?p=1&vd_source=aef23e333bd249d33d4aa38aaa18a50a"),
        "p",
        int)
    assert page == [1]

    page = _extract_url_parameter(
        WebURL("https://www.bilibili.com/video/BV1f7411Z7nB?p=2&vd_source=aef23e333bd249d33d4aa38aaa18a50a"),
        "p",
        int)
    assert page == [2]

    page = _extract_url_parameter(
        WebURL("https://www.bilibili.com/video/BV1f7411Z7nB?p=2&p=3&vd_source=aef23e333bd249d33d4aa38aaa18a50a"),
        "p",
        int)
    assert page == [2, 3]


# @pytest.mark.asyncio
# async def test_get_video_info() -> None:
#     url = WebURL("https://www.bilibili.com/video/BV1Pa4y1E7bS?p=2&vd_source=aef23e333bd249d33d4aa38aaa18a50a")
#     v, page_model = await _web_url_to_video_page(url)
#     video_url, audio_url = await download_video_page(v, page_model.cid)
#     assert video_url
#     assert audio_url
