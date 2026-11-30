"""Chrome 插件提交详情页原始 HTML → news_manual_origin。"""
from datetime import datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy import text
from sqlmodel import Session, select

from app.api import deps
from app.config.env_config import settings
from app.model.list_task import ListTask
from app.model.news_manual_origin import NewsManualOrigin

router = APIRouter(prefix="/manual")

STATUS_PENDING = 0
# 插件入库统一标识，不再按 platform_info 域名匹配
PLUGIN_PLATFORM_ID = 'plugin'
PLUGIN_WEB_NAME = 'plugin'


def _auth_ok(request: Request) -> bool:
    token = getattr(settings, 'MANUAL_SUBMIT_TOKEN', None) or ''
    if not token:
        return False
    header = request.headers.get('Authorization') or ''
    if header.startswith('Bearer '):
        return header[7:].strip() == token
    return (request.headers.get('X-Manual-Token') or '').strip() == token


def _domain_from_url(url: str) -> str:
    raw = (url or '').strip()
    if not raw:
        return ''
    if '://' not in raw:
        raw = 'https://' + raw
    host = urlparse(raw).netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    return host


def ensure_schema(db: Session) -> None:
    """建表 news_manual_origin；必要时给 formal_news 加 ingest_source。"""
    db.execute(text(
        """
        CREATE TABLE IF NOT EXISTS `news_manual_origin` (
          `id` BIGINT NOT NULL AUTO_INCREMENT,
          `url` VARCHAR(1024) NOT NULL,
          `page_title` VARCHAR(512) DEFAULT NULL,
          `origin_html` LONGTEXT NOT NULL,
          `platform_id` VARCHAR(255) DEFAULT NULL,
          `web_name` VARCHAR(50) DEFAULT NULL,
          `domain` VARCHAR(255) DEFAULT NULL,
          `submitter` VARCHAR(100) DEFAULT NULL,
          `status` TINYINT NOT NULL DEFAULT 0,
          `news_id` INT DEFAULT NULL,
          `error_message` TEXT DEFAULT NULL,
          `retry_count` INT NOT NULL DEFAULT 0,
          `create_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          `update_time` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (`id`),
          KEY `idx_manual_status_ctime` (`status`, `create_time`)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """
    ))
    row = db.execute(text(
        "SELECT COUNT(*) FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'formal_news' "
        "AND COLUMN_NAME = 'ingest_source'"
    )).one()
    if row and int(row[0]) == 0:
        db.execute(text(
            "ALTER TABLE `formal_news` ADD COLUMN `ingest_source` VARCHAR(32) "
            "NOT NULL DEFAULT 'scheduler' COMMENT 'scheduler=定时执行, plugin=插件手动提交' "
            "AFTER `extract_country`"
        ))
    db.commit()


@router.post("/submit")
async def manual_submit(request: Request, db: Session = Depends(deps.get_db)):
    """Chrome 插件提交详情页原始 HTML，写入 news_manual_origin 待 worker 处理。"""
    if not _auth_ok(request):
        return JSONResponse({'status': 'error', 'message': '未授权'}, status_code=401)

    body = await request.json()
    if not isinstance(body, dict):
        body = {}
    url = body.get('url')
    html = body.get('html') or body.get('origin_html')
    if not isinstance(url, str) or not url.strip():
        return JSONResponse({'status': 'error', 'message': '缺少 url'}, status_code=400)
    if not isinstance(html, str) or len(html.strip()) < 20:
        return JSONResponse({'status': 'error', 'message': '缺少 html'}, status_code=400)

    url = url.strip()
    link_key = url[:255]

    try:
        ensure_schema(db)

        # 不区分平台：只要 list_task 里已有该链接，直接拒绝
        existing = db.exec(
            select(ListTask.id).where(ListTask.link == link_key)
        ).first()
        if existing is not None:
            return JSONResponse(
                {'status': 'error', 'message': '已经在平台中', 'news_id': existing},
                status_code=409,
            )

        now = datetime.now()
        row = NewsManualOrigin(
            url=url[:1024],
            page_title=(body.get('title') or body.get('page_title') or '')[:512] or None,
            origin_html=html,
            platform_id=PLUGIN_PLATFORM_ID,
            web_name=PLUGIN_WEB_NAME,
            domain=_domain_from_url(url)[:255] or None,
            submitter=(body.get('submitter') or '')[:100] or None,
            status=STATUS_PENDING,
            retry_count=0,
            create_time=now,
            update_time=now,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {'status': 'success', 'id': row.id, 'message': '已入队，等待处理'}
    except Exception as exc:
        logger.exception('手动提交失败')
        return JSONResponse({'status': 'error', 'message': str(exc)}, status_code=500)
