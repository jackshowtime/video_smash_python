import os
import httpx

from tqdm import tqdm
from urllib.parse import urlparse, parse_qs
from typing import NewType, TypeVar
from pydantic import BaseModel, TypeAdapter
from bilibili_api import video, Credential, HEADERS, parse_link, ResourceType

from ..secret import SECRET_MODEL
from ..run_cmd import run_cmd


WebURL = NewType("WebURL", str)
DownloadURL = NewType("DownloadURL", str)


class BiliBiliPageModel(BaseModel):
    cid: int
    page: int
    part: str

    class Config:
        extra = 'allow'


class BiliBiliVideoModel(BaseModel):
    bvid: str
    aid: int
    title: str
    videos: int
    pages: list[BiliBiliPageModel]

    class Config:
        extra = 'allow'


SESSDATA = ""
BILI_JCT = ""
BUVID3 = ""


T = TypeVar("T")


def _extract_url_parameter(url: WebURL, param_name: str, t: type[T]) -> list[T]:
    parsed_url = urlparse(url)
    parsed_query = parse_qs(parsed_url.query)
    if param_name not in parsed_query:
        return []
    ta = TypeAdapter(t)
    return list(ta.validate_json(v) for v in parsed_query[param_name])


async def _web_url_to_video(url: WebURL) -> video.Video:
    credential = Credential(sessdata=SESSDATA, bili_jct=BILI_JCT, buvid3=BUVID3)
    # 实例化 Video 类
    # v = video.Video(bvid="BV1AV411x7Gs", credential=credential)
    v, resource_type = await parse_link(url=url, credential=credential)
    assert resource_type == ResourceType.VIDEO, "传入链接不是视频链接"
    assert isinstance(v, video.Video), "传入链接不是视频链接"
    return v


async def _download_partial_url(url: DownloadURL, output_path: str, desc: str) -> None:
    # 下载函数
    async with httpx.AsyncClient(headers=HEADERS) as sess:
        resp = await sess.get(url)
        length = resp.headers.get('content-length')
        bar = tqdm(total=int(length), desc=desc)
        with open(output_path, 'wb') as f:
            # process = 0
            for chunk in resp.iter_bytes(1024):
                if not chunk:
                    break

                # process += len(chunk)
                # print(f'下载 {info} {process} / {length}')
                bar.update(len(chunk))
                f.write(chunk)


async def _download_and_build_flv_video(
        flv_url: DownloadURL,
        output_dir: str,
        video_name: str) -> str:
    output_mp4_path = os.path.join(output_dir, f"{video_name}.mp4")
    if not os.path.exists(output_mp4_path):
        tmp_flv_path = os.path.join(output_dir, f"{video_name}.flv")
        await _download_partial_url(flv_url, tmp_flv_path, "FLV 音视频流")
        # 转换文件格式
        assert run_cmd(f'{SECRET_MODEL.ffmpeg} -y -i "{tmp_flv_path}" "{output_mp4_path}"') == 0
        # 删除临时文件
        os.remove(tmp_flv_path)

    print(f'已下载为：{output_mp4_path}')
    return output_mp4_path


async def _download_and_build_mp4_video(
        video_url: DownloadURL,
        audio_url: DownloadURL,
        output_dir: str,
        video_name: str) -> str:
    os.makedirs(output_dir, exist_ok=True)
    output_mp4_path = os.path.join(output_dir, f"{video_name}.mp4")
    # 获取视频下载链接
    if not os.path.exists(output_mp4_path):
        # MP4 流下载
        tmp_m4s_path = os.path.join(output_dir, f"{video_name}.m4s")
        if not os.path.exists(tmp_m4s_path):
            await _download_partial_url(video_url, tmp_m4s_path, "视频流")
        tmp_m4a_path = os.path.join(output_dir, f"{video_name}.m4a")
        if not os.path.exists(tmp_m4a_path):
            await _download_partial_url(audio_url, tmp_m4a_path, "音频流")
        # 混流
        assert run_cmd(
            f'{SECRET_MODEL.ffmpeg} -y -i "{tmp_m4s_path}" -i "{tmp_m4a_path}" -vcodec copy -acodec copy "{output_mp4_path}"'  # noqa: E501
        ) == 0
        # 删除临时文件
        os.remove(tmp_m4s_path)
        os.remove(tmp_m4a_path)  # 如需保留音频文件用于手动ASR，可注释这行

    print(f'已下载为：{output_mp4_path}')
    return output_mp4_path


async def _web_url_to_video_page(url: WebURL) -> tuple[video.Video, BiliBiliVideoModel, BiliBiliPageModel]:
    possible_pages = _extract_url_parameter(url, "p", int)
    if possible_pages:
        p = possible_pages[0]
    else:
        p = 1

    v = await _web_url_to_video(url)
    v_info = await v.get_info()
    v_model = BiliBiliVideoModel.model_validate(v_info)
    for p_model in v_model.pages:
        if p_model.page == p:
            return v, v_model, p_model
    raise Exception("invalid url")


async def download_video_page(
        v: video.Video,
        cid: int,
        output_dir: str,
        video_name: str) -> str:
    # 获取视频下载链接
    download_url_data = await v.get_download_url(cid=cid)
    # 解析视频下载信息
    detecter = video.VideoDownloadURLDataDetecter(data=download_url_data)
    streams = detecter.detect_best_streams()
    # 有 MP4 流 / FLV 流两种可能
    if detecter.check_flv_stream():
        # raise Exception("暂不支持flv格式，可以试试看能否在B站上找到同类的更新的视频")
        assert streams[0] is not None
        flv_url = DownloadURL(streams[0].url)
        return await _download_and_build_flv_video(flv_url, output_dir, video_name)
    else:
        assert streams[0] is not None
        video_url = DownloadURL(streams[0].url)
        assert streams[1] is not None
        audio_url = DownloadURL(streams[1].url)
        return await _download_and_build_mp4_video(video_url, audio_url, output_dir, video_name)


async def download_single_video_by_web_url(
        url: WebURL,
        output_dir: str
        ) -> str:
    v, v_model, p_model = await _web_url_to_video_page(url)
    video_name = f"P{p_model.page} {p_model.part}.{v_model.bvid}.{p_model.cid}"
    file_path = await download_video_page(v, p_model.cid, output_dir, video_name)
    return file_path


# async def download_video_collection_by_web_url(
#         url: WebURL,
#         output_dir: str = "./downloads",
#         only_pages: Union[Iterable[int], None] = None
#         ) -> list[str]:
#     # 实例化 Credential 类
#     v = await _web_url_to_video(url)
#     v_info = await v.get_info()
#     v_info_model = BiliBiliVideoModel.model_validate(v_info)

#     output_dir = os.path.join(output_dir, v_info_model.title)
#     if only_pages is None:
#         all_pages = v_info_model.pages
#     else:
#         all_pages = list(page for page in v_info_model.pages if page.page in only_pages)

#     file_paths: list[str] = []
#     bar = tqdm(all_pages)
#     for p_model in bar:
#         bar.set_description(f"downloading page {p_model.page}(cid={p_model.cid})")
#         file_path = await download_video_page(v, p_model.cid, output_dir, f"P{p_model.page} {p_model.part}")
#         file_paths.append(file_path)

#     return file_paths
