# -*- coding: utf-8 -*-
"""10.5 小样本入口（薄封装）：实现见 radio_cloud.sampling，便于打包后复用。

用法：python -m scripts.small_sample
"""
from radio_cloud.sampling import check_conditions, coverage, stratified_sample

__all__ = ["stratified_sample", "coverage", "check_conditions"]

if __name__ == "__main__":
    print("实现见 radio_cloud.sampling；由 pipeline.run_sample() 调用。")
