# US TV Radar

一个可部署到 GitHub Pages 的美国电视播出日程看板，使用 GitHub Actions 每天自动更新数据。

## 当前版本能做什么

- 每天通过 TVmaze 公共 API 采集未来 7 天的美国播出日程。
- 展示今日播出条目、未来一周播出日程和数据更新时间。
- 保存最近 90 次采集的简要历史记录。
- 页面可导出当前 JSON 快照。
- GitHub Actions 默认每天 UTC 00:15 运行，即北京时间 08:15（实际可能因 GitHub 排队而延迟）。

## 重要的数据边界

**本项目当前不是完整的美剧热度榜。** TVmaze 提供的是节目播出日程，不是 Netflix、HBO Max、Prime Video、Hulu 等平台的观看量或热度排名。Television Stats、StreamRank、Nielsen 和 Google Trends 在当前版本中仅显示接入状态，没有采集到可验证的结构化数据前，不会显示虚构的排名、分数或观看量。

如果要实现可信的跨平台热度榜，需要逐一接入可合法使用、稳定且可验证的数据接口或授权数据源，并为每种指标注明口径（搜索兴趣、社交讨论、平台榜单、实际观看/收视不能混为一谈）。

## 部署到 GitHub

1. 创建一个 **Public** 仓库，建议命名 `us-tv-radar`。
2. 将本项目根目录里的所有内容上传到仓库根目录。必须保留隐藏目录 `.github/workflows/` 及其中的 `daily-update.yml`。
3. 在仓库 `Settings → Actions → General → Workflow permissions` 中允许工作流写入仓库内容（通常选择 `Read and write permissions`）。
4. 在 `Settings → Pages` 中选择 `Deploy from a branch`，分支选 `main`，目录选 `/(root)`，保存。
5. 打开 `Actions → Daily TV Radar Update`，点击 `Run workflow` 手动运行一次。
6. 等 Pages 部署完成后，网页地址通常是 `https://你的GitHub用户名.github.io/us-tv-radar/`。

## 上传提醒

GitHub 网页上传界面有时不会显示或上传以点开头的隐藏目录。请确认仓库中最终存在 `.github/workflows/daily-update.yml`。如果浏览器上传不能保留该目录，可以在 GitHub 网页中使用 `Add file → Create new file`，文件名填写 `.github/workflows/daily-update.yml`，再粘贴该文件内容并提交。

## 本地运行

需要 Python 3.12+：

```bash
python scripts/collect.py
```

生成的数据写入 `data/latest.json` 和 `data/history.json`。
