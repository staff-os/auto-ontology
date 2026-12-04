# 新测试库界面复现证据

最终结论以 acceptance.json 和部署指南第 14.9 节为准。

- 01～20：SQL 导入、接入、采集、编译、人工建模和修复回读。07 是旧 ready 状态，不是新库编译完成证据；完成证据为 14。
- 21、29、34、35：失败记录。
- 24～33：中间配置和中间结果，文件名中的 final/pass 仅指当时阶段，不能替代最终完整验收。
- 36：最终完整通用提示保存及刷新回读。
- 37～40：同一最终部署及配置下的广告、总额、地区、产品四项通过截图。
- model-before.yaml / model-after.yaml：从产品界面导出的新库原生模型；model-validation.json 记录引用归属与原库模型未变检查。
- deployment.json：路由修复部署；frontend-deployment.json：界面选库部署；contract-deployment.json：最终说明校验部署。
- pytest.log：前阶段 737 项测试；contract-pytest.log：最终相关范围 938 项测试。
- runtime-final.json：最终容器健康、源码对应和业务数据未变检查。

图片均为实际页面截图；没有绘制模拟页面或替换结果值。时间在 JSON 中使用 UTC，部署文档使用北京时间。
