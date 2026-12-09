# 会集 · Event Atlas

中文全球活动发现站。首页可直接进入魔搭 AI+∞、小红书、哔哩哔哩、杭州 GOAI、Kaggle 或公共部门参与赛事专题。首页默认打开黑客松的“当前与待定”，可以切换到可报名、待核实与未开放、往届与已截止、全部状态。专题展示各届次。使用项目方向区分软件、硬件、软硬结合和数据算法，使用赛制区分黑客松、游戏创作、数据竞赛、硬件创新及机器人赛。详情保留主办方原文、资格、费用、可获得的成果和分项评分。收藏写入当前浏览器。

## GitHub Pages

[打开会集](https://boblank.github.io/hackson_all/)

GitHub Pages 发布 `main` 分支下的 `docs/`。公开页面包含导出时的活动数据，浏览器按访问当天计算报名状态。采集程序可在联网的 macOS 或 Linux 环境中独立执行。更新活动后，在仓库根目录生成发布页并提交。

```sh
python3 scripts/site.py --export docs/index.html
git add docs/index.html data/discovered.json data/health.json data/events.json
git commit -m "Refresh event directory"
git push origin main
```

## 启动

解压后，macOS 可以双击 `start.command`。macOS 或 Linux 也可在项目根目录运行以下命令。需要 Python 3.9 或更高版本，本地服务和通用采集器使用 Python 标准库。Kaggle 持续发现另需可用的官方 kaggle CLI，按其提示在本机登录。离线数据和其他来源可独立使用。

```sh
python3 scripts/site.py --open
```

站点默认监听 `http://127.0.0.1:8765/`。启动时检查到期来源。已有连续采集进程时，站点会复用它；关闭站点只会停止由本站点启动的子进程。刷新网页可读到最新结果。若端口被占用，可加 `--port 8766`。仅浏览历史数据可加 `--no-crawl`。

离线浏览可直接打开 `docs/index.html` 或本地导出的 `dist/index.html`。图片、样式、脚本与该次导出的数据已内嵌，外部官网链接需要网络。文件模式的收藏取决于浏览器对本地文件存储的支持。重新导出：

```sh
python3 scripts/site.py --export dist/index.html
```

## 独立定时抓取

在项目根目录执行以下命令可分别查看状态、检查到期来源一次、或不启动网页而持续采集。

```sh
python3 scripts/worker.py --status
python3 scripts/worker.py --once
python3 scripts/worker.py
```

连续模式每分钟醒来一次。常用竞赛目录每 6 小时、其余黑客松入口每 12 小时、展会与高校每 24 小时到期。配置见各来源的 `intervalMinutes`。网络失败或仅部分完成会在 30 分钟后重试，连续失败逐步延长至该源正常间隔。睡眠或关机后的第一次检查只处理当前到期来源。全轮失败时单次命令退出码为 1；无来源到期时正常退出。批次结束后自动更新 `dist/index.html`，下次检查会补建缺失的离线快照。

要在 macOS 当前用户登录后定时运行，可在项目放到最终路径后执行：

```sh
mkdir -p ~/Library/LaunchAgents
python3 scripts/worker.py --launch-agent > ~/Library/LaunchAgents/com.eventatlas.crawler.plist
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.eventatlas.crawler.plist
launchctl print "gui/$(id -u)/com.eventatlas.crawler"
```

这个配置每分钟请求一次到期检查，没有任务时不会重新访问来源。停用可执行 `launchctl bootout "gui/$(id -u)/com.eventatlas.crawler"` 并移走该 plist。Linux 常驻主机可用现有服务管理器运行 `worker.py`，或用 cron 每分钟调用绝对路径的 `worker.py --once`。同目录的重复调用会跳过，Kaggle CLI 需对实际运行账号的 PATH 可见。

## 采集与核对

```sh
python3 scripts/crawl.py
python3 scripts/crawl.py --source modelscope
python3 scripts/crawl.py --interval 12
```

持续运行站点时已有一个采集进程，上述命令供独立采集或单源调试。来源配置在 `data/sources.json`，可查看每个入口、允许的域名和解析方式。不同入口分别处理目录、赛事接口、结构化活动数据、官方展期或专题内嵌页。目录发现有单轮数量上限，后续轮次接着检查。Devpost 和 Kaggle 每轮都查最新首页，后续轮次同时轮换补查第 2 至第 8 页。页面结构变化或动态渲染可能只得到监测记录。

- `data/events.json` 保存逐项核对的首批活动、别名及补充原文。部分举办机构仅有首批记录，持续发现范围以信源页为准。
- `data/discovered.json` 保存解析结果。用同一解析器处理官方摘录的初始记录标为 `official-page-excerpt`。运行环境访问受限时保留已知记录。
- `data/health.json` 保存分来源尝试结果、抓取错误及成功时间。快照解析验证与直接联网抓取分别记录。
- 去重优先采用稳定记录标识、来源与明确期次，或标题、类别和举办日组合。复用官网时保留不同年份与期次。缺少匹配依据的异名转载可能各自显示。
- 参与费用、提名流程和申请限制以原文为准。活动开始、结束、申请截止各自记录。按日比较，未推定当天的精确关闭时刻。

## 推荐分

参考 AIHOT 的精选、去重与推荐理由，活动分采用无需模型密钥的确定性规则。同一记录、同一评价日期可复算出相同分数。按主办方和来源信息 15 分、参与成果 30 分、适合人群 15 分、时间与可参与性 25 分、费用与形式 15 分计分。每条详情可展开检查，完整规则在 `public/model.js`。报名状态超过 30 天未经复核会降为待核实，活动过期会按日期更新。高校项目通过研究报告、学分或展示等可核实产出来体现价值；没有招生加分或录取概率预测。

参考项目 <https://github.com/KKKKhazix/AIHOT> 与 <https://aihot.news/>。配图为 AI 生成的活动主题图，说明在 `data/credits.json`。

## 验证

```sh
python3 -m unittest discover -s tests -v
node --test tests/model.test.cjs
```

截至本次整理，74 条编辑记录与 44 条目录解析记录合并后为 111 项，其中黑客松及相关竞赛 93 项。按浏览器本地日期 2026 年 12 月 9 日计算，当前与待定 76 项，可报名 42 项。新增的魔搭取样包括云深处开源工程悬赏与高德空间智能开发者大赛。MLH 当季目录解析了 24 场，4 场和单独核过的活动重合。Devpost 经网页连接取回官方 API 并解析了 9 场。报名状态、作品提交期限与核对时间分别保存。项目信息页中的截止日期按来源给出的日历日展示；当天是否仍接收申请须以原站时区和时刻为准。

全站已配置 22 个来源。小红书监测公开检索页，B 站从公开活动目录提取可识别的赛事链接；主办方只在 App 内发布、要求登录或仅在动态页面展示时可能漏收。Kaggle 按其官方命令行接口读取竞赛列表。最近的本机直接 HTTP 尝试受到 DNS 限制，Kaggle CLI 也未安装。信源页将本机连接结果、官方目录取样和日期分别显示。

架构比较、线上核对和各项验收情况见 [AIHOT 调研与开发依据](docs/aihot-research.md)。
