# -*- coding: utf-8 -*-
import logging
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta

import pandas as pd
import requests
from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import CITIES, DATA_DIR, HEADERS, OUTPUT_ENCODING, SPIDER_SETTINGS, WEATHER_BASE_URL
from utils.field_mapper import WEATHER_COLUMNS, parse_weather_table_row

_log_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs', 'weather_spider.log')
os.makedirs(os.path.dirname(_log_path), exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(_log_path, encoding='utf-8'),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


class WeatherSpider:
    def __init__(self):
        self.base_url = WEATHER_BASE_URL
        self.headers = HEADERS
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.cities = CITIES
        self.output_dir = DATA_DIR
        self.timeout = SPIDER_SETTINGS.get('timeout', 10)
        self.retry_times = SPIDER_SETTINGS.get('retry_times', 3)
    
    def get_random_delay(self):
        """随机延迟，避免被检测"""
        return random.uniform(1, 3)
    
    def fetch_page(self, url, retries=None):
        """获取页面内容，带重试机制"""
        retries = retries or self.retry_times
        for attempt in range(retries):
            try:
                response = self.session.get(url, timeout=self.timeout)
                response.encoding = 'utf-8'
                if response.status_code == 200:
                    return response.text
                else:
                    logger.warning("状态码: %d, URL: %s" % (response.status_code, url))
            except requests.RequestException as e:
                logger.error("请求失败 (尝试 %d/%d): %s" % (attempt + 1, retries, e))
                if attempt < retries - 1:
                    time.sleep(self.get_random_delay())
        return None
    
    def parse_weather_data(self, html, city_name):
        """解析天气数据"""
        if not html:
            return []
        
        try:
            soup = BeautifulSoup(html, 'lxml')
            data_list = []
            
            # 查找weather-table表格
            table = soup.find('table', {'class': 'weather-table'})
            if not table:
                logger.warning("%s: 未找到 weather-table" % city_name)
                return []
            
            # 查找 tbody
            tbody = table.find('tbody')
            if not tbody:
                logger.warning("%s: 未找到 tbody" % city_name)
                return []
            
            rows = tbody.find_all('tr')
            logger.info("%s: 找到 %d 行数据" % (city_name, len(rows)))
            
            # 处理每一行
            for row_idx, row in enumerate(rows, start=1):
                cols = row.find_all('td')
                
                if len(cols) < 4:
                    logger.debug("行 %d: 列数不足 (%d < 4)，跳过" % (row_idx, len(cols)))
                    continue
                
                try:
                    cols = [c.text.strip() for c in row.find_all('td')]
                    item = parse_weather_table_row(cols, city_name)
                    if not item or not item.get('date'):
                        logger.debug("行 %d: 解析失败" % row_idx)
                        continue
                    data_list.append(item)
                    logger.debug("行 %d: 成功解析 - %s" % (row_idx, item['date']))
                    
                except Exception as e:
                    logger.error("行 %d 解析失败: %s" % (row_idx, e))
                    continue
            
            logger.info("%s: 成功解析 %d 条记录" % (city_name, len(data_list)))
            return data_list
            
        except Exception as e:
            logger.error("解析HTML失败 (%s): %s" % (city_name, e))
            import traceback
            traceback.print_exc()
            return []
    
    def fetch_city_data(self, city_code, city_name, start_date, end_date):
        """爬取单个城市的数据"""
        all_data = []
        current_date = start_date
        
        logger.info("开始爬取 %s (%s 到 %s)" % (city_name, start_date.date(), end_date.date()))
        
        while current_date <= end_date:
            year_month = current_date.strftime('%Y%m')
            url = "%s%s/month/%s.html" % (self.base_url, city_code, year_month)
            
            logger.info("爬取: %s - %s" % (city_name, year_month))
            
            html = self.fetch_page(url)
            if html:
                data = self.parse_weather_data(html, city_name)
                all_data.extend(data)
                logger.info("[OK] %s %s: 获取 %d 条记录" % (city_name, year_month, len(data)))
            else:
                logger.warning("[FAIL] %s %s: 无法获取数据" % (city_name, year_month))
            
            time.sleep(self.get_random_delay())
            
            # 移到下一个月
            if current_date.month == 12:
                current_date = current_date.replace(year=current_date.year + 1, month=1)
            else:
                current_date = current_date.replace(month=current_date.month + 1)
        
        return all_data
    
    def save_data(self, data, filename):
        """保存数据为CSV"""
        if not data:
            logger.warning("没有数据保存: %s" % filename)
            return False
        
        df = pd.DataFrame(data, columns=WEATHER_COLUMNS)
        filepath = os.path.join(self.output_dir, filename)
        df.to_csv(filepath, index=False, encoding=OUTPUT_ENCODING)
        logger.info("[SAVE] 数据已保存: %s (%d 条记录)" % (filepath, len(df)))
        return True
    
    def run(self, years=5):
        """运行爬虫 - 爬取所有城市"""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365*years)
        
        logger.info("开始爬虫任务: %s 到 %s" % (start_date.date(), end_date.date()))
        logger.info("将爬取 %d 个城市" % len(self.cities))
        
        for city_code, city_name in self.cities.items():
            try:
                data = self.fetch_city_data(city_code, city_name, start_date, end_date)
                if data:
                    filename = "weather_%s_%s_to_%s.csv" % (city_code, start_date.strftime('%Y%m%d'), end_date.strftime('%Y%m%d'))
                    self.save_data(data, filename)
                else:
                    logger.warning("未获取到 %s 的任何数据" % city_name)
            except Exception as e:
                logger.error("爬取 %s 失败: %s" % (city_name, e))
                continue
        
        logger.info("爬虫任务完成")
    
    def run_single_city(self, city_code, years=5):
        """爬取单个城市的数据"""
        if city_code not in self.cities:
            logger.error("城市代码不存在: %s" % city_code)
            return
        
        city_name = self.cities[city_code]
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365*years)
        
        logger.info("开始爬取单个城市: %s" % city_name)
        
        data = self.fetch_city_data(city_code, city_name, start_date, end_date)
        if data:
            filename = "weather_%s_%s_to_%s.csv" % (city_code, start_date.strftime('%Y%m%d'), end_date.strftime('%Y%m%d'))
            self.save_data(data, filename)
        else:
            logger.warning("未获取到 %s 的任何数据" % city_name)

if __name__ == '__main__':
    spider = WeatherSpider()
    
    # 选项1: 爬取所有城市（耗时较长）
    # spider.run(years=5)
    
    # 选项2: 先测试单个城市
    spider.run_single_city('beijing', years=1)
