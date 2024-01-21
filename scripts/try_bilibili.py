import asyncio
from videosmash.clients.bilibili_client import WebURL, download_single_video_by_web_url


if __name__ == '__main__':
    # 主入口
    asyncio.get_event_loop().run_until_complete(download_single_video_by_web_url(
        WebURL("https://www.bilibili.com/video/BV1zZ4y197DL/?spm_id_from=333.337.search-card.all.click&vd_source=aef23e333bd249d33d4aa38aaa18a50a"),  # noqa: E501
        "./caches/video"
    ))

    # # asyncio.get_event_loop().run_until_complete(download_by_url(
    # #     "https://www.bilibili.com/video/BV15N4y1e7BP/"
    # # ))
    pass
