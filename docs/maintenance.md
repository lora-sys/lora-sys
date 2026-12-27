# 主页维护

## 已确认的设计

首屏使用方向 A 的署名海报，包含四个已确认的 WebP 变体：`assets/readme/hero-desktop-light.webp`、`hero-desktop-dark.webp`、`hero-mobile-light.webp`、`hero-mobile-dark.webp`。README 通过 `<picture>` 在浅色/深色和 680px 断点切换它们。源模板在 `assets/readme/source/hero-a-desktop.html` 与 `hero-a-mobile.html`，抠图沿用 `hero-subject.png`。构建固定四个文件的 SHA-256，避免在后续排版中误换已批准的 hero 变体。

README 由署名海报、身份说明、链接行、项目与文章两个短小节和 `数据和贡献` 组成。项目区只保留当前最能代表方向的四个项目和三条已合并的上游 PR，文章区只链接站点上仍在线的三篇文章；侧栏与原生 Pinned 仍承担其余信息。`数据和贡献` 保留 GitHub 总览、仓库语言分布两张卡和贡献贪吃蛇，并以新的暖纸色、墨色和锈橙色重新着色。正文保持可选中、可搜索。

浅色卡片为 `#F1E9DA`，正文为 `#191510`，强调色为 `#A94322`，等级圆环为 `#C5522F`，贡献蛇为 `#A94322`。深色卡片为 `#1D1915`，正文为 `#F4ECDD`，强调色为 `#DE6A42`，等级圆环为 `#E07A52`，贡献蛇为 `#E17A4F`。统计卡内的语言配色仍由 GitHub 语言颜色决定。

## 数据来源

GitHub 总览固定使用 GitHub Readme Stats Fast。账号为 `lora-sys`，保留 `hide_rank=false`、`rank_icon=default` 和暖金色 `ring_color`。不要切回之前失效的总览接口，也不要用预设字母替代服务评分。

语言分布使用 `github-readme-stats-fast.vercel.app/api/top-langs/`（与总览同源；旧部署已返回 DEPLOYMENT_NOT_FOUND）。

工作流读取真实 SVG，检查是否返回错误图片，再生成卡片。每个来源的 URL、获取时间和 SHA-256 写入 `output/v5/sources.json`。原始响应保存在 `output/v5/data/`。刷新失败时保留上一次通过检查的响应；首次发布没有有效数据时停止，不生成假数字。

贪吃蛇由 Platane/snk 根据贡献记录生成，并有独立静态版本，供减少动态效果设置使用。

## 文件与构建

两张统计卡的布局参数和矢量渲染集中在 `scripts/build_assets.py` 的 `CARD_LAYOUT` 与 `stats_svg`。卡片从获取到的统计 SVG 解析数据，直接生成可缩放的矢量 SVG，文字不经过位图化。README.md 是主页文案和资源引用的唯一来源，生成器不维护第二份 README。

`scripts/build_assets.py` 固定四个 hero 变体的哈希，生成两张矢量统计卡和贡献贪吃蛇变体，输出为自包含 SVG。构建只处理 README 实际引用的资源：hero 变体、overview、languages 和 snake；不包含旧项目卡、工具图标或第三方项目插画。不会提交字体文件、Cookie、令牌或个人文件。

```sh
python3 -m pip install -r requirements.txt
python3 -m playwright install --with-deps chromium
python3 scripts/build_assets.py
python3 scripts/normalize_svg.py dist/v5
python3 scripts/validate_assets.py
```

完整构建在 `Build profile visuals` 中执行，它还负责安装中文字体、获取历史输出和生成贡献蛇。两个工作流固定 Ubuntu 24.04 和 Python 3.12，避免 ubuntu-latest 切换系统使固定版本的 Playwright 失效；依赖统一来自 requirements.txt。构建在 main 推送、PR、每日 00:23 UTC 或手动触发时运行。PR 完整生成与校验但不发布。验证检查精确资源集合、README 引用、原始数据哈希、统计卡矢量文字，以及全部 12 个贪吃蛇动态/静态变体。

README 中的 hero 和数据卡、贪吃蛇图片统一指向 jsDelivr（`https://cdn.jsdelivr.net/gh/lora-sys/lora-sys@main/...` 与 `@output/...`），GitHub 渲染时会经 camo 代理。不要改回 `raw.githubusercontent.com`：该域名在部分网络（包括国内 Fastly 节点）会间歇返回 `503 Backend.max_conn reached`，导致图片显示为损坏占位。工作流在 output 分支有新资源提交后调用 `purge.jsdelivr.net` 清理 `@output` 缓存，避免每日统计卡读到旧缓存。

输出写入 `output/v5/`。使用普通快进提交，不强制推送。仅在所有验证通过后，将 dist/v5/ 通过 rsync --delete 同步到 previous/v5/，清除不再生成的旧卡片及数据；不会删除 v5 目录外的文件。主分支的 README 是经过审查的发布入口，构建脚本不会自动替换它。文案和布局修改通过 PR 检查后合并。

## 真实页面检查

`Review profile appearance` 在成功的 main 构建后（包括每日定时构建），使用 `scripts/check_live_profile.py` 打开真实 GitHub 主页。等待新布局的「项目」标题出现后再断言。检查覆盖主题、宽度与减少动画设置；同时验证 hero 与数据卡加载、窄屏统计卡堆叠和二级标题。正文关键字、`。。` 占位符与横向溢出也在此检查，并保存整页截图。

构建截图与实际 GitHub 截图区分存放。Actions 产物保留七天。真实页面检查从 README 提取站点、GitHub 项目与 PR、文章和 RSS 链接，记录 HTTP 状态；请求失败将使检查失败。接口返回成功和卡片包含正确数据是两个独立检查。

## 修改边界

不要擅自替换已批准的四个 hero 变体、隐藏字母等级，或把数据卡换成直连 provider 的实时链接。个人网站、仓库可见性与账号设置不随本工作流修改。新增项目和文章前先确认链接在线、描述与仓库或站点一致；README 里的链接不等于 GitHub 原生置顶。

参考布局来自 HiradEmami/HiradEmami、thenolle/thenolle、DenverCoder1/DenverCoder1 和 awesome-github-profile-readme。原项目插画、文案、数据和链接使用 Lora 自己的内容。
