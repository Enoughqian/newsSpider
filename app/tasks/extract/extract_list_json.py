import requests
import json
import os
import re
from lxml import etree
import pandas as pd
from copy import deepcopy
from urllib.parse import urljoin
from app.model.list_task import ListTask
from app.model.news_origin import NewsOrigin
from app.model.news_detail import NewsDetail
from app.io.session import engine
from sqlmodel import Session, select, update, func, or_
from datetime import datetime
from app.tools.tools import exchange_date
from loguru import logger

def extract(data):
    json_params = data.get("extract_list_params")
    main_url = json_params["main_url"]
    json_params = {k: v for k, v in json_params.items() if k in ["id", "title", "institution", "country"]}
    return_data = {"err_code": data["err_code"], "info": data["info"]}
    print(json_params)

    # 根据配置解析
    if not data["err_code"]:
        try:
            # 转为json对象
            page_content = data["data"]

            # 获取domain
            domain = data["domain"]
            platform_id = data["platform_id"]
            
            # 应用规则-外层内层
            result = []
            for temp_name, temp_relu in json_params.items():
                if "|" in temp_relu:
                    temp_outter_relu = temp_relu.split("|")[0].split("&")
                    temp_inner_relu = temp_relu.split("|")[1].split("&")[0]
                
                    temp_result = deepcopy(page_content)
                    temp_result = json.loads(temp_result)

                    for i in temp_outter_relu:
                        temp_result = temp_result[i]
                    temp_result = [temp[temp_inner_relu] for temp in temp_result]
                else:
                    temp_result = []
                
                if temp_name == "id":
                    temp_result = [main_url + str(i) for i in temp_result]
                
                result.append(temp_result)
            # 转为dataframe处理
            result = pd.DataFrame(result).T
            result.columns = ["链接","标题","发布机构","国家"]
            result["标题"] = result["标题"].apply(lambda x: str(x).strip())
            
            # 去除特殊符号
            for i in ["链接","发布机构","国家"]:
                result[i] = result[i].apply(lambda x: str(x).strip())
                result[i] = result[i].apply(lambda x: x.replace(":", ""))
                result[i] = result[i].apply(lambda x: x if x != "None" else "")
            # 拼接url
            result["链接"] = result["链接"].apply(lambda x: x if "http" in x else urljoin(domain, x))
            result = result.drop_duplicates(subset=["链接"], keep="first", inplace=False)
            with Session(engine, autoflush=False) as db:
                insert_list = []
                for item in result.values:
                    temp_link = item[0] if ":" in item[0] else item[0].replace("https","https:")
                    smt = select(ListTask).where(ListTask.link == temp_link)
                    exist_data = db.exec(smt).one_or_none()
                    if exist_data:
                        exist_data.update_time = datetime.now()
                    else:
                        # 新建model赋值
                        exist_data = ListTask()
                        exist_data.link = temp_link
                        exist_data.platform_id = platform_id
                        exist_data.title = item[1]
                        exist_data.institution = item[2]
                        exist_data.country = item[3]
                        exist_data.tag = 2
                        exist_data.status = 2
                        exist_data.create_time = datetime.now()
                        exist_data.update_time = datetime.now()
                        exist_data.cost = 0

                    insert_list.append(exist_data)
                logger.info("网站: {}, 数量: {}, 链接: {}".format(domain, len(insert_list), temp_link))
                # 全部提交
                db.add_all(insert_list)
                db.commit()
            return_data["err_code"] = 0
            return_data["info"] = "处理完成"
        except Exception as e:
            return_data["err_code"] = 201
            return_data["info"] = str(e)
    return return_data

if __name__ == "__main__":
    url = 'https://www.israelnationalnews.com/api/NewAPI/Cat?Cat=-3&type=0'
    response = requests.get(url)
    
    data = {
        "domain": "www.israelnationalnews.com",
        "platform_id": "1034",
        "data": json.dumps(response.json()),
        "extract_list_params": {
            "id": "Items|item",
            "main_url": "https://www.israelnationalnews.com/news/",
            "title": "Items|title2",
            "institution": "//x",
            "country": "//x"
        },
        "err_code": None,
        "info": ""
    }


    result = extract(data)









