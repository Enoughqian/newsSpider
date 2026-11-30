from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime


class NewsManualOrigin(SQLModel, table=True):
    """插件手动提交的原始 HTML 队列（不写入 news_origin）。"""
    __tablename__ = 'news_manual_origin'
    __table_args__ = {'extend_existing': True}

    id: Optional[int] = Field(default=None, primary_key=True)
    url: str
    page_title: Optional[str] = None
    origin_html: str
    platform_id: Optional[str] = None
    web_name: Optional[str] = None
    domain: Optional[str] = None
    submitter: Optional[str] = None
    status: int = 0  # 0=pending,1=processing,2=done,3=failed
    news_id: Optional[int] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    create_time: Optional[datetime] = None
    update_time: Optional[datetime] = None
