from playwright.async_api import async_playwright
import time
import asyncio
import json
import requests

FEISHU_WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/f68e0c8b-2581-4f0b-831a-f2a197879b8f"
TARGET_QUOTE = "Apple 大连恒隆广场目前不可取货"

# 发送消息
def send_alert(msg):
    headers = {"Content-Type": "application/json"}
    payload = {"msg_type": "text", "content": {"text": msg}}
    try:
        r = requests.post(FEISHU_WEBHOOK, json=payload, headers=headers, timeout=5)
        print("飞书提醒结果：", r.text)
    except Exception as e:
        print("飞书提醒失败：", e)

# 循环获取
async def loop_request_website(url, interval=10):
    async with async_playwright() as playwright:
        # 启动浏览器，headless=False表示显示浏览器窗口，True表示无头模式
        browser = await playwright.firefox.launch(
            headless=True,  # 无头模式容易被检测，建议开发时关闭
            args=[
                "--disable-blink-features=AutomationControlled",  # 禁用自动化控制标识
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
            ],
            # 模拟真实浏览器启动参数
            ignore_default_args=["--enable-automation"],
        )

        # 创建上下文时的配置
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},  # 随机屏幕尺寸更真实
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36",
            locale="zh-CN",
            geolocation={"latitude": 39.9042, "longitude": 116.4074},  # 模拟地理位置
            permissions=["geolocation"],
            bypass_csp=True,  # 绕过内容安全策略
        )

        # 进一步隐藏自动化特征
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            // 移除其他可能的检测标识
            delete window.chrome.loadTimes;
            if (window.navigator.permissions) {
                window.navigator.permissions.query = (parameters) => 
                    parameters.name === 'notifications' ? 
                    Promise.resolve({ state: 'denied' }) : 
                    originalQuery(parameters);
            }
        """)

        page = await context.new_page()
        limit_num = 0
        get_num = 0
        try:
            while True:
                try:                    
                    # 导航到目标网站，等待页面加载完成
                    await page.goto(url, wait_until="load")

                    cookies = await page.context.cookies()
                    print("=============")
                    print(cookies)
                    
                    # 这里可以根据需要获取页面内容
                    script1 = '''
                    (async() => {
                        const response = await fetch("https://www.apple.com.cn/shop/fulfillment-messages?fae=true&pl=true&mts.0=regular&parts.0=MG044CH/A&location=%E8%BE%BD%E5%AE%81%20%E5%A4%A7%E8%BF%9E%20%E4%B8%AD%E5%B1%B1%E5%8C%BA", {
                        "headers": {
                            "accept": "*/*",
                            "accept-language": "zh-CN,zh;q=0.9",
                            "cache-control": "no-cache",
                            "pragma": "no-cache",
                            "priority": "u=1, i",
                            "sec-ch-ua-mobile": "?0",
                            "sec-fetch-dest": "empty",
                            "sec-fetch-mode": "cors",
                            "sec-fetch-site": "same-origin",
                            "x-aos-ui-fetch-call-1": "agejwa3imk-mfw295zn",
                            "x-skip-redirect": "true"
                        },
                        "referrer": "https://www.apple.com.cn/shop/buy-iphone/iphone-17-pro/MG044CH/A",
                        "body": null,
                        "method": "GET",
                        "mode": "cors",
                        "credentials": "include"
                        });
                        const text = await response.text();
                        return text;
                    })()
                    '''
                    
                    result = await page.evaluate(script1)
                    await asyncio.sleep(0.5)
                    if '{"head":{"status":"200"}' in result:
                        data = json.loads(result)
                        stores = data["body"]["content"]["pickupMessage"]["stores"]
                        get_num += 1
                        if get_num > 50:
                            break
                        for store in stores:
                            part = store["partsAvailability"]["MG044CH/A"]
                            quote = part["messageTypes"]["regular"]["storePickupQuote"]

                            if quote != TARGET_QUOTE:
                                send_alert(f"🎉 有货啦！{quote}\n门店：{store['storeName']}\n链接：{store['reservationUrl']}")
                            else:
                                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 无货：{quote}")

                    else:
                        print("----可能触发异常----")
                        limit_num += 1
                        if limit_num > 5:
                            break
                
                except Exception as e:
                    print(f"请求过程中发生错误: {str(e)}")
                
                    # 等待指定的间隔时间
                    await asyncio.sleep(interval)
                
        except KeyboardInterrupt:
            print("用户中断，退出循环")
        finally:
            # 关闭浏览器
            await browser.close()
            print("浏览器已关闭")

if __name__ == "__main__":
    # 要请求的网站URL
    target_url = "https://www.apple.com.cn/shop/buy-iphone/iphone-17/MG744CH/A"
    
    while True:
        asyncio.run(loop_request_website(
            url=target_url,
            interval=0.5
        ))
        time.sleep(40)
