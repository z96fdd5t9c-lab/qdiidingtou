# QDII定投规划计算器 — Cloudflare Pages 部署说明

域名：qdiidingtou.com（已在 Cloudflare 注册）
目标：把本目录部署到 Cloudflare Pages 并绑定域名，数据每个工作日早上自动刷新。

## 文件结构

- `index.html` — 计算器页面（自包含，手机友好，含 SEO title/meta）
- `data.json` — 基金限额/费率/支付宝在售/ETF溢价/直销差异清单快照
- `scripts/refresh_data.py` — 数据刷新脚本（天天基金 + 蚂蚁基金 + 腾讯行情）
- `scripts/direct_limits.json` — 直销差异清单种子（公告人工核验，每月复核后改这里或 data.json）
- `.github/workflows/refresh-data.yml` — GitHub Actions 工作日 09:30（北京时间）自动刷新并提交 data.json
- `robots.txt` / `sitemap.xml` — 搜索引擎收录

## 部署方法一：Cloudflare 控制台直传（最简单，先上线）

1. 登录 Cloudflare 控制台 → Workers 和 Pages → 创建 → Pages → 上传资产
2. 项目名填 `qdiidingtou`，把本目录文件（index.html、data.json、robots.txt、sitemap.xml）拖进去部署
3. 部署后进项目 → 自定义域 → 设置自定义域 → 输入 `qdiidingtou.com`，按提示确认（域名已在同一账号，DNS 自动配好，HTTPS 证书自动签发）
4. 等几分钟，打开 https://qdiidingtou.com 验收

注意：直传方式数据不会自动更新，要更新时重新上传 data.json。长期建议用方法二。

## 部署方法二：GitHub + Cloudflare Pages（推荐，数据自动更新）

1. 在 GitHub 新建仓库（例如 `qdii-site`），把本目录全部文件推上去（包括 `.github/workflows/`）
2. Cloudflare 控制台 → Workers 和 Pages → 创建 → Pages → 连接到 Git → 选该仓库
3. 构建设置：框架预设选“无”，构建命令留空，输出目录填 `/`（根目录）
4. 部署后绑定自定义域 `qdiidingtou.com`（同方法一第 3 步）
5. 之后 GitHub Actions 每个工作日 09:30 自动跑刷新脚本并提交 data.json，Cloudflare Pages 检测到提交自动重新部署，网站数据即更新

## 部署方法三：Wrangler 命令行

```bash
npm install -g wrangler
wrangler login
cd qdii-site
wrangler pages deploy . --project-name=qdiidingtou
```

然后在控制台给项目绑定自定义域 qdiidingtou.com。

## 数据维护

- 自动层：限额/状态/费率（天天基金代销口径）、支付宝在售标记、ETF溢价，每工作日自动刷新
- 人工层：直销差异清单每月复核 1–2 次，逐条点公告链接确认无新公告；有变化改 `scripts/direct_limits.json` 并同步 data.json 的 directLimits
- 脚本发现代销限额与核验时不一致会自动标 `needsReview`，页面显示“待复核”
- 数据源为公开接口低频抓取（每日一次），页面已标注来源与时间；商业化前需评估数据授权

## 合规红线

- 只做数据整理与计算，不推荐基金、不放带佣金购买链接、不承诺收益
- 每页保留风险提示与免责声明
- 境外托管免 ICP 备案；百度收录靠 sitemap 提交 + 内容引流，Google 提交 Search Console

## 上线后清单

1. Google Search Console 添加 qdiidingtou.com 并提交 sitemap.xml
2. 百度搜索资源平台提交站点与 sitemap（境外站收录较慢，属正常）
3. 雪球/小红书/公众号发干货帖引流，文末带工具链接
4. 域名未开自动续费：2027-11-23 已设提醒续费
