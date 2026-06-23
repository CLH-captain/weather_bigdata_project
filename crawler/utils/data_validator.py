import logging
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import CITIES, DATA_DIR, MERGED_AIR_QUALITY_CSV, MERGED_WEATHER_CSV, OUTPUT_ENCODING, VALIDATION
from utils.field_mapper import normalize_air_df, normalize_city_name, normalize_weather_df

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class DataValidator:
    """数据验证和质量检查"""

    def __init__(self, data_dir=None):
        self.data_dir = data_dir or DATA_DIR
    
    def validate_weather_data(self, filepath):
        """验证天气数据质量"""
        try:
            df = pd.read_csv(filepath, encoding='utf-8-sig')
            
            issues = []
            
            # 检查必要列
            required_cols = VALIDATION['weather_required_columns']
            missing_cols = [col for col in required_cols if col not in df.columns]
            if missing_cols:
                issues.append(f"缺少列: {missing_cols}")
            
            # 检查空值
            null_counts = df.isnull().sum()
            if null_counts.sum() > 0:
                issues.append(f"存在空值: {null_counts[null_counts > 0].to_dict()}")
            
            # 检查重复行
            duplicates = df.duplicated().sum()
            if duplicates > 0:
                issues.append(f"存在 {duplicates} 条重复记录")
            
            # 检查温度数据有效性
            try:
                df['max_temp'] = pd.to_numeric(df['max_temp'], errors='coerce')
                df['min_temp'] = pd.to_numeric(df['min_temp'], errors='coerce')
                invalid_temps = ((df['max_temp'] < -50) | (df['max_temp'] > 60) | 
                                (df['min_temp'] < -50) | (df['min_temp'] > 60)).sum()
                if invalid_temps > 0:
                    issues.append(f"存在 {invalid_temps} 条异常温度数据")
            except Exception as e:
                issues.append(f"温度数据转换失败: {e}")
            
            if issues:
                logger.warning(f"数据质量问题 ({filepath}): {issues}")
                return False, issues
            else:
                logger.info(f"数据验证通过 ({filepath}): {len(df)} 条记录")
                return True, []
        
        except Exception as e:
            logger.error(f"验证失败 ({filepath}): {e}")
            return False, [str(e)]
    
    def validate_air_quality_data(self, filepath):
        """验证空气质量数据"""
        try:
            df = pd.read_csv(filepath, encoding='utf-8-sig')
            
            issues = []
            
            required_cols = VALIDATION['air_quality_required_columns']
            missing_cols = [col for col in required_cols if col not in df.columns]
            if missing_cols:
                issues.append(f"缺少列: {missing_cols}")
            
            null_counts = df.isnull().sum()
            if null_counts.sum() > 0:
                issues.append(f"存在空值: {null_counts[null_counts > 0].to_dict()}")
            
            duplicates = df.duplicated().sum()
            if duplicates > 0:
                issues.append(f"存在 {duplicates} 条重复记录")
            
            # 检查AQI有效性
            try:
                df['aqi'] = pd.to_numeric(df['aqi'], errors='coerce')
                invalid_aqi = ((df['aqi'] < 0) | (df['aqi'] > 500)).sum()
                if invalid_aqi > 0:
                    issues.append(f"存在 {invalid_aqi} 条异常AQI数据")
            except Exception as e:
                issues.append(f"AQI数据转换失败: {e}")
            
            if issues:
                logger.warning(f"数据质量问题 ({filepath}): {issues}")
                return False, issues
            else:
                logger.info(f"数据验证通过 ({filepath}): {len(df)} 条记录")
                return True, []
        
        except Exception as e:
            logger.error(f"验证失败 ({filepath}): {e}")
            return False, [str(e)]
    
    def merge_weather_data(self, output_file=None):
        output_file = output_file or os.path.basename(MERGED_WEATHER_CSV)
        """合并所有天气数据"""
        weather_files = [f for f in os.listdir(self.data_dir) 
                        if f.startswith('weather_') and f.endswith('.csv')]
        
        if not weather_files:
            logger.warning("未找到天气数据文件")
            return
        
        dfs = []
        for file in weather_files:
            filepath = os.path.join(self.data_dir, file)
            try:
                df = pd.read_csv(filepath, encoding='utf-8-sig')
                dfs.append(df)
                logger.info(f"加载: {file} ({len(df)} 条记录)")
            except Exception as e:
                logger.error(f"加载失败: {file} - {e}")
        
        if dfs:
            merged_df = pd.concat(dfs, ignore_index=True)
            merged_df['city'] = merged_df['city'].apply(lambda x: normalize_city_name(x, CITIES))
            merged_df = normalize_weather_df(merged_df)
            merged_df = merged_df.drop_duplicates(subset=['city', 'date'], keep='last')
            merged_df = merged_df.sort_values(['city', 'date'])
            
            output_path = os.path.join(self.data_dir, output_file)
            merged_df.to_csv(output_path, index=False, encoding=OUTPUT_ENCODING)
            logger.info(f"合并完成: {output_path} ({len(merged_df)} 条记录)")
        else:
            logger.error("没有可合并的数据")

    def merge_air_quality_data(self, output_file=None):
        output_file = output_file or os.path.basename(MERGED_AIR_QUALITY_CSV)
        """合并所有空气质量数据"""
        air_files = [f for f in os.listdir(self.data_dir) 
                    if f.startswith('air_quality_') and f.endswith('.csv')]
        
        if not air_files:
            logger.warning("未找到空气质量数据文件")
            return
        
        dfs = []
        for file in air_files:
            filepath = os.path.join(self.data_dir, file)
            try:
                df = pd.read_csv(filepath, encoding='utf-8-sig')
                dfs.append(df)
                logger.info(f"加载: {file} ({len(df)} 条记录)")
            except Exception as e:
                logger.error(f"加载失败: {file} - {e}")
        
        if dfs:
            merged_df = pd.concat(dfs, ignore_index=True)
            merged_df['city'] = merged_df['city'].apply(lambda x: normalize_city_name(x, CITIES))
            merged_df = normalize_air_df(merged_df)
            merged_df = merged_df.drop_duplicates(subset=['city', 'date'], keep='last')
            merged_df = merged_df.sort_values(['city', 'date'])
            
            output_path = os.path.join(self.data_dir, output_file)
            merged_df.to_csv(output_path, index=False, encoding=OUTPUT_ENCODING)
            logger.info(f"合并完成: {output_path} ({len(merged_df)} 条记录)")
        else:
            logger.error("没有可合并的数据")

    def generate_report(self):
        """生成数据统计报告"""
        logger.info("=" * 50)
        logger.info("数据统计报告")
        logger.info("=" * 50)
        
        # 统计天气数据
        weather_files = [f for f in os.listdir(self.data_dir) 
                        if f.startswith('weather_') and f.endswith('.csv')]
        logger.info(f"天气数据文件数: {len(weather_files)}")
        
        total_weather_records = 0
        for file in weather_files:
            filepath = os.path.join(self.data_dir, file)
            try:
                df = pd.read_csv(filepath, encoding='utf-8-sig')
                total_weather_records += len(df)
            except:
                pass
        logger.info(f"天气数据总记录数: {total_weather_records}")
        
        # 统计空气质量数据
        air_files = [f for f in os.listdir(self.data_dir) 
                    if f.startswith('air_quality_') and f.endswith('.csv')]
        logger.info(f"空气质量数据文件数: {len(air_files)}")
        
        total_air_records = 0
        for file in air_files:
            filepath = os.path.join(self.data_dir, file)
            try:
                df = pd.read_csv(filepath, encoding='utf-8-sig')
                total_air_records += len(df)
            except:
                pass
        logger.info(f"空气质量数据总记录数: {total_air_records}")
        logger.info("=" * 50)

if __name__ == '__main__':
    validator = DataValidator()
    
    # 验证单个文件
    # validator.validate_weather_data('data_output/weather_beijing_20210101_to_20260101.csv')
    
    # 合并数据
    # validator.merge_weather_data()
    # validator.merge_air_quality_data()
    
    # 生成报告
    validator.generate_report()
