from googletrans import Translator
import asyncio

async def translate_text():
    # 创建带超时设置的Translator实例
    translator = Translator(timeout=10)  # 设置超时时间为10秒
    
    text = "Is Xi Jinping in Political Trouble?"
    try:
        # 使用await调用异步方法
        translated = await translator.translate(text, dest='zh-cn')
        translated_text = translated.text
        
        print(f"Original text: {text}")
        print(f"Translated text: {translated_text}")
    except Exception as e:
        print(f"Translation failed: {str(e)}")

# 运行异步函数
asyncio.run(translate_text())
