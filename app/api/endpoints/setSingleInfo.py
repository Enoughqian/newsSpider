from typing import Any, List
from fastapi import FastAPI, WebSocket, Query, Request, Response, status
from fastapi.responses import HTMLResponse, ORJSONResponse
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlmodel import select, Session, and_
from sqlalchemy.sql.expression import func
from app.api import deps
from app.config.env_config import settings
from app.config.log_init import log_init_simple
from app.model.list_task import ListTask
from app.model.news_detail import NewsDetail
from app.model.platform_info import PlatformInfo
from app.model.formal_news import FormalNews
from app.tools.tools import filter_lock_task,numpy_to_bytes,bytes_to_numpy
from loguru import logger
from sqlmodel import Session, select, update, func, or_
from app.tools.tools import upload_to_cos
from datetime import datetime
from urllib.parse import urlparse
import json
import requests
import os
import pandas as pd
import re
import numpy as np
from copy import deepcopy

router = APIRouter(prefix="/setSingleInfo")

PLUGIN_PLATFORM_ID = 'plugin'
PLUGIN_WEB_NAME = 'plugin'


def _domain_from_link(link: str) -> str:
    raw = (link or '').strip()
    if not raw:
        return ''
    if '://' not in raw:
        raw = 'https://' + raw
    host = urlparse(raw).netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    return host


def resolve_platform_meta(db: Session, platform_id: str, link: str = ''):
    """查 platform_info；插件入库无站点配置时回退为 plugin。"""
    if platform_id == PLUGIN_PLATFORM_ID:
        return PLUGIN_PLATFORM_ID, PLUGIN_WEB_NAME, _domain_from_link(link) or PLUGIN_PLATFORM_ID
    smt = select(
        PlatformInfo.domain,
        PlatformInfo.web_name,
        PlatformInfo.platform_id
    ).where(
        PlatformInfo.platform_id == platform_id
    )
    row = db.exec(smt).one_or_none()
    if not row:
        return (
            platform_id or PLUGIN_PLATFORM_ID,
            PLUGIN_WEB_NAME if platform_id == PLUGIN_PLATFORM_ID else (platform_id or PLUGIN_WEB_NAME),
            _domain_from_link(link) or (platform_id or ''),
        )
    return row.platform_id, row.web_name, row.domain


def ingest_source_for(platform_id: str) -> str:
    return 'plugin' if platform_id == PLUGIN_PLATFORM_ID else 'scheduler'


# 接口任务: 编辑信息, 保存某一条的某一个项目的编辑结果,保存到detail表中; 当前条编辑完后, 数据保存到detail表和正式表中

@router.post("")  
def endpoint(rs: dict = Body(...), db: Session = Depends(deps.get_db), ):
    
    return_format_json = {
        "err_code": 0,
        "msg": "处理成功!"
    }
    
    # 设置的内容: 摘要、翻译、关键词、标题翻译
    try:
        unique_id = int(rs["id"])
        ctype = str(rs.get("ctype", "0"))

        # 包含两种: 编辑和推送
        data = rs.get("data",{})
        print(data)
        print(ctype)
    except:
        return_format_json["err_code"] = 1
        return_format_json["msg"] = "输入格式错误"
        return return_format_json

    if ctype == "1":
        # 编辑单条的处理
        smt = select(
            NewsDetail
        ).where(
            NewsDetail.unique_id == unique_id
        )
        temp_result = db.exec(smt).one_or_none()

        if not temp_result:
            return_format_json["msg"] = "数据没找到!"
            return_format_json["err_code"] = 4
        else:
            # 修改基础状态
            temp_result.edit_state = 2
            temp_result.update_time = datetime.now()
            db.add(temp_result)
            db.commit()

            temp_platform_id, temp_platform_web_name, temp_platform_domain = resolve_platform_meta(
                db, temp_result.platform_id, getattr(temp_result, 'link', '') or ''
            )

            # 编辑正式库
            smt = select(
                FormalNews
            ).where(
                FormalNews.id == unique_id
            )
            temp_data = db.exec(smt).one_or_none()

            if not temp_data:
                temp_data = FormalNews()
            else:
                # 存在的话，用编辑后的值
                temp_result = deepcopy(temp_data)

            temp_data.id = unique_id
            temp_data.platform_id = temp_platform_id
            temp_data.web_name = temp_platform_web_name
            temp_data.domain = temp_platform_domain
            temp_data.title = temp_result.title
            temp_data.title_translate = temp_result.title_translate
            temp_data.publish_date = temp_result.publish_date
            temp_data.link = temp_result.link
            temp_data.content = temp_result.content
            temp_data.pic_set = temp_result.pic_set
            temp_data.abstract = temp_result.abstract
            temp_data.translate = temp_result.translate
            temp_data.classify = temp_result.classify
            temp_data.main_classify = temp_result.main_classify
            temp_data.keyword = temp_result.keyword
            temp_data.extract_country = temp_result.extract_country
            temp_data.ingest_source = ingest_source_for(temp_platform_id)
            temp_data.update_time = datetime.now()
            
            db.add(temp_data)
            db.commit()
        return return_format_json
    else:
        # mode包含push和edit, push必须包含四者全部,且不为空; edit是单条即可
        try:
            state = 1
            if "pic_set" in data.keys():
                if data["pic_set"] == "":
                    data["pic_set"] = "xx"
            # 全文翻译已废弃，允许空；不要把缺省 translate 写回 data，
            # 否则单字段编辑（如仅 title_translate）会被当成多字段推送
            # 前端会把 ctype/id 等一并塞进 data，空值检查跳过非正文字段
            skip_empty_keys = {"ctype", "id", "translate", "pic_set"}
            for temp_key in data.keys():
                if temp_key in skip_empty_keys:
                    continue
                temp_content = str(data[temp_key]).strip()
                if not len(temp_content):
                    state = 0
            if state == 0 or len(data) == 0:
                return_format_json["err_code"] = 2
                return_format_json["msg"] = "输入内容存在空"
                print(return_format_json)
                return return_format_json
        except:
            return_format_json["err_code"] = 3
            return_format_json["msg"] = "解析异常"
            print(return_format_json)
            return return_format_json

        try:
            # 编辑单条的处理
            smt = select(
                NewsDetail
            ).where(
                NewsDetail.unique_id == unique_id
            )
            temp_data = db.exec(smt).one_or_none()

            # 元字段不参与单条/推送分支判断
            meta_keys = {"ctype", "id"}
            edit_keys = [k for k in data.keys() if k not in meta_keys]

            if len(edit_keys) == 1:
                # 获取处理项目
                target_key = edit_keys[0]
                target_content = str(data[target_key])
                
                if temp_data:
                    if target_key == "abstract":
                        temp_data.abstract = target_content
                        temp_data.edit_state = 1
                    if target_key == "translate":
                        temp_data.translate = target_content
                        temp_data.edit_state = 1
                    if target_key == "keyword":
                        temp_data.keyword = target_content
                        temp_data.edit_state = 1
                    if target_key == "title_translate":
                        temp_data.title_translate = target_content
                        temp_data.edit_state = 1
                    if target_key == "content":
                        temp_data.content = target_content
                        temp_data.edit_state = 1
                    if target_key == "main_classify":
                        temp_data.main_classify = target_content
                        temp_data.edit_state = 1
                    if target_key == "pic_set":
                        target_content = target_content if "http" in target_content else ""
                        temp_data.pic_set = target_content 
                    temp_data.update_time = datetime.now()
                    db.add(temp_data)
                    db.commit()
                else:
                    return_format_json["msg"] = "数据没找到!"
                    return_format_json["err_code"] = 4
            elif len(edit_keys) > 1:
                # 多条的处理逻辑（translate 已废弃，缺失时回退库内原值）
                required_keys = ("abstract", "keyword", "title_translate", "content")
                missing = [k for k in required_keys if k not in data]
                if missing:
                    return_format_json["err_code"] = 2
                    return_format_json["msg"] = "输入内容存在空"
                    print(return_format_json)
                    return return_format_json
                abstract = data["abstract"]
                keyword = data["keyword"]
                title_translate = data["title_translate"]
                content = data["content"]
                pic_set = str(data.get("pic_set", ""))
                translate_raw = str(data.get("translate") or "").strip()
                if translate_raw in ("", "xx"):
                    translate = (getattr(temp_data, "translate", None) or "") if temp_data else ""
                else:
                    translate = translate_raw

                if temp_data:
                    temp_data.abstract = abstract
                    temp_data.translate = translate
                    temp_data.keyword = keyword
                    temp_data.content = content
                    temp_data.title_translate = title_translate
                    if "main_classify" in data and str(data.get("main_classify") or "").strip():
                        temp_data.main_classify = str(data["main_classify"]).strip()
                    if "classify" in data and str(data.get("classify") or "").strip():
                        temp_data.classify = str(data["classify"]).strip()
                    if "country" in data and str(data.get("country") or "").strip():
                        temp_data.extract_country = str(data["country"]).strip()
                    temp_data.edit_state = 2
                    temp_data.update_time = datetime.now()
                    temp_data.pic_set = pic_set if "http" in pic_set else ""
                    db.add(temp_data)
                    db.commit()
                else:
                    return_format_json["msg"] = "数据没找到!"
                    return_format_json["err_code"] = 4
                # 查询其他表信息，提交到formal_news表
                temp_id = unique_id
                temp_platform_id = temp_data.platform_id
                temp_title = temp_data.title
                temp_title_translate = temp_data.title_translate
                temp_link = temp_data.link
                temp_content = temp_data.content
                temp_pic_set = temp_data.pic_set
                temp_publish_date = temp_data.publish_date
                temp_abstract = temp_data.abstract
                temp_translate = temp_data.translate
                temp_classify = temp_data.classify
                temp_main_classify = temp_data.main_classify
                temp_keyword = temp_data.keyword
                temp_extract_country = temp_data.extract_country
                
                temp_platform_id, temp_platform_web_name, temp_platform_domain = resolve_platform_meta(
                    db, temp_platform_id, temp_link or ''
                )

                # 入库
                smt = select(
                    FormalNews
                ).where(
                    FormalNews.id == temp_id
                )

                # 下载图片（线上逻辑：PIL 统一转 JPEG 后上传 COS）
                headers = {
                    'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36',
                }
                try:
                    response = requests.get(temp_pic_set, timeout=5, headers=headers)
                    rb_data = response.content
                    
                    # 检查是否真的是图片（而不是HTML页面）
                    content_type = response.headers.get('content-type', '').lower()
                    is_image = 'image' in content_type or not any(keyword in str(response.text)[:500] for keyword in ['<html', '<!DOCTYPE'])
                    
                    if is_image:
                        # 使用PIL处理图片，统一转为JPEG格式
                        try:
                            from PIL import Image
                            import io
                            
                            # 用PIL打开图片数据
                            img = Image.open(io.BytesIO(rb_data))
                            
                            # 处理不同模式的图片，全部转为RGB（JPEG格式要求）
                            if img.mode in ('RGBA', 'LA', 'P'):
                                # 透明图片：创建白色背景
                                background = Image.new('RGB', img.size, (255, 255, 255))
                                if img.mode == 'P':
                                    img = img.convert('RGBA')
                                # 处理透明通道
                                if img.mode == 'RGBA':
                                    background.paste(img, mask=img.split()[-1])
                                else:
                                    background.paste(img)
                                img = background
                            else:
                                # 其他模式直接转RGB
                                img = img.convert('RGB')
                            
                            # 保存为标准的JPEG格式到内存
                            output_buffer = io.BytesIO()
                            img.save(output_buffer, format='JPEG', quality=85)
                            rb_data = output_buffer.getvalue()  # 替换原始数据为转换后的JPEG数据
                            
                        except Exception as e:
                            print(f"图片格式转换失败: {temp_pic_set}, 错误: {e}")
                            # 如果转换失败，尝试直接使用原始数据（但可能会在Word中显示不了）
                            pass
                        
                        # 上传到COS
                        path = "upload_image/{}.jpg".format(temp_id)
                        link_str = upload_to_cos(rb_data, path)
                        if link_str:
                            temp_pic_set = link_str
                        else:
                            temp_pic_set = ""
                    else:
                        # 不是图片，返回空
                        temp_pic_set = ""
                        print(f"URL不是图片: {temp_pic_set}")
                        
                except Exception as e:
                    print(f"图片下载失败: {temp_pic_set}, 错误: {e}")
                    temp_pic_set = ""
                    
                temp_data = db.exec(smt).one_or_none()
                if not temp_data:
                    temp_data = FormalNews()
                temp_data.id = temp_id
                temp_data.platform_id = temp_platform_id
                temp_data.web_name = temp_platform_web_name
                temp_data.domain = temp_platform_domain
                temp_data.title = temp_title
                temp_data.title_translate = temp_title_translate
                temp_data.publish_date = temp_publish_date
                temp_data.link = temp_link
                temp_data.content = temp_content
                temp_data.pic_set = temp_pic_set
                temp_data.abstract = temp_abstract
                temp_data.translate = temp_translate
                temp_data.classify = temp_classify
                temp_data.main_classify = temp_main_classify
                temp_data.keyword = temp_keyword
                temp_data.extract_country = temp_extract_country
                temp_data.ingest_source = ingest_source_for(temp_platform_id)
                temp_data.update_time = datetime.now()
                
                db.add(temp_data)
                db.commit()

                return_format_json["share_link"] = "http://news.deftrack.com/index.html?id=" + str(temp_id)

        except Exception as e:
            logger.exception("setSingleInfo failed unique_id={} err={}", unique_id, e)
            return_format_json["msg"] = "处理失败!"
            return_format_json["err_code"] = 6
        return return_format_json
