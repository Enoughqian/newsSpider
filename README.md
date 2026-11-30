# newsSpider

## 插件手动提交

Chrome 扩展将详情页 HTML 提交到：

`POST /news_server/api/manual/submit`

鉴权：`Authorization: Bearer <token>` 或 `X-Manual-Token`，token 来自环境变量 `MANUAL_SUBMIT_TOKEN`。

写入表 `news_manual_origin`（status=0），由 newAnalysis 的 `manual_submit/worker.py` 轮询处理。