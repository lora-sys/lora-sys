# GitHub Profile 维护

[README.md](../README.md) 是主页正文。个人站的作品和文章列表分别使用 `/loraSys/work/` 和 `/loraSys/writing/`。单篇文章仍使用 `/loraSys/blog/<id>`。

## 首屏

- [封面模板](../assets/readme/source/hero.html) 使用同目录的 `hero-subject.png`。浏览器按视口比例调整构图，按系统主题切换配色。桌面导出 2400 × 632，手机导出 1350 × 450，浅色和深色各一张 WebP。README 用 `<picture>` 在 680px 切换。
- `model-eval.webp` 并排展示三个模型做的《超载外卖小哥》，指向 `/loraSys/model-eval/`。`skybound.webp` 来自原创游戏《云海救援》，指向 `/loraSys/games/`。换作品时一起更新图片、替代文本和链接。
- 首屏图片从 jsDelivr 的 `@main/assets/readme/` 加载。替换图片时用新文件名，以免继续命中旧缓存。发布后在 GitHub 主页直接看桌面、手机和两种主题。

## 每日更新

[Build profile visuals](../.github/workflows/build-assets.yml) 在主分支更新、每天 00:23 UTC 或手动触发时发布；PR 只构建。Platane/snk 根据公开贡献生成蛇图，[build_assets.py](../scripts/build_assets.py) 用 Python 标准库生成总览、语言分布和贪吃蛇。保留等级圆环和减少动态效果时的静态蛇图。

卡片和原始统计数据都保存在 `main` 的 [assets/stats/](../assets/stats/)。有 SVG 变化时，GitHub Actions 才会提交该目录并刷新 jsDelivr 缓存。机器人用 `GITHUB_TOKEN` 推送，不会再次触发构建。

统计服务不可用时，构建会复用同一配置下上次成功的数据；没有可用数据时停止发布。更新异常先看 Actions 日志和 [sources.json](../assets/stats/sources.json) 记录的获取时间。
