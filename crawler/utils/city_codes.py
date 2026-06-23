# -*- coding: utf-8 -*-
"""天气后报 URL 拼音 slug ↔ 中文城名（与 MySQL 入库 42 城 / city_scope.OVERLAP_CITIES 一致）。"""

CITY_SLUGS: dict[str, str] = {
    # 华北
    'beijing': '北京',
    'tianjin': '天津',
    'shijiazhuang': '石家庄',
    'tangshan': '唐山',
    'datong': '大同',
    'zhangjiakou': '张家口',
    'shenyang': '沈阳',
    'harbin': '哈尔滨',
    'chifeng': '赤峰',
    'baotou': '包头',
    'dandong': '丹东',
    'baoding': '保定',
    # 西北
    'lanzhou': '兰州',
    'kuerle': '库尔勒',
    'zhangye': '张掖',
    'jiuquan': '酒泉',
    'yinchuan': '银川',
    'kelamayi': '克拉玛依',
    'xining': '西宁',
    # 华南
    'guangzhou': '广州',
    'shenzhen': '深圳',
    'haikou': '海口',
    'sanya': '三亚',
    'shantou': '汕头',
    'fuzhou': '福州',
    'ganzhou': '赣州',
    'changsha': '长沙',
    'yueyang': '岳阳',
    'changde': '常德',
    # 华东
    'shanghai': '上海',
    'nantong': '南通',
    'yancheng': '盐城',
    'wenzhou': '温州',
    'weifang': '潍坊',
    'jinan': '济南',
    'xuzhou': '徐州',
    # 西南
    'lhasa': '拉萨',
    'mianyang': '绵阳',
    'ankang': '安康',
    'anyang': '安阳',
    'anqing': '安庆',
    'xian': '西安',
}

PROJECT_CITY_COUNT = len(CITY_SLUGS)
