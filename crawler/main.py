#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""爬虫交互式入口"""

import sys

from config import CITIES
from spiders import AirQualitySpider, WeatherSpider
from utils import DataValidator


def print_menu():
    print('\n' + '=' * 60)
    print('气象数据爬虫')
    print('=' * 60)
    print('1. 爬取天气数据 - 单个城市')
    print('2. 爬取天气数据 - 所有城市')
    print('3. 爬取空气质量数据 - 单个城市')
    print('4. 爬取空气质量数据 - 所有城市')
    print('5. 数据验证和合并')
    print('6. 生成数据统计报告')
    print('0. 退出')
    print('=' * 60)


def get_city_choice():
    city_list = list(CITIES.items())
    print('\n支持的城市:')
    for i, (code, name) in enumerate(city_list, 1):
        print('%2d. %-6s (%s)' % (i, name, code), end='  ')
        if i % 3 == 0:
            print()
    print()

    choice = input('请选择城市 (序号或城市代码): ').strip()
    if choice.isdigit():
        idx = int(choice) - 1
        if 0 <= idx < len(city_list):
            return city_list[idx][0]
    if choice in CITIES:
        return choice
    print('[ERROR] 无效选择')
    return None


def get_years_input():
    while True:
        raw = input('爬取年数 (默认5, 范围1-10): ').strip()
        if not raw:
            return 5
        if raw.isdigit() and 1 <= int(raw) <= 10:
            return int(raw)
        print('[ERROR] 请输入 1-10 之间的数字')


def main():
    while True:
        print_menu()
        choice = input('请选择操作 (0-6): ').strip()

        if choice == '0':
            break
        elif choice == '1':
            city = get_city_choice()
            if city:
                WeatherSpider().run_single_city(city, years=get_years_input())
        elif choice == '2':
            years = get_years_input()
            if input('确认爬取所有城市? (y/n): ').strip().lower() == 'y':
                WeatherSpider().run(years=years)
        elif choice == '3':
            city = get_city_choice()
            if city:
                AirQualitySpider().run_single_city(city)
        elif choice == '4':
            if input('确认爬取所有城市空气质量? (y/n): ').strip().lower() == 'y':
                AirQualitySpider().run()
        elif choice == '5':
            validator = DataValidator()
            sub = input('1=天气 2=空气 3=两者: ').strip()
            if sub in ('1', '3'):
                validator.merge_weather_data()
            if sub in ('2', '3'):
                validator.merge_air_quality_data()
        elif choice == '6':
            DataValidator().generate_report()
        else:
            print('[ERROR] 无效选择')

        input('\n按 Enter 继续...')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n已退出')
        sys.exit(0)
