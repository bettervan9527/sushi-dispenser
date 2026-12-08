# Vercel 部署与 `*.vagano.cn` 自定义域名绑定指南

`web/` 目录是**零构建依赖的纯静态站点**（原生 ES Modules + Web Serial API + Three.js 3D 仿真），可直接通过 Vercel 一键上线，默认提供 HTTPS（Chrome / Edge 浏览器即可直接通过 **Web Serial API** 操控 USB-RS485 双电机）。

---

## 1. 本地预览测试（上线前可先在本机看效果）

在 `web/` 目录下起一个本地静态服务（Web Serial API 在 `localhost` 下同样可用）：

```bash
cd web
python -m http.server 8080
```

浏览器打开 `http://localhost:8080` 即可体验完整控制台，打开 `http://localhost:8080/sim3d.html` 可全屏查看 3D 仿真。

---

## 2. 通过 Vercel 部署（任选一种方式）

### 方式 A：Vercel CLI 一键部署（最快）
```bash
npm i -g vercel
cd web
vercel --prod
```
部署完成后 Vercel 会先分配一个免费的 `https://xxx.vercel.app` 域名，此时即可直接访问并实机连接 USB-RS485。

### 方式 B：GitHub + Vercel 网页导入（推荐长期维护）
1. 将项目推送到 GitHub 仓库；
2. 登录 [vercel.com](https://vercel.com) → **Add New Project** → 导入仓库；
3. **Root Directory** 选择 `web`，Framework Preset 选 **Other**（Build Command 与 Output Directory 均留空）；
4. 点击 **Deploy**，约 10 秒即可上线。

---

## 3. 申请 `vagano.cn` 后如何绑定到 Vercel

假设将来启用 `sushi.vagano.cn`（或根域名 `vagano.cn`）：

1. 在 Vercel 项目控制台打开 **Settings → Domains**，输入：
   - 子域名：`sushi.vagano.cn`（推荐，便于以后挂多个子项目）
   - 或根域名：`vagano.cn`
2. 在你的域名服务商（阿里云 / 腾讯云 / Cloudflare 等）的 DNS 解析页面添加对应记录：
   - **子域名 `sushi.vagano.cn`**：
     - 记录类型：`CNAME`
     - 主机记录：`sushi`
     - 记录值：`cname.vercel-dns.com`
   - **根域名 `vagano.cn`**（如需）：
     - 记录类型：`A`
     - 主机记录：`@`
     - 记录值：`76.76.21.21`
3. 等待 1~5 分钟 DNS 生效后，Vercel 会自动签发免费 HTTPS SSL 证书；随后用桌面版 Chrome / Edge 打开 `https://sushi.vagano.cn` 即可直接点击 **🔌 连接总线** 操控双电机。

> **小提示**：如果使用国内域名（`.cn`）且面向国内高速访问，Vercel 默认走海外边缘节点；如仅实验室/个人使用，直接按上述 CNAME 绑定即可正常使用 HTTPS 与 Web Serial API。
